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
from homeassistant.const import PERCENTAGE, UnitOfTemperature, UnitOfTime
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


@dataclass(frozen=True, kw_only=True)
class FlashforgeSensorEntityDescription(SensorEntityDescription):
    """Sensor entity description with a function that reads the value."""

    value_fnc: Callable[[PrinterState], str | int | float | None]
    protocols: frozenset[str] = ALL_PROTOCOLS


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
    )
    entities.extend(
        FlashForgeMaterialSlotSensor(coordinator, slot.slot_id)
        for slot in coordinator.data.material_slots
    )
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

    def __init__(
        self, coordinator: FlashForgeDataUpdateCoordinator, slot_id: int
    ) -> None:
        """Initialize."""
        super().__init__(coordinator, f"material_slot_{slot_id}")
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
