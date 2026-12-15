"""Sensor platform for Brunner Heating.

Entity definitions mirror docs/sensor-map.md. The descriptions below are the
scaffold; the coordinator fills their values once per-screen OCR is implemented
in the poller build. Each key here must match a key produced by the coordinator.
"""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    UnitOfEnergy,
    UnitOfPower,
    UnitOfPressure,
    UnitOfTemperature,
    UnitOfVolumeFlowRate,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import BrunnerConfigEntry
from .coordinator import BrunnerCoordinator
from .entity import brunner_device_info


@dataclass(frozen=True, kw_only=True)
class BrunnerSensorDescription(SensorEntityDescription):
    """A sensor backed by a coordinator data key."""

    value_key: str


def _t(key: str) -> BrunnerSensorDescription:
    return BrunnerSensorDescription(
        key=key,
        value_key=key,
        translation_key=key,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
    )


def _flow(key: str) -> BrunnerSensorDescription:
    return BrunnerSensorDescription(
        key=key, value_key=key, translation_key=key,
        native_unit_of_measurement=UnitOfVolumeFlowRate.LITERS_PER_MINUTE,
        state_class=SensorStateClass.MEASUREMENT,
    )


def _power(key: str) -> BrunnerSensorDescription:
    return BrunnerSensorDescription(
        key=key, value_key=key, translation_key=key,
        native_unit_of_measurement=UnitOfPower.KILO_WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
    )


def _energy(key: str) -> BrunnerSensorDescription:
    return BrunnerSensorDescription(
        key=key, value_key=key, translation_key=key,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
    )


def _pressure(key: str) -> BrunnerSensorDescription:
    return BrunnerSensorDescription(
        key=key, value_key=key, translation_key=key,
        native_unit_of_measurement=UnitOfPressure.BAR,
        device_class=SensorDeviceClass.PRESSURE,
        state_class=SensorStateClass.MEASUREMENT,
    )


# Keys MUST match the region keys produced by the coordinator (regions.py).
SENSORS: tuple[BrunnerSensorDescription, ...] = (
    # Heat pump (BWP Sensors screen)
    BrunnerSensorDescription(
        key="bwp_cop", value_key="bwp_cop", translation_key="bwp_cop",
        state_class=SensorStateClass.MEASUREMENT,
    ),
    _flow("bwp_flow_rate"),
    _t("bwp_flow_temp"),
    _t("bwp_return_temp"),
    _t("bwp_air_intake_temp"),
    _power("bwp_heating_power"),
    _pressure("bwp_pressure_high"),
    _pressure("bwp_pressure_low"),
    # System overview
    _t("outdoor_temp"),
    _power("solar_pv_power"),
    _power("fireplace_power"),
    _t("buffer_top_temp"),
    _t("buffer_middle_temp"),
    _t("buffer_bottom_temp"),
    _pressure("buffer_pressure"),
    # Heating circuit 1
    _t("hk1_flow_set"),
    _t("hk1_flow_actual"),
    _t("hk1_return_actual"),
    _flow("hk1_flow_rate"),
    # Hot water
    _t("dhw_set_temp"),
    # Wood stove (EOS)
    _t("combustion_chamber_temp"),
    _power("stove_power"),
    _t("stove_flow_temp"),
    _t("stove_return_temp"),
    BrunnerSensorDescription(
        key="stove_yield_today", value_key="stove_yield_today", translation_key="stove_yield_today",
        native_unit_of_measurement="kWh",
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
    ),
    BrunnerSensorDescription(
        key="stove_state", value_key="stove_state", translation_key="stove_state",
    ),
    # Heat pump energy (Heizung -> BWP -> Waermeertraege / BWP Verbrauch).
    # Electrical consumption is the Energy-dashboard source ("Individual
    # devices"); "today" has 0.1 kWh resolution and resets at midnight, which
    # total_increasing handles. The lifetime total is whole kWh only.
    _energy("bwp_energy_today"),
    _energy("bwp_energy_total"),
    _energy("bwp_heat_today"),
    # Text enums (whole-region template match; None when state not yet seeded)
    BrunnerSensorDescription(
        key="bwp_status", value_key="bwp_status", translation_key="bwp_status",
    ),
    BrunnerSensorDescription(
        key="bwp_mode", value_key="bwp_mode", translation_key="bwp_mode",
    ),
    BrunnerSensorDescription(
        key="bwp_defrost", value_key="bwp_defrost", translation_key="bwp_defrost",
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: BrunnerConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Brunner sensors from a config entry."""
    coordinator = entry.runtime_data
    async_add_entities(
        BrunnerSensor(coordinator, entry.entry_id, desc) for desc in SENSORS
    )


class BrunnerSensor(CoordinatorEntity[BrunnerCoordinator], SensorEntity):
    """A single value read off the Brunner touchdisplay."""

    _attr_has_entity_name = True
    entity_description: BrunnerSensorDescription

    def __init__(
        self,
        coordinator: BrunnerCoordinator,
        entry_id: str,
        description: BrunnerSensorDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{entry_id}_{description.key}"
        self._attr_device_info = brunner_device_info(entry_id)

    @property
    def native_value(self) -> object:
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.get(self.entity_description.value_key)
