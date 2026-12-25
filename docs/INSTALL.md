# Install Wrestling Tracker

[Back to Wrestling Tracker](../README.md)

[![Open Wrestling Tracker in Home Assistant](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=power-geek-tech&repository=ha-wrestling-tracker&category=integration)

Open the repository with the button, confirm the custom repository prompt if it appears, then choose **Install** in Marketplace or **Download** in HACS. Follow the setup steps for your version below.

Requires **Home Assistant 2026.10 or newer**. The tests run against 2026.10.4.

## Home Assistant 2026.11 and newer (Marketplace)

HACS is built into Home Assistant as the **Marketplace** starting with 2026.11.

To add it manually as an administrator:

1. Go to **Settings → Marketplace**. The first time, read and accept its notice, and connect a
   GitHub account if asked (it only reads public data).
2. Select **Add from link**, enter `https://github.com/power-geek-tech/ha-wrestling-tracker` and choose
   the type **Integration**.
3. Open **Wrestling Tracker** and select **Install**.
4. Go to **Settings → Devices & services → Add integration** and search for **Wrestling Tracker**.
   An integration with a config flow loads without a restart on its first install. Updates need
   a restart, and the Marketplace offers one.

## Home Assistant 2026.10 (HACS)

1. **HACS → ⋮ → Custom repositories**. Add `https://github.com/power-geek-tech/ha-wrestling-tracker`,
   type **Integration**.
2. Download **Wrestling Tracker**, then restart Home Assistant.
3. **Settings → Devices & services → Add integration → Wrestling Tracker**.

## Manual

Copy `custom_components/wrestling_events` into your `config/custom_components/` folder, then
restart Home Assistant.

## Finish setup

[![Set up Wrestling Tracker in Home Assistant](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=wrestling_events)

Choose the promotions you follow. Leave the API key field empty to use the free TheSportsDB access. The first schedule load can take several minutes.

[Add the dashboard card](DASHBOARD.md) · [Configuration and troubleshooting](USAGE.md)
