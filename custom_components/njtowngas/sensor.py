# -*- coding: utf-8 -*-
"""传感器实体"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import NJTowngasCoordinator


@dataclass(frozen=True)
class NJTowngasSensorDescription(SensorEntityDescription):
    """带取值函数的描述符"""

    value_fn: Callable[[dict[str, Any]], Any] = lambda _d: None


SENSORS: tuple[NJTowngasSensorDescription, ...] = (
    NJTowngasSensorDescription(
        key="state",
        translation_key="state",
        icon="mdi:information-outline",
        value_fn=lambda d: d.get("state"),
    ),
    NJTowngasSensorDescription(
        key="arrears",
        translation_key="arrears",
        icon="mdi:cash-minus",
        native_unit_of_measurement="CNY",
        device_class=SensorDeviceClass.MONETARY,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d.get("arrears"),
    ),
    NJTowngasSensorDescription(
        key="balance",
        translation_key="balance",
        icon="mdi:cash",
        native_unit_of_measurement="CNY",
        device_class=SensorDeviceClass.MONETARY,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d.get("balance"),
    ),
    NJTowngasSensorDescription(
        key="prepay_amt",
        translation_key="prepay_amt",
        icon="mdi:cash-plus",
        native_unit_of_measurement="CNY",
        device_class=SensorDeviceClass.MONETARY,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d.get("prepayAmt"),
    ),
    NJTowngasSensorDescription(
        key="total_rcvbl_amt",
        translation_key="total_rcvbl_amt",
        icon="mdi:file-document-outline",
        native_unit_of_measurement="CNY",
        device_class=SensorDeviceClass.MONETARY,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d.get("totalRcvblAmt"),
    ),
    NJTowngasSensorDescription(
        key="total_penalty",
        translation_key="total_penalty",
        icon="mdi:alert-octagon-outline",
        native_unit_of_measurement="CNY",
        device_class=SensorDeviceClass.MONETARY,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d.get("totalPenalty"),
    ),
    NJTowngasSensorDescription(
        key="latest_ym",
        translation_key="latest_ym",
        icon="mdi:calendar-month",
        value_fn=lambda d: d.get("latestYm"),
    ),
    NJTowngasSensorDescription(
        key="usage_month",
        translation_key="usage_month",
        icon="mdi:fire",
        native_unit_of_measurement="m³",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d.get("usage_month"),
    ),
    NJTowngasSensorDescription(
        key="usage_total",
        translation_key="usage_total",
        icon="mdi:counter",
        native_unit_of_measurement="m³",
        device_class=SensorDeviceClass.GAS,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda d: d.get("usage_total"),
    ),
    NJTowngasSensorDescription(
        key="last_reading",
        translation_key="last_reading",
        icon="mdi:numeric",
        native_unit_of_measurement="m³",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d.get("last_reading"),
    ),
    NJTowngasSensorDescription(
        key="read_date",
        translation_key="read_date",
        icon="mdi:calendar-check",
        value_fn=lambda d: d.get("readDate"),
    ),
    NJTowngasSensorDescription(
        key="update_time",
        translation_key="update_time",
        icon="mdi:clock-outline",
        value_fn=lambda d: d.get("updateTime"),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: NJTowngasCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        NJTowngasSensor(coordinator, desc) for desc in SENSORS
    )


class NJTowngasSensor(CoordinatorEntity[NJTownngasCoordinator], SensorEntity):
    """单一传感器"""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: NJTowngasCoordinator,
        description: NJTowngasSensorDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.entry.entry_id}_{description.key}"
        self._attr_device_info = {
            "identifiers": {(DOMAIN, coordinator.entry.entry_id)},
            "name": "南京港华燃气",
            "manufacturer": "南京港华燃气",
            "model": "queryTrans + getPersonalCenterInfo",
        }

    @property
    def native_value(self):
        data = self.coordinator.data or {}
        try:
            return self.entity_description.value_fn(data)
        except Exception:  # noqa: BLE001
            return None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        data = self.coordinator.data or {}
        return {
            "msg": data.get("msg", ""),
            "update_time": data.get("updateTime", ""),
        }