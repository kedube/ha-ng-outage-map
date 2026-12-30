"""Neighborhood alerts based on complete, current map snapshots."""

import asyncio
import logging
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from homeassistant.core import CoreState, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.start import async_at_started
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .api import Snapshot
from .const import CONF_MOBILE, DOMAIN, EVENT_NOTIFICATION, PANEL
from .coordinator import OutageEntry

_LOGGER = logging.getLogger(__name__)
CLEAR = (
    "National Grid · No nearby outages listed",
    "The map no longer shows outages in your monitoring area. Check your own service to confirm.",
)
OFFLINE = (
    "National Grid · Updates unavailable",
    "The outage map could not be checked. Power restoration has not been confirmed. Home Assistant will retry.",
)
RESUMED = (
    "National Grid · Updates resumed",
    "The outage map is available again. The last reported status has not changed.",
)
# Keys saved beside the phone targets, which always start with mobile_app_.
STATUS = "event"
INTERRUPTED = "interrupted"


def _alert(snapshot: Snapshot, eastern: ZoneInfo) -> tuple[str, str]:
    """Summarize the nearest report without implying the household lost power."""
    nearest = snapshot.nearest
    if not nearest:
        return CLEAR
    info = nearest.info
    count = snapshot.count
    title = f"National Grid · {count} nearby outage{'s' if count != 1 else ''}"
    location = f"{nearest.miles:.2f} mi away"
    if info.town:
        location += f" in {info.town}"
    if info.customers:
        location += (
            f" · {info.customers} customer{'s' if info.customers != '1' else ''}"
        )
    when = "pending"
    if info.etr:
        when = (
            info.etr.astimezone(eastern).strftime("%a, %b %d at %I:%M %p %Z")
            if info.etr > datetime.now(UTC)
            else "awaiting a revised estimate"
        )
    lines = [f"Closest report {location}", f"Estimated restoration {when}"]
    if info.crew:
        lines.append(f"Crew {info.crew.lower()}")
    if info.cause:
        lines.append(info.cause)
    if nearest.count > 1:
        lines.append(
            f"Grouped marker with {nearest.count} outages. See map for individual estimates."
        )
    return title, "\n".join(lines)


def alert_store(hass: HomeAssistant, entry: OutageEntry) -> Store:
    return Store(hass, 1, f"{DOMAIN}.{entry.entry_id}.alerts", private=True)


class Alerts:
    """Fire automation events and remember the last update sent to each phone."""

    def __init__(self, hass: HomeAssistant, entry: OutageEntry, eastern: ZoneInfo):
        self.hass = hass
        self.entry = entry
        self.eastern = eastern
        settings = entry.options or entry.data
        self.targets = {
            s for s in settings.get(CONF_MOBILE, []) if s.startswith("mobile_app_")
        }
        self.store = alert_store(hass, entry)
        self.sent: dict[str, str] = {}
        self.lock = asyncio.Lock()

    async def async_start(self) -> None:
        self.sent = await self.store.async_load() or {}
        self.entry.async_on_unload(
            self.entry.runtime_data.async_add_listener(self.schedule)
        )
        self.entry.async_on_unload(async_at_started(self.hass, self.started))

    @callback
    def started(self, hass: HomeAssistant) -> None:
        # Automations attach their triggers during this same startup event.
        hass.loop.call_soon(self.schedule)

    @callback
    def schedule(self) -> None:
        # Nothing is listening before startup completes, so an event would be lost.
        if self.hass.state is CoreState.running:
            self.entry.async_create_task(
                self.hass, self.update(), "National Grid alerts"
            )

    @callback
    def _fire(self, kind: str, alert: tuple[str, str], count: int | None) -> None:
        title, message = alert
        self.hass.bus.async_fire(
            EVENT_NOTIFICATION,
            {
                "type": kind,
                "title": title,
                "message": message,
                "count": count,
                "url": f"/{PANEL}",
            },
        )

    async def update(self) -> None:
        async with self.lock:
            coordinator = self.entry.runtime_data
            previous = self.sent.copy()
            if not coordinator.last_update_success or coordinator.data is None:
                if INTERRUPTED not in self.sent:
                    self.sent[INTERRUPTED] = "unavailable"
                    self._fire("unavailable", OFFLINE, None)
            else:
                await self._report(coordinator.data)
            if self.sent != previous:
                await self.store.async_save(self.sent)

    async def _report(self, snapshot: Snapshot) -> None:
        """Send each changed status once, and never a clearing alert on first setup."""
        alert = _alert(snapshot, self.eastern)
        title, message = alert
        count = snapshot.count
        signature = f"{title}\n{message}" if count else None
        interrupted = self.sent.pop(INTERRUPTED, None)
        self.sent = {
            k: v for k, v in self.sent.items() if k == STATUS or k in self.targets
        }

        if self.sent.get(STATUS) != signature:
            self._remember(STATUS, signature)
            self._fire("outage" if count else "cleared", alert, count)
        elif interrupted:
            self._fire("available", RESUMED, count)

        for target in self.targets:
            if self.sent.get(target) == signature:
                continue
            if not self.hass.services.has_service("notify", target):
                continue
            try:
                await self.hass.services.async_call(
                    "notify",
                    target,
                    {
                        "title": title,
                        "message": message,
                        "data": {
                            "tag": DOMAIN,
                            "url": f"/{PANEL}",
                            "clickAction": f"/{PANEL}",
                        },
                    },
                    blocking=True,
                )
            except (HomeAssistantError, TimeoutError, OSError) as err:
                _LOGGER.warning("Could not deliver outage alert to %s: %s", target, err)
                continue
            self._remember(target, signature)

    def _remember(self, key: str, signature: str | None) -> None:
        if signature:
            self.sent[key] = signature
        else:
            self.sent.pop(key, None)


async def async_setup_alerts(hass: HomeAssistant, entry: OutageEntry) -> None:
    eastern = await dt_util.async_get_time_zone("America/New_York")
    await Alerts(hass, entry, eastern).async_start()
