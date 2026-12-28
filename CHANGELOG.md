# Changelog

## 1.0.1

No functional change.

- Added `translations/de.json` (German service texts); keys identical to `en.json` / `strings.json`.
- Repository is now public with an MIT license; README installation via HACS custom repository or manual copy.
- The service `scroll_einstellen` keeps its German name and field names (`weg`, `schritt`, `takt`, `max`) for backwards compatibility.

## 1.0.0

First release.

- Pointer move, click and scroll for LG webOS TVs as services and websocket commands, with input smoothing.
- Read and write system settings (picture settings) and send raw SSAP/Luna requests.
- Reuses the connection of the core `webostv` integration; YAML-enabled, no entities.
