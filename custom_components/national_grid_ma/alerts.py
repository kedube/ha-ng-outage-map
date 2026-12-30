"""Neighborhood alerts based on complete, current map snapshots."""

import asyncio
import logging
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from homeassistant.components import persistent_notification
from homeassistant.core import CoreState, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.start import async_at_started
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .api import Snapshot
from .const import CONF_MOBILE, CONF_PERSISTENT, DOMAIN, PANEL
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
    """Keep one HA notice and remember the last active update sent to each phone."""

    def __init__(self, hass: HomeAssistant, entry: OutageEntry, eastern: ZoneInfo):
        self.hass = hass
        self.entry = entry
        self.eastern = eastern
        settings = entry.options or entry.data
        self.persistent = settings.get(CONF_PERSISTENT, True)
        self.targets = {
            s for s in settings.get(CONF_MOBILE, []) if s.startswith("mobile_app_")
        }
        self.store = alert_store(hass, entry)
        self.sent: dict[str, str] = {}
        self.notice: tuple[str, str] | None = None
        self.lock = asyncio.Lock()

    async def async_start(self) -> None:
        self.sent = await self.store.async_load() or {}
        self.entry.async_on_unload(
            self.entry.runtime_data.async_add_listener(self.schedule)
        )
        self.entry.async_on_unload(self.dismiss)
        if self.hass.state is not CoreState.running:
            self.entry.async_on_unload(async_at_started(self.hass, self.started))
        self.schedule()

    @callback
    def started(self, hass: HomeAssistant) -> None:
        # Mobile App actions can register later than the first map update.
        self.schedule()

    @callback
    def schedule(self) -> None:
        self.entry.async_create_task(self.hass, self.update(), "National Grid alerts")

    @callback
    def dismiss(self) -> None:
        persistent_notification.async_dismiss(self.hass, DOMAIN)
        self.notice = None

    @callback
    def _show(self, alert: tuple[str, str]) -> None:
        if not self.persistent or self.notice == alert:
            return
        title, message = alert
        persistent_notification.async_create(
            self.hass, f"{message}\n\n[Open outage map](/{PANEL})", title, DOMAIN
        )
        self.notice = alert

    async def update(self) -> None:
        async with self.lock:
            coordinator = self.entry.runtime_data
            if not coordinator.last_update_success or coordinator.data is None:
                self._show(OFFLINE)
                return

            alert = _alert(coordinator.data, self.eastern)
            title, message = alert
            active = bool(coordinator.data.count)
            previous = self.sent.copy()
            self.sent = {k: v for k, v in previous.items() if k in self.targets}
            if self.persistent:
                if active:
                    self._show(alert)
                    self.sent["local"] = "active"
                elif "local" in previous:
                    self._show(CLEAR)
                elif self.notice == OFFLINE:
                    self.dismiss()

            for target in self.targets:
                # Skip duplicate polls and never send a clearing alert on first setup.
                signature = f"{title}\n{message}" if active else None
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
                    _LOGGER.warning(
                        "Could not deliver outage alert to %s: %s", target, err
                    )
                    continue
                if signature:
                    self.sent[target] = signature
                else:
                    self.sent.pop(target, None)
            if self.sent != previous:
                await self.store.async_save(self.sent)


async def async_setup_alerts(hass: HomeAssistant, entry: OutageEntry) -> None:
    eastern = await dt_util.async_get_time_zone("America/New_York")
    await Alerts(hass, entry, eastern).async_start()
