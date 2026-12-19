"""China Mobile home camera integration."""

import asyncio
import hashlib
from time import monotonic

from homeassistant.const import Platform
from homeassistant.exceptions import (
    ConfigEntryAuthFailed,
    ConfigEntryNotReady,
    HomeAssistantError,
)
from homeassistant.helpers.device_registry import DeviceInfo

from . import api

DOMAIN = "ydkanjia"
PLATFORMS = [Platform.CAMERA, Platform.BUTTON]


class Device:
    """One shared cloud session per camera. Do not expose cloud IDs in states."""

    def __init__(self, hass, entry, cam):
        self.hass = hass
        self.entry = entry
        self.cam = cam
        self.uid = hashlib.sha256(
            (entry.unique_id + ":" + cam.mac).encode()
        ).hexdigest()
        self.info = DeviceInfo(
            identifiers={(DOMAIN, self.uid)}, name=cam.name, manufacturer="China Mobile"
        )
        self.ptz_lock = asyncio.Lock()
        self.source_lock = asyncio.Lock()
        self.url = None
        self.valid_until = 0

    async def run(self, fn, *args):
        try:
            return await self.hass.async_add_executor_job(fn, *args)
        except api.Expired:
            self.entry.async_start_reauth(self.hass)
            raise HomeAssistantError("Authorization expired") from None
        except api.CLIENT_ERRORS:
            raise HomeAssistantError("Mobile camera cloud request failed") from None

    async def source(self, force=False):
        async with self.source_lock:
            if force or not self.url or monotonic() >= self.valid_until:
                self.url = await self.run(self.cam.live)
                self.valid_until = monotonic() + 40
            return self.url

    async def keep(self):
        async with self.source_lock:
            if not self.url or monotonic() >= self.valid_until:
                return False
            try:
                await self.run(self.cam.request, "keepOpenLiveAddress", True)
            except HomeAssistantError:
                self.valid_until = 0
                return False
            self.valid_until = monotonic() + 40
            return True


async def async_setup_entry(hass, entry):
    try:
        cameras = await hass.async_add_executor_job(api.discover, entry.data)
    except api.Expired:
        raise ConfigEntryAuthFailed("Scan again to authorize") from None
    except api.CLIENT_ERRORS:
        raise ConfigEntryNotReady("Cannot load cloud cameras") from None
    if not cameras:
        raise ConfigEntryNotReady("No compatible cameras returned")
    entry.runtime_data = [Device(hass, entry, c) for c in cameras]
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass, entry):
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    for device in entry.runtime_data:
        if hasattr(device, "preview"):
            await device.preview.close()
    return True
