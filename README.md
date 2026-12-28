# ha-webos-extra

Home Assistant custom integration `webos_extra` (version 1.0.1): extras for LG webOS TVs that the core `webostv` integration does not offer.

## What it is

A YAML-configured integration without entities that piggybacks on the connection of the core `webostv` integration (no second pairing). It adds a pointer (like the Magic Remote), reading and writing of system settings, and raw SSAP/Luna requests, as Home Assistant services and websocket commands.

## What it does

- Moves the on-screen pointer, clicks and scrolls.
- Reads webOS system settings through SSAP and writes them through a Luna call that is triggered by an invisible system alert (a known workaround).
- Smooths pointer and scroll input coming from a phone: accumulated movement is forwarded in small slices every 12 ms, scrolling is rate-limited into calm steps.

## Supported in the current version (1.0.1)

Services (all in the `webos_extra` domain):

| Service | Purpose |
|---|---|
| `move` (`dx`, `dy`, optional `drag`) | move the pointer |
| `click` | click at the pointer |
| `scroll` (`dy`, optional `dx`) | scroll |
| `luna` (`uri`, optional `params`) | call a Luna URI via the alert workaround |
| `set_settings` (`category`, `settings`) | write system settings |
| `get_settings` (`category`, `keys`) | read system settings (returns a response) |
| `request` (`uri`, optional `payload`) | raw SSAP request (returns a response) |
| `scroll_einstellen` (`weg`, `schritt`, `takt`, `max`) | tune scroll smoothing at runtime (the name and field names are German for backwards compatibility: distance, step, interval, max backlog) |

Websocket commands for frontend use: `webos_extra/move`, `webos_extra/click`, `webos_extra/scroll`.

Not supported: several TVs at once (the first connected `webostv` entry is used), a config flow, entities.

## Based on / extends

- The core `webostv` integration provides media player functions and button presses, but no pointer movement, scrolling or settings access.
- Community projects exist for the pointer part, for example the "LG webOS Remote" HACS card (touchpad and motion pointer) and the touchpad card with a "webOS Pointer Bridge" add-on. They are frontend-oriented; this integration is a backend with services and websocket commands that reuses the existing `webostv` pairing, and it additionally covers system settings and raw requests, which I did not find in those projects.

## Requirements

- Home Assistant with the core `webostv` integration set up for your TV (this integration depends on it).
- An LG webOS TV reachable by Home Assistant. It was developed against one TV; behaviour on other models and firmware versions has not been verified.

## Installation

Via HACS (custom repository):

1. In HACS open the menu -> Custom repositories, add `https://github.com/juspohn/ha-webos-extra` with type "Integration".
2. Install it from HACS and restart Home Assistant.

Manual: copy the folder `custom_components/webos_extra` of this repository into the `custom_components` folder of your Home Assistant configuration and restart Home Assistant.

## Setup

Add `webos_extra:` to `configuration.yaml` and restart Home Assistant.

There are no options: None (an empty config schema). Scroll smoothing defaults can be changed at runtime with `webos_extra.scroll_einstellen` (not persistent across restarts).

## Known limits

- Relies on the client object kept in the `webostv` config entry's `runtime_data`, an internal detail that may change.
- Writing settings through the alert workaround may behave differently across firmware versions; luna calls can change TV state, use with care.
- The TV must be on and connected; otherwise calls fail with "TV is not connected".
- No automated tests are shipped in this repository.
- Translations: English (base) and German (service names and descriptions).

## Credentials

No credentials of its own are needed and none are stored. The integration has no setup dialog (it is enabled with `webos_extra:` in `configuration.yaml`) and reuses the pairing of the core `webostv` integration, which you set up in Home Assistant (config flow of `webostv`). This repository contains no secrets.

## Update

Install a newer release: replace the whole folder `custom_components/webos_extra` with the one from the release tag (delete files that no longer exist) and restart Home Assistant. Read `CHANGELOG.md` first.

## Rollback

Install an older release tag the same way (replace the whole folder, restart). Take a backup of your Home Assistant configuration before updating; if a newer version changed stored data, restore that backup.

## Removal

Remove `webos_extra:` from `configuration.yaml`, delete the folder `custom_components/webos_extra` and restart Home Assistant. No data is stored.

## License

MIT License. See the [LICENSE](LICENSE) file.
