<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="custom_components/national_grid_ma/brand/dark_logo.png">
    <img alt="National Grid MA Outages" src="custom_components/national_grid_ma/brand/logo.png" width="320">
  </picture>
</h1>

<p align="center">
  <a href="#installation"><img src="https://img.shields.io/badge/HACS-Custom-41BDF5.svg" alt="HACS Custom"></a>
  <a href="https://github.com/kedube/ha-ng-outage-map/releases/latest"><img src="https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fapi.github.com%2Frepos%2Fkedube%2Fha-ng-outage-map%2Freleases%2Flatest&amp;query=%24.tag_name&amp;label=release&amp;color=blue" alt="Latest GitHub release"></a>
  <a href="https://github.com/kedube/ha-ng-outage-map/actions/workflows/ci.yml"><img src="https://github.com/kedube/ha-ng-outage-map/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="#installation"><img src="https://img.shields.io/badge/Home%20Assistant-2026.2%2B-41BDF5.svg" alt="Home Assistant 2026.2+"></a>
  <a href="https://github.com/kedube/ha-ng-outage-map/blob/main/LICENSE"><img src="https://img.shields.io/github/license/kedube/ha-ng-outage-map" alt="License"></a>
</p>

![Illustration of a Massachusetts harbor neighborhood at dusk with a blue monitoring radius and three red outage markers](docs/hero.png)

Track nearby power outages in National Grid’s Massachusetts electric service area from Home Assistant. Open **Outage map** in the sidebar to check restoration estimates, crew assignments, affected customers and causes. Get alerts in Home Assistant or on your phone, even when the map is closed.

[Installation](#installation) · [Panel preview](#reading-the-map) · [Notifications](#notifications) · [Automation example](#custom-automations) · [Releases](#publishing-a-release)

## Installation

Requires **Home Assistant 2026.2 or later** with the frontend enabled and an internet connection. No National Grid account, API key or extra dashboard resource is needed. Choose one installation method, then complete setup in Home Assistant.

Home Assistant [displays the bundled icon and logo](https://contributors.home-assistant.io/core/integrations/brands/#brand-images-for-custom-integrations) from 2026.3 onward. On 2026.2, the integration works with a generic icon.

### Option A · HACS or Marketplace

[![Open National Grid MA Outages in Home Assistant](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=kedube&repository=ha-ng-outage-map&category=integration)

The button opens this repository in HACS or, starting with [Home Assistant 2026.11](https://www.home-assistant.io/blog/2026/11/04/release-202611/), the Marketplace. You can also use **Settings → Marketplace → Add from link** and paste `https://github.com/kedube/ha-ng-outage-map`.

To add it manually in HACS, follow these steps.

1. In [HACS](https://www.hacs.xyz/docs/faq/custom_repositories/), open the **⋮** menu and select **Custom repositories**.
2. Paste `https://github.com/kedube/ha-ng-outage-map`, choose **Integration**, and select **Add**.
3. Find **National Grid MA Outages** in HACS and select **Download**. Confirm the download, then follow [Set up Home Assistant](#set-up-home-assistant).

### Option B · Manual installation

1. From [GitHub Releases](https://github.com/kedube/ha-ng-outage-map/releases), download the **national-grid-ma-…zip** asset for the release you want. Extract its `custom_components` folder into your Home Assistant configuration directory, usually `/config`. Merge it with the existing folder so your other integrations stay in place.
2. If you have a source checkout or GitHub’s **Source code (zip)** instead, copy just the [national_grid_ma folder](custom_components/national_grid_ma) into `/config/custom_components/`. Create the parent directory if needed.
3. Check that `/config/custom_components/national_grid_ma/manifest.json` exists and that the Python files, `frontend/` and `translations/` are alongside it.

### Set up Home Assistant

1. Restart Home Assistant. Go to **Settings → Devices & services → Add integration** and search for **National Grid MA Outages**.
2. Choose your neighborhood center and a radius from **0.25 to 5 miles**. The defaults are Home Assistant’s location and **0.5 mile**, which gives more detailed markers than a town-wide search. All signed-in users can see the selected point.
3. Leave **Show notifications in Home Assistant** enabled for in-app notices. For push alerts, select devices under **Send alerts to these phones**. If the list is empty, [enable Companion App notifications](https://companion.home-assistant.io/docs/notifications/notifications-basic/) and return to **Configure**.
4. Open **Outage map** in the sidebar. Refresh the browser if the panel hasn’t appeared. Check the map’s update time and the blue monitoring circle. To change the area or alerts, use the sliders icon as an administrator, then select **Configure**.

**Updating** — Use HACS to download the update or replace only `custom_components/national_grid_ma/` with the new copy. Restart Home Assistant and refresh your browser. Existing settings are preserved. If you used the earlier example automation, disable it before enabling built-in notifications to avoid duplicates.

## Reading the map

![Home Assistant sidebar panel showing shaded outage areas, numbered markers and a nearest-first outage list near Wenham](docs/panel.png)

*Example snapshot from December 2026. Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright).*

- The dashed circle shows the monitored area. Pan and zoom to inspect markers. The crosshair fits the circle back on screen. Use **Official map** to check beyond the monitored area.
- Shaded outlines show approximate affected areas supplied by National Grid. Open **Areas** for the customer-count color key. Select an outline or pin to open its report, or select a report in the list to fit the whole outline on screen. Some reports, especially grouped outages, have only a pin.
- Each marker represents one report location. A location can cover multiple outages. The headline counts all reported outages at those markers. Expand a group to see individual estimates when the feed provides them.
- Panel times are Eastern. **Pending** means National Grid has no usable estimate. **Awaiting update** means the posted time passed and the outage is still listed. A count such as `<5` preserves the utility’s reporting threshold.
- A nearby marker cannot confirm service at a specific address. Affected areas can extend beyond their approximate marker, especially when incidents are grouped. An empty list only means no markers were found in the circle. The location selector checks a rough Massachusetts bounding box and cannot verify your provider.
- Home Assistant checks the [National Grid Massachusetts map](https://outagemap.ma.nationalgridus.com/) every five minutes. The refresh button requests an extra check, limited to once per minute. The panel reads Home Assistant’s cache every 30 seconds while visible. Network errors, invalid data and snapshots over 20 minutes old at check time make the entities unavailable. Keep Home Assistant and your internet connection powered if you want updates during a power cut.

## Notifications

Alerts work with the sidebar closed. No YAML is needed. If an outage is already listed when you enable alerts, the first successful check sends the current status.

- Each notice shows the total outage count and details for the closest reported location. It includes distance, affected customers, estimated restoration in Eastern time, crew status and cause when available. Tap the map link for all reports.
- The integration updates one [persistent notification](https://www.home-assistant.io/integrations/persistent_notification/) in Home Assistant. A failed check shows an unavailable warning. Only a successful check with no remaining markers can produce a clearing notice.
- Phone alerts go only to the Companion App devices you select. A changed count or changed details for the closest report, including a revised or expired estimate, trigger a new update. When the last report clears, you get a final message. Changes to a more distant estimate alone are visible on the map. Unchanged updates are suppressed across restarts. The last active notification sent to each phone is saved locally in Home Assistant.
- If the Home Assistant host or your internet connection loses power, checks and alerts can stop. For an independent backup, use [National Grid’s own outage alerts](https://outagemap.ma.nationalgridus.com/).

## Custom automations

The integration creates three entities on the **National Grid MA** device. Entity IDs can vary if you rename them.

| Default entity ID | Meaning |
| --- | --- |
| `binary_sensor.national_grid_ma_nearby_outage` | On when at least one outage is reported in the circle. |
| `sensor.national_grid_ma_nearby_outages` | Total reported outages in the circle. |
| `sensor.national_grid_ma_nearest_restoration` | Timestamp for the closest marker, or unknown if no current estimate exists for it. Attributes include distance, town, customer count, crew status, cause, start time and number of outages at that marker. |

If you prefer a custom notification that disappears when reports clear, turn off **Show notifications in Home Assistant** and paste this example into a new automation’s YAML editor.

```yaml
alias: National Grid neighborhood outage
mode: restart
triggers:
  - trigger: state
    entity_id: binary_sensor.national_grid_ma_nearby_outage
    to:
      - "on"
      - "off"
  - trigger: state
    entity_id: sensor.national_grid_ma_nearest_restoration
    to: null
actions:
  - delay: "00:00:02"
  - choose:
      - conditions: "{{ is_state('binary_sensor.national_grid_ma_nearby_outage', 'on') }}"
        sequence:
          - action: persistent_notification.create
            data:
              notification_id: custom_national_grid_ma
              title: Nearby power outage
              message: >-
                {% set eta = states('sensor.national_grid_ma_nearest_restoration') %}
                Closest report · Estimated restoration
                {{ as_local(as_datetime(eta)).strftime('%b %d, %I:%M %p %Z')
                   if as_datetime(eta, none) else 'pending' }}.
                [Open outage map](/national-grid-ma)
      - conditions: "{{ is_state('binary_sensor.national_grid_ma_nearby_outage', 'off') }}"
        sequence:
          - action: persistent_notification.dismiss
            data:
              notification_id: custom_national_grid_ma
```

## Data and privacy

This unofficial integration reads the [public Massachusetts KUBRA StormCenter feed](https://kubra.io/stormcenter/api/v1/stormcenters/9cb2e5b7-d321-4575-a552-4ae7078cbc31/views/ec79df5b-2c54-4fb9-a86a-b20775678236/currentState). The feed can change without notice. The Massachusetts view identifiers are also listed in [GridAlert’s source catalog](https://github.com/toddsherman/gridalert/blob/5a900a4ed21ebbec0c8974ab40cc24412fc79d43/data/sources/northeast.json). National Grid explains its [map updates and restoration estimates](https://www.nationalgrid.com/us/ma/electric/home/safety-outages/outage-central/outage-map).

Home Assistant requests map tiles covering your neighborhood and filters by distance locally. KUBRA receives tile identifiers that reveal the approximate area. The browser loads street tiles from OpenStreetMap when the panel is open. These requests disclose your IP address and viewed area to the tile provider. All authenticated Home Assistant users can access the configured center and outage details. Choose a nearby landmark if you prefer.

## Development

CI runs on pushes and pull requests. Python 3.13 tests Home Assistant 2026.2.3, and Python 3.14 tests 2026.12.4. In a virtual environment, run the following checks and build the manual installation ZIP in `dist/`.

```sh
python -m pip install -r requirements-test.txt
python -m pytest -q
ruff check custom_components scripts tests
ruff format --check custom_components scripts tests
node --input-type=module --check < custom_components/national_grid_ma/frontend/panel.js
python scripts/release.py
```

Tests use sample reports and a temporary Home Assistant instance on a loopback port. The component runs without a frontend build. [Leaflet 1.9.4](https://leafletjs.com/) is bundled locally under its [BSD license](custom_components/national_grid_ma/frontend/vendor/leaflet.LICENSE). The JS file is the package’s `dist/leaflet-src.esm.js` minified with esbuild 0.25.12 using `--minify --format=esm`. The CSS is the package’s `dist/leaflet.css`.

## Publishing a release

1. Merge the changes into `main`. In GitHub, open **Actions → [Release](https://github.com/kedube/ha-ng-outage-map/actions/workflows/release.yml) → Run workflow**.
2. Select `main`, choose **minor** or **major**, and click **Run workflow**. Ordinary pushes and pull requests only run CI.
3. After both CI jobs pass, the workflow builds and checks the ZIP, commits the manifest change when needed, and pushes the commit and tag together. It publishes a GitHub release with generated notes and the installation ZIP. The built-in `GITHUB_TOKEN` must be able to push to the default branch and create tags and releases.

| Highest matching tag | Minor release | Major release |
| --- | --- | --- |
| No tags yet | `0.01` | `1.00` |
| `0.09` | `0.10` | `1.00` |
| `0.99` | `1.00` | `1.00` |
| `1.00` | `1.01` | `2.00` |

The tag, GitHub release title and manifest use the same bare number with exactly two digits after the decimal. The workflow reads the highest matching Git tag. If publishing fails after that tag is pushed, finish the release for the existing tag before starting another run. To rebuild its ZIP, check out that tag and run `python scripts/release.py` without `--bump`.
