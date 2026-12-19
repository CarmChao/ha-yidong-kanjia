"""PTZ button entities."""

from homeassistant.components.button import ButtonEntity
from homeassistant.exceptions import HomeAssistantError

DIRECTIONS = {"up": 1, "down": 2, "left": 3, "right": 4}


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities(Move(d, k) for d in entry.runtime_data for k in DIRECTIONS)


class Move(ButtonEntity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, device, key):
        self.device = device
        self._attr_unique_id = f"{device.uid}_{key}"
        self._attr_device_info = device.info
        self._attr_translation_key = key
        self._attr_icon = f"mdi:arrow-{key}-bold"
        self.direction = DIRECTIONS[key]

    async def async_press(self):
        if self.device.ptz_lock.locked():
            raise HomeAssistantError("PTZ busy")
        async with self.device.ptz_lock:
            await self.device.run(self.device.cam.move, self.direction)
