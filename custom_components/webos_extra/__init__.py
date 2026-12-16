"""Extras for LG webOS TVs that the core webostv integration does not offer.

Uses the existing connection of the webostv integration (no second pairing):
- move / click / scroll the pointer (like the Magic Remote)
- read system settings (ssap) and write them (Luna API via the known createAlert workaround)
"""
from __future__ import annotations

import asyncio
import logging
import math

import voluptuous as vol

from homeassistant.components import websocket_api

from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse, callback
from homeassistant.exceptions import HomeAssistantError
import homeassistant.helpers.config_validation as cv

DOMAIN = "webos_extra"
_LOGGER = logging.getLogger(__name__)
CONFIG_SCHEMA = cv.empty_config_schema(DOMAIN)


def _client(hass: HomeAssistant):
    for entry in hass.config_entries.async_entries("webostv"):
        rd = getattr(entry, "runtime_data", None)
        if rd is None:
            continue
        client = getattr(rd, "client", rd)
        if hasattr(client, "request"):
            if not client.is_connected():
                raise HomeAssistantError("TV is not connected (switched off?)")
            return client
    raise HomeAssistantError("webostv integration is not loaded")


async def _luna(client, uri: str, params: dict) -> None:
    """Luna call through an invisible system alert that triggers the call when it is closed."""
    if not uri.startswith("luna://"):
        uri = "luna://" + uri
    alert = await client.request(
        "system.notifications/createAlert",
        {
            "message": " ",
            "buttons": [{"label": "", "focus": True, "buttonType": "ok", "onClick": uri, "params": params}],
            "onclose": {"uri": uri, "params": params},
            "onfail": {"uri": uri, "params": params},
            "type": "confirm",
            "isSysReq": True,
        },
    )
    await client.request("system.notifications/closeAlert", {"alertId": alert["alertId"]})


class _Pointer:
    """Smooths pointer movement: the phone sends accumulated deltas (~30 Hz, with network jitter);
    here a fraction of the remaining distance is forwarded to the TV every 12 ms -> even gliding."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.ax = 0.0
        self.ay = 0.0
        self.sy = 0.0
        self.task: asyncio.Task | None = None
        self.stask: asyncio.Task | None = None

    # Scrolling: the TV turns every scroll command into one grid step. So not every swipe delta is
    # forwarded; instead one calm step per SCROLL_WEG of accumulated distance, at most every
    # SCROLL_TAKT seconds, and never more than SCROLL_MAX steps of backlog (no drifting on).
    # Many small steps at a fast rate instead of a few large ones: same speed, but smooth.
    # Adjustable at runtime: service webos_extra.scroll_einstellen (weg, schritt, takt, max).
    # (Service and field names are kept for compatibility: weg = distance, schritt = step, takt = interval, max = max backlog.)
    SCROLL_WEG = 9.0
    SCROLL_SCHRITT = 1
    SCROLL_TAKT = 0.035
    SCROLL_MAX = 4

    def add(self, dx: float, dy: float, scroll: bool = False) -> None:
        if scroll:
            lim = self.SCROLL_WEG * self.SCROLL_MAX
            self.sy = max(-lim, min(lim, self.sy + dy))
            if self.stask is None or self.stask.done():
                self.stask = self.hass.async_create_background_task(self._scroll(), "webos_extra_scroll")
            return
        self.ax += dx
        self.ay += dy
        if self.task is None or self.task.done():
            self.task = self.hass.async_create_background_task(self._run(), "webos_extra_pointer")

    async def _scroll(self) -> None:
        client = _client(self.hass)
        while abs(self.sy) >= self.SCROLL_WEG:
            sign = 1 if self.sy > 0 else -1
            self.sy -= sign * self.SCROLL_WEG
            try:
                await client.scroll(0, sign * self.SCROLL_SCHRITT)
            except Exception as err:  # noqa: BLE001
                _LOGGER.debug("scroll failed: %s", err)
                self.sy = 0
                return
            await asyncio.sleep(self.SCROLL_TAKT)

    async def flush(self) -> None:
        if self.task and not self.task.done():
            await self.task

    async def _run(self) -> None:
        client = _client(self.hass)
        while abs(self.ax) >= 1 or abs(self.ay) >= 1:
            sx = self._part(self.ax)
            sy = self._part(self.ay)
            self.ax -= sx
            self.ay -= sy
            try:
                if sx or sy:
                    await client.move(sx, sy)
            except Exception as err:  # noqa: BLE001
                _LOGGER.debug("move failed: %s", err)
                self.ax = self.ay = 0
                return
            await asyncio.sleep(0.012)

    @staticmethod
    def _part(v: float) -> int:
        if abs(v) < 1:
            return 0
        p = math.trunc(v * 0.35)
        return p if p else (1 if v > 0 else -1)


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    ptr = _Pointer(hass)

    @websocket_api.websocket_command({vol.Required("type"): "webos_extra/move", vol.Required("dx"): vol.Coerce(float), vol.Required("dy"): vol.Coerce(float)})
    @callback
    def ws_move(hass, connection, msg):
        try:
            _client(hass)
        except HomeAssistantError as err:
            connection.send_error(msg["id"], "not_connected", str(err))
            return
        ptr.add(msg["dx"], msg["dy"])
        connection.send_result(msg["id"])

    @websocket_api.websocket_command({vol.Required("type"): "webos_extra/click"})
    @websocket_api.async_response
    async def ws_click(hass, connection, msg):
        try:
            await ptr.flush()
            await _client(hass).click()
        except Exception as err:  # noqa: BLE001
            connection.send_error(msg["id"], "failed", str(err))
            return
        connection.send_result(msg["id"])

    @websocket_api.websocket_command({vol.Required("type"): "webos_extra/scroll", vol.Optional("dx"): vol.Coerce(float), vol.Required("dy"): vol.Coerce(float)})
    @callback
    def ws_scroll(hass, connection, msg):
        try:
            _client(hass)
        except HomeAssistantError as err:
            connection.send_error(msg["id"], "not_connected", str(err))
            return
        ptr.add(0, msg["dy"], scroll=True)
        connection.send_result(msg["id"])

    websocket_api.async_register_command(hass, ws_move)
    websocket_api.async_register_command(hass, ws_scroll)
    websocket_api.async_register_command(hass, ws_click)

    async def move(call: ServiceCall) -> None:
        c = _client(hass)
        await c.move(int(call.data["dx"]), int(call.data["dy"]), 1 if call.data.get("drag") else 0)

    async def click(call: ServiceCall) -> None:
        await _client(hass).click()

    async def scroll(call: ServiceCall) -> None:
        await _client(hass).scroll(int(call.data.get("dx", 0)), int(call.data["dy"]))

    async def luna(call: ServiceCall) -> None:
        await _luna(_client(hass), call.data["uri"], call.data.get("params", {}))

    async def set_settings(call: ServiceCall) -> None:
        await _luna(
            _client(hass),
            "com.webos.settingsservice/setSystemSettings",
            {"category": call.data["category"], "settings": call.data["settings"]},
        )

    async def get_settings(call: ServiceCall) -> ServiceResponse:
        res = await _client(hass).request(
            "settings/getSystemSettings", {"category": call.data["category"], "keys": call.data["keys"]}
        )
        return {"settings": res.get("settings", {})}

    async def request(call: ServiceCall) -> ServiceResponse:
        res = await _client(hass).request(call.data["uri"], call.data.get("payload"))
        return {"response": res}

    hass.services.async_register(DOMAIN, "move", move, vol.Schema({vol.Required("dx"): vol.Coerce(int), vol.Required("dy"): vol.Coerce(int), vol.Optional("drag"): cv.boolean}))
    hass.services.async_register(DOMAIN, "click", click, vol.Schema({}))
    hass.services.async_register(DOMAIN, "scroll", scroll, vol.Schema({vol.Optional("dx"): vol.Coerce(int), vol.Required("dy"): vol.Coerce(int)}))
    hass.services.async_register(DOMAIN, "luna", luna, vol.Schema({vol.Required("uri"): cv.string, vol.Optional("params"): dict}))
    hass.services.async_register(DOMAIN, "set_settings", set_settings, vol.Schema({vol.Required("category"): cv.string, vol.Required("settings"): dict}))
    hass.services.async_register(DOMAIN, "get_settings", get_settings, vol.Schema({vol.Required("category"): cv.string, vol.Required("keys"): [cv.string]}), supports_response=SupportsResponse.ONLY)
    async def scroll_einstellen(call: ServiceCall) -> ServiceResponse:
        for k, attr in (("weg", "SCROLL_WEG"), ("schritt", "SCROLL_SCHRITT"), ("takt", "SCROLL_TAKT"), ("max", "SCROLL_MAX")):
            if k in call.data:
                setattr(ptr, attr, type(getattr(_Pointer, attr))(call.data[k]))
        return {"weg": ptr.SCROLL_WEG, "schritt": ptr.SCROLL_SCHRITT, "takt": ptr.SCROLL_TAKT, "max": ptr.SCROLL_MAX}

    hass.services.async_register(DOMAIN, "scroll_einstellen", scroll_einstellen, vol.Schema({
        vol.Optional("weg"): vol.Coerce(float), vol.Optional("schritt"): vol.Coerce(int),
        vol.Optional("takt"): vol.Coerce(float), vol.Optional("max"): vol.Coerce(int)}), supports_response=SupportsResponse.OPTIONAL)
    hass.services.async_register(DOMAIN, "request", request, vol.Schema({vol.Required("uri"): cv.string, vol.Optional("payload"): dict}), supports_response=SupportsResponse.ONLY)
    return True
