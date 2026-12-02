"""Add Flashforge sensors."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfInformation,
    UnitOfLength,
    UnitOfMass,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import PROTOCOL_HTTP, PROTOCOL_LEGACY

if TYPE_CHECKING:
    from collections.abc import Callable

    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

    from .data_update_coordinator import (
        FlashForgeConfigEntry,
        FlashForgeDataUpdateCoordinator,
    )
    from .printer import MaterialSlot, PrinterState, Temperature

_LOGGER = logging.getLogger(__name__)

ALL_PROTOCOLS = frozenset({PROTOCOL_LEGACY, PROTOCOL_HTTP})
HTTP_ONLY = frozenset({PROTOCOL_HTTP})


def _axis(index: int) -> Callable[[PrinterState], float | None]:
    def value(state: PrinterState) -> float | None:
        return state.position[index] if state.position else None

    return value


def _fan(name: str) -> FlashforgeSensorEntityDescription:
    return FlashforgeSensorEntityDescription(
        key=name,
        icon="mdi:fan",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fnc=lambda state: state.fans.get(name),
        exists_fnc=lambda state: name in state.fans,
        protocols=HTTP_ONLY,
    )


def _position(axis: str, index: int) -> FlashforgeSensorEntityDescription:
    return FlashforgeSensorEntityDescription(
        key=f"position_{axis}",
        icon="mdi:axis-arrow",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.MILLIMETERS,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fnc=_axis(index),
        exists_fnc=lambda state: state.position is not None,
        protocols=HTTP_ONLY,
    )


@dataclass(frozen=True, kw_only=True)
class FlashforgeSensorEntityDescription(SensorEntityDescription):
    """Sensor entity description with a function that reads the value."""

    value_fnc: Callable[[PrinterState], str | int | float | None]
    protocols: frozenset[str] = ALL_PROTOCOLS
    # Decides from the first reading whether the printer has this sensor.
    exists_fnc: Callable[[PrinterState], bool] = lambda _state: True
    attrs_fnc: Callable[[PrinterState], dict[str, Any] | None] | None = None


@dataclass(frozen=True, kw_only=True)
class FlashforgeTempSensorEntityDescription(SensorEntityDescription):
    """Sensor entity description for temperature sensors."""

    value_fnc: Callable[[Temperature], float | None]


SENSORS: tuple[FlashforgeSensorEntityDescription, ...] = (
    FlashforgeSensorEntityDescription(
        key="status",
        icon="mdi:printer-3d",
        value_fnc=lambda state: state.status,
    ),
    FlashforgeSensorEntityDescription(
        key="job_percentage",
        icon="mdi:file-percent",
        native_unit_of_measurement=PERCENTAGE,
        value_fnc=lambda state: state.progress,
    ),
    FlashforgeSensorEntityDescription(
        key="file",
        icon="mdi:file-cad",
        value_fnc=lambda state: state.job_file,
        attrs_fnc=lambda state: (
            {"thumbnail_url": state.thumbnail_url} if state.thumbnail_url else None
        ),
    ),
    FlashforgeSensorEntityDescription(
        key="layers",
        icon="mdi:layers-triple",
        value_fnc=lambda state: state.total_layers,
    ),
    FlashforgeSensorEntityDescription(
        key="print_layer",
        icon="mdi:layers-edit",
        value_fnc=lambda state: state.layer,
    ),
    FlashforgeSensorEntityDescription(
        key="print_status",
        icon="mdi:printer-3d",
        value_fnc=lambda state: state.print_status,
        protocols=frozenset({PROTOCOL_LEGACY}),
    ),
    FlashforgeSensorEntityDescription(
        key="move_mode",
        icon="mdi:move-resize",
        value_fnc=lambda state: state.move_mode,
        protocols=frozenset({PROTOCOL_LEGACY}),
    ),
    FlashforgeSensorEntityDescription(
        key="time_remaining",
        icon="mdi:timer-sand",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        suggested_unit_of_measurement=UnitOfTime.MINUTES,
        value_fnc=lambda state: state.time_remaining,
        protocols=frozenset({PROTOCOL_HTTP}),
    ),
    FlashforgeSensorEntityDescription(
        key="print_duration",
        icon="mdi:timer-outline",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        suggested_unit_of_measurement=UnitOfTime.MINUTES,
        value_fnc=lambda state: state.print_duration,
        protocols=frozenset({PROTOCOL_HTTP}),
    ),
    FlashforgeSensorEntityDescription(
        key="door",
        icon="mdi:door",
        device_class=SensorDeviceClass.ENUM,
        options=["open", "closed"],
        value_fnc=lambda state: state.door,
        protocols=frozenset({PROTOCOL_HTTP}),
    ),
    FlashforgeSensorEntityDescription(
        key="error_code",
        icon="mdi:alert-circle-outline",
        value_fnc=lambda state: state.error_code,
        protocols=frozenset({PROTOCOL_HTTP}),
    ),
    FlashforgeSensorEntityDescription(
        key="active_slot",
        icon="mdi:tray-full",
        value_fnc=lambda state: state.active_slot or None,
        exists_fnc=lambda state: bool(state.material_slots),
        attrs_fnc=lambda state: {
            "material": state.active_material,
            "color": state.active_color,
        },
        protocols=HTTP_ONLY,
    ),
    FlashforgeSensorEntityDescription(
        key="active_material",
        icon="mdi:printer-3d-nozzle",
        value_fnc=lambda state: state.active_material,
        attrs_fnc=lambda state: {
            "color": state.active_color,
            "slot": state.active_slot or None,
            "filament_detected": state.filament_detected,
        },
        protocols=HTTP_ONLY,
    ),
    FlashforgeSensorEntityDescription(
        key="active_colour",
        icon="mdi:palette",
        value_fnc=lambda state: state.active_color,
        attrs_fnc=lambda state: {
            "material": state.active_material,
            "slot": state.active_slot or None,
        },
        protocols=HTTP_ONLY,
    ),
    FlashforgeSensorEntityDescription(
        key="job_filament_used",
        icon="mdi:printer-3d-nozzle-outline",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.MILLIMETERS,
        suggested_unit_of_measurement=UnitOfLength.METERS,
        suggested_display_precision=2,
        state_class=SensorStateClass.MEASUREMENT,
        value_fnc=lambda state: state.job_filament_length,
        protocols=HTTP_ONLY,
    ),
    FlashforgeSensorEntityDescription(
        key="job_filament_weight",
        icon="mdi:weight-gram",
        device_class=SensorDeviceClass.WEIGHT,
        native_unit_of_measurement=UnitOfMass.GRAMS,
        suggested_display_precision=1,
        state_class=SensorStateClass.MEASUREMENT,
        value_fnc=lambda state: state.job_filament_weight,
        protocols=HTTP_ONLY,
    ),
    FlashforgeSensorEntityDescription(
        key="total_filament_used",
        icon="mdi:counter",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.METERS,
        suggested_display_precision=1,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fnc=lambda state: state.total_filament,
        protocols=HTTP_ONLY,
    ),
    FlashforgeSensorEntityDescription(
        key="total_print_time",
        icon="mdi:history",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        suggested_unit_of_measurement=UnitOfTime.HOURS,
        suggested_display_precision=1,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fnc=lambda state: state.total_print_time,
        protocols=HTTP_ONLY,
    ),
    FlashforgeSensorEntityDescription(
        key="print_speed",
        icon="mdi:speedometer",
        native_unit_of_measurement="mm/s",
        state_class=SensorStateClass.MEASUREMENT,
        value_fnc=lambda state: state.print_speed,
        exists_fnc=lambda state: state.print_speed is not None,
        protocols=HTTP_ONLY,
    ),
    FlashforgeSensorEntityDescription(
        key="speed_factor",
        icon="mdi:speedometer-medium",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fnc=lambda state: state.speed_adjust,
        exists_fnc=lambda state: state.speed_adjust is not None,
        protocols=HTTP_ONLY,
    ),
    FlashforgeSensorEntityDescription(
        key="infill",
        icon="mdi:texture-box",
        native_unit_of_measurement=PERCENTAGE,
        value_fnc=lambda state: state.infill,
        exists_fnc=lambda state: state.infill is not None,
        protocols=HTTP_ONLY,
    ),
    FlashforgeSensorEntityDescription(
        key="z_offset",
        icon="mdi:arrow-collapse-vertical",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.MILLIMETERS,
        suggested_display_precision=3,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fnc=lambda state: state.z_offset,
        exists_fnc=lambda state: state.z_offset is not None,
        protocols=HTTP_ONLY,
    ),
    FlashforgeSensorEntityDescription(
        key="nozzle_size",
        icon="mdi:printer-3d-nozzle-outline",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fnc=lambda state: state.nozzle_size,
        exists_fnc=lambda state: state.nozzle_size is not None,
        protocols=HTTP_ONLY,
    ),
    FlashforgeSensorEntityDescription(
        key="free_space",
        icon="mdi:harddisk",
        device_class=SensorDeviceClass.DATA_SIZE,
        native_unit_of_measurement=UnitOfInformation.GIGABYTES,
        suggested_display_precision=2,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fnc=lambda state: state.free_space,
        exists_fnc=lambda state: state.free_space is not None,
        protocols=HTTP_ONLY,
    ),
    FlashforgeSensorEntityDescription(
        key="auto_shutdown",
        icon="mdi:power-sleep",
        device_class=SensorDeviceClass.ENUM,
        options=["on", "off"],
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fnc=lambda state: (
            None
            if state.auto_shutdown is None
            else ("on" if state.auto_shutdown else "off")
        ),
        exists_fnc=lambda state: state.auto_shutdown is not None,
        attrs_fnc=lambda state: {"minutes": state.auto_shutdown_time},
        protocols=HTTP_ONLY,
    ),
    FlashforgeSensorEntityDescription(
        key="tvoc",
        icon="mdi:air-filter",
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fnc=lambda state: state.tvoc,
        exists_fnc=lambda state: state.tvoc is not None,
        protocols=HTTP_ONLY,
    ),
    _fan("cooling_fan"),
    _fan("cooling_fan_left"),
    _fan("chamber_fan"),
    _position("x", 0),
    _position("y", 1),
    _position("z", 2),
)
TEMP_SENSORS: tuple[FlashforgeTempSensorEntityDescription, ...] = (
    FlashforgeTempSensorEntityDescription(
        key="_current",
        value_fnc=lambda temp: temp.current,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    FlashforgeTempSensorEntityDescription(
        key="_target",
        value_fnc=lambda temp: temp.target,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,  # noqa: ARG001
    config_entry: FlashForgeConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the available FlashForge sensors platform."""
    coordinator = config_entry.runtime_data
    protocol = coordinator.backend.protocol
    entities: list[SensorEntity] = [
        FlashForgeTempSensor(coordinator, description, heater)
        for heater in coordinator.data.temperatures
        for description in TEMP_SENSORS
    ]
    entities.extend(
        FlashForgeSensor(coordinator, description)
        for description in SENSORS
        if protocol in description.protocols
        and description.exists_fnc(coordinator.data)
    )
    for slot in coordinator.data.material_slots:
        entities.append(FlashForgeMaterialSlotSensor(coordinator, slot.slot_id))
        entities.append(FlashForgeMaterialSlotColourSensor(coordinator, slot.slot_id))
    async_add_entities(entities)


class FlashForgeBaseSensor(CoordinatorEntity, SensorEntity):
    """Common parts of the FlashForge sensors."""

    _attr_has_entity_name = True

    coordinator: FlashForgeDataUpdateCoordinator

    def __init__(self, coordinator: FlashForgeDataUpdateCoordinator, key: str) -> None:
        """Initialize a new Flashforge sensor."""
        super().__init__(coordinator)
        self._attr_device_info = coordinator.device_info
        # The device name (the printer) is added in front of this name.
        self._attr_name = key.replace("_", " ").strip().title()
        self._attr_unique_id = f"{coordinator.base_unique_id}_{key}"


class FlashForgeSensor(FlashForgeBaseSensor):
    """A sensor that reads one value of the printer state."""

    entity_description: FlashforgeSensorEntityDescription

    def __init__(
        self,
        coordinator: FlashForgeDataUpdateCoordinator,
        description: FlashforgeSensorEntityDescription,
    ) -> None:
        """Initialize."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> str | int | float | None:
        """Return sensor state."""
        return self.entity_description.value_fnc(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return extra details of the reading, if the sensor has any."""
        if self.entity_description.attrs_fnc is None:
            return None
        return self.entity_description.attrs_fnc(self.coordinator.data)


class FlashForgeTempSensor(FlashForgeBaseSensor):
    """Current or target temperature of one heater."""

    entity_description: FlashforgeTempSensorEntityDescription

    def __init__(
        self,
        coordinator: FlashForgeDataUpdateCoordinator,
        description: FlashforgeTempSensorEntityDescription,
        heater: str,
    ) -> None:
        """Initialize."""
        super().__init__(coordinator, f"{heater}{description.key}")
        self.entity_description = description
        self.heater = heater

    @property
    def native_value(self) -> float | None:
        """Return sensor state."""
        temp = self.coordinator.data.temperatures.get(self.heater)
        if temp is None:
            return None
        return self.entity_description.value_fnc(temp)


class FlashForgeMaterialSlotSensor(FlashForgeBaseSensor):
    """The filament loaded in one slot of the AD5X material station."""

    _attr_icon = "mdi:printer-3d-nozzle"

    _key_suffix = ""

    def __init__(
        self, coordinator: FlashForgeDataUpdateCoordinator, slot_id: int
    ) -> None:
        """Initialize."""
        super().__init__(coordinator, f"material_slot_{slot_id}{self._key_suffix}")
        self.slot_id = slot_id

    def _slot(self) -> MaterialSlot | None:
        for slot in self.coordinator.data.material_slots:
            if slot.slot_id == self.slot_id:
                return slot
        return None

    @property
    def native_value(self) -> str | None:
        """Return the material name, or "empty" when no filament is loaded."""
        slot = self._slot()
        if slot is None:
            return None
        if not slot.has_filament:
            return "empty"
        return slot.material or "unknown"

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return the colour, whether filament is loaded and if the slot is in use."""
        slot = self._slot()
        if slot is None:
            return None
        return {
            "color": slot.color,
            "has_filament": slot.has_filament,
            "active": slot.active,
        }


class FlashForgeMaterialSlotColourSensor(FlashForgeMaterialSlotSensor):
    """The colour of the filament loaded in one slot, as #RRGGBB."""

    _attr_icon = "mdi:palette"
    _key_suffix = "_colour"

    @property
    def native_value(self) -> str | None:
        """Return the colour, or nothing when the slot is empty."""
        slot = self._slot()
        if slot is None or not slot.has_filament:
            return None
        return slot.color

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return the material and whether the slot is in use."""
        slot = self._slot()
        if slot is None:
            return None
        return {
            "material": slot.material if slot.has_filament else None,
            "active": slot.active,
        }
