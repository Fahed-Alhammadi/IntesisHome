"""Support for IntesisHome Smart AC Controllers."""
from __future__ import annotations

from collections.abc import Awaitable, Callable
import logging
from typing import Any

from pyintesishome import IntesisBase

from homeassistant.components.climate import (
    ATTR_HVAC_MODE,
    PRESET_BOOST,
    PRESET_COMFORT,
    PRESET_ECO,
    SWING_OFF,
    ClimateEntity,
    ClimateEntityFeature,
    HVACMode,
)
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import DOMAIN, IntesisConfigEntry, async_send_command

_LOGGER = logging.getLogger(__name__)

# Push-based integration: no need to serialise entity updates.
PARALLEL_UPDATES = 0

# HA 2026.11 renamed the climate temperature API to native_* names (the old
# ones log a deprecation warning and stop working in 2027.11). Older HA only
# knows the old names, so IntesisAC provides them as aliases there.
_HA_NATIVE_TEMPERATURE_API = hasattr(ClimateEntity, "native_temperature_unit")

# Lowest setpoint offered in HA regardless of what the cloud reports.
# Also used as the fallback before the device reports its own minimum
# (instead of HA's 7 °C default). Lower this (e.g. to 16.0) to allow
# setpoints below what the IntesisHome cloud advertises.
MIN_TEMP_LIMIT = 18.0

# ─────────────────────────────────────────────
# MODE MAPS
# ─────────────────────────────────────────────
MAP_IH_TO_HVAC_MODE = {
    "auto": HVACMode.AUTO,
    "cool": HVACMode.COOL,
    "dry":  HVACMode.DRY,
    "fan":  HVACMode.FAN_ONLY,
    "heat": HVACMode.HEAT,
}
MAP_HVAC_MODE_TO_IH = {v: k for k, v in MAP_IH_TO_HVAC_MODE.items()}

# ─────────────────────────────────────────────
# PRESET MAPS
# ─────────────────────────────────────────────
MAP_IH_TO_PRESET_MODE = {
    "eco":      PRESET_ECO,
    "comfort":  PRESET_COMFORT,
    "powerful": PRESET_BOOST,
}
MAP_PRESET_MODE_TO_IH = {v: k for k, v in MAP_IH_TO_PRESET_MODE.items()}

# ─────────────────────────────────────────────
# SWING / VANE MAPS
# ─────────────────────────────────────────────
_VANE_POSITIONS = {
    SWING_OFF: "auto/stop",
    "Swing": "swing",
    **{f"Position{n}": f"manual{n}" for n in range(1, 10)},
}
# Vertical and horizontal vanes use the same position vocabulary.
MAP_SWING_TO_IH = _VANE_POSITIONS
MAP_IH_TO_SWING = {v: k for k, v in _VANE_POSITIONS.items()}

# ─────────────────────────────────────────────
# MODE → MDI ICON MAP
# Changes the entity icon in HA based on active HVAC mode
# ─────────────────────────────────────────────
MAP_STATE_ICONS = {
    HVACMode.COOL:     "mdi:snowflake",
    HVACMode.DRY:      "mdi:water-off",
    HVACMode.FAN_ONLY: "mdi:fan",
    HVACMode.HEAT:     "mdi:white-balance-sunny",
    HVACMode.AUTO:     "mdi:cached",
}


# Unknown values already logged. Capabilities are re-read on every update
# (~60s), so without this one unmapped mode or swing position would log
# the same warning hundreds of times a day.
_REPORTED_UNKNOWN: set[tuple[str, str]] = set()


def _warn_unknown_once(kind: str, value: str) -> None:
    """Log an unmapped device value the first time it is seen."""
    if (kind, value) not in _REPORTED_UNKNOWN:
        _REPORTED_UNKNOWN.add((kind, value))
        _LOGGER.warning("Unexpected %s reported by device: %s", kind, value)


def _swing_names_from_controller_list(ih_positions: list[str] | None) -> list[str]:
    """Translate IH swing positions to HA-facing names, skipping unknowns."""
    if not ih_positions:
        return []
    names: list[str] = []
    for ih in ih_positions:
        ha = MAP_IH_TO_SWING.get(ih)
        if ha is None:
            _warn_unknown_once("swing position", ih)
            continue
        names.append(ha)
    return names


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: IntesisConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create climate entities from config entry."""
    controller = config_entry.runtime_data
    ih_devices = controller.get_devices() or {}
    async_add_entities(
        [
            IntesisAC(ih_device_id, device, controller)
            for ih_device_id, device in ih_devices.items()
        ],
        update_before_add=True,
    )


class IntesisAC(ClimateEntity):
    """Represents an IntesisHome air conditioning device."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_should_poll = False
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    if not _HA_NATIVE_TEMPERATURE_API:
        _attr_temperature_unit = UnitOfTemperature.CELSIUS

    def __init__(
        self, ih_device_id: str, ih_device: dict, controller: IntesisBase
    ) -> None:
        """Initialise the climate entity."""
        self._controller = controller
        self._device_id = ih_device_id
        self._device_name: str | None = ih_device.get("name")
        self._device_type: str = controller.device_type
        self._available: bool | None = None
        self._setpoint_step: float = 1.0
        self._current_temp: float | None = None
        self._max_temp: float | None = None
        self._min_temp: float | None = None
        self._target_temp: float | None = None
        self._hvac_mode: HVACMode | None = None
        self._preset: str | None = None
        self._preset_list: list[str] = [PRESET_ECO, PRESET_COMFORT, PRESET_BOOST]
        self._run_hours: int | None = None
        self._rssi: int | None = None
        self._vvane: str | None = None
        self._hvane: str | None = None
        self._power: bool = False
        self._fan_speed: str | None = None

        self._attr_unique_id = ih_device_id
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, ih_device_id)},
            name=self._device_name,
            manufacturer="Intesis",
            model=self._device_type,
        )

        # Capability lists (modes/swing/fan/preset/target-temp) come from
        # UIDs (config_mode_map etc.) a device may report on its own
        # schedule rather than in every poll. Compute them here for the
        # entity's first state, then again on every async_update() so the
        # entity self-heals if a capability arrives late or changes at
        # runtime, instead of being stuck showing only "off" forever.
        self._refresh_capabilities()

    def _refresh_capabilities(self) -> None:
        """(Re)compute capability-derived attributes from live controller data."""
        controller = self._controller
        ih_device_id = self._device_id

        features = ClimateEntityFeature.TURN_ON | ClimateEntityFeature.TURN_OFF

        # Temperature setpoint
        if controller.has_setpoint_control(ih_device_id):
            features |= ClimateEntityFeature.TARGET_TEMPERATURE

        # Swing (vertical + horizontal)
        self._swing_list = _swing_names_from_controller_list(
            controller.get_vertical_swing_list(ih_device_id)
        )
        self._swing_horizontal_list = _swing_names_from_controller_list(
            controller.get_horizontal_swing_list(ih_device_id)
        )
        if self._swing_list:
            features |= ClimateEntityFeature.SWING_MODE
        if self._swing_horizontal_list:
            features |= ClimateEntityFeature.SWING_HORIZONTAL_MODE

        # Fan speed
        self._fan_modes = controller.get_fan_speed_list(ih_device_id)
        if self._fan_modes:
            features |= ClimateEntityFeature.FAN_MODE

        # Preset
        if controller.get_preset_mode(ih_device_id):
            features |= ClimateEntityFeature.PRESET_MODE

        self._attr_supported_features = features

        # HVAC modes — dynamically read from device, mapped to HA enums
        hvac_modes: list[HVACMode] = []
        if modes := controller.get_mode_list(ih_device_id):
            for mode in modes:
                if mode in MAP_IH_TO_HVAC_MODE:
                    hvac_modes.append(MAP_IH_TO_HVAC_MODE[mode])
                else:
                    _warn_unknown_once("HVAC mode", mode)
        hvac_modes.append(HVACMode.OFF)
        self._attr_hvac_modes = hvac_modes

    # ─────────────────────────────────────────
    # HA LIFECYCLE
    # ─────────────────────────────────────────

    async def async_added_to_hass(self) -> None:
        """Register update callback once entity is live."""
        _LOGGER.debug(
            "Added climate device with state: %s",
            self._controller.get_device(self._device_id),
        )
        self._controller.add_update_callback(self.async_update_callback)

    async def async_will_remove_from_hass(self) -> None:
        """Deregister callback — do NOT stop the shared controller here."""
        self._controller.remove_update_callback(self.async_update_callback)

    async def async_update_callback(self, device_id: str | None = None) -> None:
        """Push HA state update when the controller reports a change."""
        if not self._controller.is_available and self._available:
            self._available = False
            _LOGGER.info("Connection to %s API was lost", self._device_type)
        elif self._controller.is_available and not self._available:
            self._available = True
            _LOGGER.debug("Connection to %s API was restored", self._device_type)

        if not device_id or self._device_id == device_id:
            self.async_schedule_update_ha_state(True)

    async def async_update(self) -> None:
        """Pull current state from the shared controller dictionary."""
        self._refresh_capabilities()
        self._available    = self._controller.is_available
        self._current_temp = self._controller.get_temperature(self._device_id)
        self._fan_speed   = self._controller.get_fan_speed(self._device_id)
        self._power       = self._controller.is_on(self._device_id)
        self._min_temp    = self._controller.get_min_setpoint(self._device_id)
        self._max_temp    = self._controller.get_max_setpoint(self._device_id)
        self._rssi        = self._controller.get_rssi(self._device_id)
        self._run_hours   = self._controller.get_run_hours(self._device_id)
        self._target_temp = self._controller.get_setpoint(self._device_id)

        mode = self._controller.get_mode(self._device_id)
        self._hvac_mode = MAP_IH_TO_HVAC_MODE.get(mode)

        preset = self._controller.get_preset_mode(self._device_id)
        self._preset = MAP_IH_TO_PRESET_MODE.get(preset)

        self._vvane = self._controller.get_vertical_swing(self._device_id)
        self._hvane = self._controller.get_horizontal_swing(self._device_id)

    # ─────────────────────────────────────────
    # COMMANDS
    # ─────────────────────────────────────────

    def _expect_ack(self, success: bool, description: str) -> None:
        """Raise HomeAssistantError when a controller command is not acknowledged."""
        if not success:
            raise HomeAssistantError(
                f"IntesisHome did not acknowledge {description}"
            )

    async def _send_command(self, method: Callable[..., Awaitable[bool]], *args) -> bool:
        """Send one controller command via the shared async_send_command.

        Serialises it against every other command on this account — see
        command_lock's definition in __init__.py for why.
        """
        return await async_send_command(self._controller, lambda: method(*args))

    async def _async_set_power(self, power_on: bool) -> None:
        """Send a power command and update local state on acknowledgement."""
        if power_on:
            ok = await self._send_command(self._controller.set_power_on, self._device_id)
            self._expect_ack(ok, "power on")
        else:
            ok = await self._send_command(self._controller.set_power_off, self._device_id)
            self._expect_ack(ok, "power off")
        self._power = power_on

    # turn_on/turn_off/toggle must write state themselves: HA only refreshes
    # an entity after a service call when it polls, and this one doesn't, so
    # without the write a climate.turn_off (power button, voice assistants,
    # automations) left the card showing "on" until the next cloud poll.

    async def async_turn_on(self) -> None:
        """Turn device on."""
        await self._async_set_power(True)
        self.async_write_ha_state()

    async def async_turn_off(self) -> None:
        """Turn device off."""
        await self._async_set_power(False)
        self.async_write_ha_state()

    async def async_toggle(self) -> None:
        """Toggle power."""
        await self._async_set_power(not self._controller.is_on(self._device_id))
        self.async_write_ha_state()

    async def async_set_temperature(self, **kwargs) -> None:
        """Set target temperature (and optionally switch mode at the same time)."""
        temperature = kwargs.get(ATTR_TEMPERATURE)
        hvac_mode = kwargs.get(ATTR_HVAC_MODE)

        try:
            if hvac_mode == HVACMode.OFF:
                await self._async_set_power(False)
            elif hvac_mode:
                await self._async_change_mode(hvac_mode, temperature)
                return

            if temperature is not None:
                await self._async_send_temperature(temperature)
        finally:
            self.async_write_ha_state()

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        """Set HVAC operation mode."""
        try:
            if hvac_mode == HVACMode.OFF:
                await self._async_set_power(False)
            else:
                await self._async_change_mode(hvac_mode)
        finally:
            # Also after a failure: the steps before it did reach the unit.
            self.async_write_ha_state()

    async def _async_send_temperature(self, temperature: float) -> None:
        """Send a target temperature and update local state on acknowledgement."""
        _LOGGER.debug("Setting %s to %s °C", self._device_type, temperature)
        ok = await self._send_command(
            self._controller.set_temperature, self._device_id, temperature
        )
        self._expect_ack(ok, f"temperature {temperature}")
        self._target_temp = temperature

    async def _async_change_mode(
        self, hvac_mode: HVACMode, temperature: float | None = None
    ) -> None:
        """Turn the unit on in the given mode, at the given or the last temperature."""
        # Home Assistant checks the mode for climate.set_hvac_mode, but not
        # the one that comes with climate.set_temperature. A unit that has
        # not listed its modes yet (only "off" is known) gets the benefit of
        # the doubt.
        if hvac_mode not in MAP_HVAC_MODE_TO_IH or (
            len(self.hvac_modes) > 1 and hvac_mode not in self.hvac_modes
        ):
            raise ServiceValidationError(f"The unit has no HVAC mode {hvac_mode}")
        _LOGGER.debug("Setting %s to %s", self._device_type, hvac_mode)

        async def _send_steps() -> bool:
            # Always power on first, even if the cached state says it's
            # already on. The cache is only as fresh as the last poll (~60s),
            # so an AC switched off with its remote or the Intesis app can
            # still look "on" here; skipping the power-on then left it off
            # while HA showed the new mode. Re-sending power on to a running
            # unit is harmless.
            ok = await self._controller.set_power_on(self._device_id)
            self._expect_ack(ok, "power on")
            self._power = True

            ok = await self._controller.set_mode(
                self._device_id, MAP_HVAC_MODE_TO_IH[hvac_mode]
            )
            self._expect_ack(ok, f"HVAC mode {hvac_mode}")
            self._hvac_mode = hvac_mode

            # Without a new setpoint, re-send the last one — mode changes can
            # reset it on some devices
            setpoint = self._target_temp if temperature is None else temperature
            if setpoint or temperature is not None:
                ok = await self._controller.set_temperature(self._device_id, setpoint)
                self._expect_ack(ok, f"temperature {setpoint}")
                self._target_temp = setpoint
            return True

        # One turn for all steps. With a turn for each, a temperature chosen
        # during the mode change went out before the setpoint of the last
        # step, which then replaced it.
        await async_send_command(self._controller, _send_steps)

    async def async_set_fan_mode(self, fan_mode: str) -> None:
        """Set fan speed."""
        ok = await self._send_command(
            self._controller.set_fan_speed, self._device_id, fan_mode
        )
        self._expect_ack(ok, f"fan mode {fan_mode!r}")
        self._fan_speed = fan_mode
        self.async_write_ha_state()

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        """Set preset mode (eco / comfort / powerful)."""
        if (ih_preset := MAP_PRESET_MODE_TO_IH.get(preset_mode)) is None:
            raise HomeAssistantError(f"Unsupported preset mode {preset_mode!r}")
        ok = await self._send_command(
            self._controller.set_preset_mode, self._device_id, ih_preset
        )
        self._expect_ack(ok, f"preset {preset_mode!r}")
        self._preset = preset_mode
        self.async_write_ha_state()

    async def async_set_swing_mode(self, swing_mode: str) -> None:
        """Set vertical vane position."""
        if (ih_swing := MAP_SWING_TO_IH.get(swing_mode)) is None:
            raise HomeAssistantError(f"Unsupported swing mode {swing_mode!r}")
        ok = await self._send_command(
            self._controller.set_vertical_vane, self._device_id, ih_swing
        )
        self._expect_ack(ok, f"vertical vane {swing_mode!r}")
        self._vvane = ih_swing
        self.async_write_ha_state()

    async def async_set_swing_horizontal_mode(self, swing_mode: str) -> None:
        """Set horizontal vane position."""
        if (ih_swing := MAP_SWING_TO_IH.get(swing_mode)) is None:
            raise HomeAssistantError(f"Unsupported horizontal swing mode {swing_mode!r}")
        ok = await self._send_command(
            self._controller.set_horizontal_vane, self._device_id, ih_swing
        )
        self._expect_ack(ok, f"horizontal vane {swing_mode!r}")
        self._hvane = ih_swing
        self.async_write_ha_state()

    # ─────────────────────────────────────────
    # PROPERTIES
    # ─────────────────────────────────────────

    @property
    def icon(self) -> str | None:
        """Return MDI icon matching the active HVAC mode.

        Returns None when off so HA falls back to the default thermostat icon.
        """
        if self._power:
            return MAP_STATE_ICONS.get(self._hvac_mode)
        return None

    @property
    def hvac_mode(self) -> HVACMode:
        """Return current HVAC mode; OFF when powered down or mode unknown."""
        if self._power and self._hvac_mode is not None:
            return self._hvac_mode
        return HVACMode.OFF

    @property
    def native_current_temperature(self) -> float | None:
        """Return the current measured temperature."""
        return self._current_temp

    @property
    def native_target_temperature(self) -> float | None:
        """Return setpoint; hidden for fan-only and off states."""
        if self._power and self.hvac_mode not in [HVACMode.FAN_ONLY, HVACMode.OFF]:
            return self._target_temp
        return None

    if not _HA_NATIVE_TEMPERATURE_API:
        # HA < 2026.11 reads these names instead of the native_* ones.
        @property
        def current_temperature(self) -> float | None:
            """Alias of native_current_temperature for HA < 2026.11."""
            return self.native_current_temperature

        @property
        def target_temperature(self) -> float | None:
            """Alias of native_target_temperature for HA < 2026.11."""
            return self.native_target_temperature

    @property
    def target_temperature_step(self) -> float:
        """Return the supported setpoint step."""
        return self._setpoint_step

    @property
    def min_temp(self) -> float:
        """Return the minimum settable temperature, never above MIN_TEMP_LIMIT.

        Devices that report an even lower minimum keep it; the cap only
        widens the range, it never narrows it.
        """
        if self._min_temp is not None:
            return min(self._min_temp, MIN_TEMP_LIMIT)
        return MIN_TEMP_LIMIT

    @property
    def max_temp(self) -> float:
        """Return the maximum settable temperature (base default until known)."""
        if self._max_temp is not None:
            return self._max_temp
        return super().max_temp

    @property
    def fan_mode(self) -> str | None:
        """Return the current fan speed."""
        return self._fan_speed

    @property
    def fan_modes(self) -> list[str] | None:
        """Return the list of available fan speeds."""
        return self._fan_modes

    @property
    def swing_mode(self) -> str | None:
        """Return the current vertical vane position."""
        if self._vvane is None:
            return None
        return MAP_IH_TO_SWING.get(self._vvane)

    @property
    def swing_modes(self) -> list[str]:
        """Return the list of vertical vane positions."""
        return self._swing_list

    @property
    def swing_horizontal_mode(self) -> str | None:
        """Return the current horizontal vane position."""
        if self._hvane is None:
            return None
        return MAP_IH_TO_SWING.get(self._hvane)

    @property
    def swing_horizontal_modes(self) -> list[str]:
        """Return the list of horizontal vane positions."""
        return self._swing_horizontal_list

    @property
    def preset_mode(self) -> str | None:
        """Return the current preset mode."""
        return self._preset

    @property
    def preset_modes(self) -> list[str]:
        """Return the list of available preset modes."""
        return self._preset_list

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Expose controller diagnostics for automations and debugging."""
        attrs: dict[str, Any] = {}
        if self._rssi is not None:
            attrs["rssi"] = self._rssi
        if self._run_hours is not None:
            attrs["run_hours"] = self._run_hours
        return attrs or None

    @property
    def available(self) -> bool:
        """Mark unavailable only when the connection has explicitly failed.

        Backed by the controller's is_available, not is_connected: since
        pyintesishome 2.5.0 the command socket only opens on demand to send
        a SET, so is_connected is normally False even when state is
        flowing fine over the background HTTP poller. is_available folds
        in poll freshness and permanent auth failure, which is what
        "available" actually means here.
        """
        return self._available is not False
