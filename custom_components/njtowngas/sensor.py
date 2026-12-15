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

from .api import in_maintenance_window
from .const import DOMAIN
from .coordinator import NJTowngasCoordinator


@dataclass(frozen=True)
class NJTowngasSensorDescription(SensorEntityDescription):
    """带取值函数的描述符"""

    value_fn: Callable[[dict[str, Any]], Any] = lambda _d: None


SENSORS: tuple[NJTowngasSensorDescription, ...] = (
    NJTowngasSensorDescription(
        key="state",
        name="查询状态",
        icon="mdi:information-outline",
        value_fn=lambda d: d.get("state"),
    ),
    NJTowngasSensorDescription(
        key="arrears",
        name="欠费金额",
        icon="mdi:cash-minus",
        native_unit_of_measurement="CNY",
        device_class=SensorDeviceClass.MONETARY,
        state_class=SensorStateClass.TOTAL,
        value_fn=lambda d: d.get("arrears"),
    ),
    NJTowngasSensorDescription(
        key="balance",
        name="账户余额",
        icon="mdi:cash",
        native_unit_of_measurement="CNY",
        device_class=SensorDeviceClass.MONETARY,
        state_class=SensorStateClass.TOTAL,
        value_fn=lambda d: d.get("balance"),
    ),
    NJTowngasSensorDescription(
        key="left_con",
        name="剩余气量",
        icon="mdi:gas-cylinder",
        native_unit_of_measurement="m³",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d.get("left_con"),
    ),
    NJTowngasSensorDescription(
        key="usage_month",
        name="本次用量",
        icon="mdi:fire",
        native_unit_of_measurement="m³",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d.get("usage_month"),
    ),
    NJTowngasSensorDescription(
        key="usage_total",
        name="累计用气量",
        icon="mdi:counter",
        native_unit_of_measurement="m³",
        device_class=SensorDeviceClass.GAS,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda d: d.get("usage_total"),
    ),
    NJTowngasSensorDescription(
        key="last_reading",
        name="上次抄表读数",
        icon="mdi:numeric",
        native_unit_of_measurement="m³",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d.get("last_reading"),
    ),
    NJTowngasSensorDescription(
        key="read_date",
        name="抄表日期",
        icon="mdi:calendar-check",
        value_fn=lambda d: d.get("readDate"),
    ),
    NJTowngasSensorDescription(
        key="update_time",
        name="更新时间",
        icon="mdi:clock-outline",
        value_fn=lambda d: d.get("updateTime"),
    ),
    NJTowngasSensorDescription(
        key="last_attempt_time",
        name="上次尝试时间",
        icon="mdi:clock-alert-outline",
        value_fn=lambda d: d.get("lastAttemptTime"),
    ),
    NJTowngasSensorDescription(
        key="bill_history",
        name="历史账单",
        icon="mdi:receipt-text-clock",
        value_fn=lambda d: (
            d["billHistory"][-1].get("billMonth") or None
            if d.get("billHistory")
            else None
        ),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: NJTowngasCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities: list[SensorEntity] = [
        NJTowngasSensor(coordinator, desc) for desc in SENSORS
    ]
    entities.append(NJTowngasProbeSensor(coordinator))
    async_add_entities(entities)


class NJTowngasSensor(CoordinatorEntity[NJTowngasCoordinator], SensorEntity):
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
            "model": "getPersonalCenterInfo + billInfo",
        }

    @property
    def native_value(self):
        data = self.coordinator.data or {}
        try:
            return self.entity_description.value_fn(data)
        except Exception:
            return None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        data = self.coordinator.data or {}
        attrs: dict[str, Any] = {
            "msg": data.get("msg", ""),
            "update_time": data.get("updateTime", ""),
            "last_attempt_time": data.get("lastAttemptTime", ""),
        }

        errors = data.get("errors") or {}
        if errors:
            attrs["errors"] = errors

        if self.entity_description.key == "bill_history":
            attrs["history"] = data.get("billHistory", [])

        return attrs


class NJTowngasProbeSensor(CoordinatorEntity[NJTowngasCoordinator], SensorEntity):
    """官网维护探测传感器"""

    _attr_has_entity_name = True
    _attr_name = "官网维护探测"
    _attr_icon = "mdi:server-network"

    def __init__(self, coordinator: NJTowngasCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_maintenance_probe"
        self._attr_device_info = {
            "identifiers": {(DOMAIN, coordinator.entry.entry_id)},
            "name": "南京港华燃气",
            "manufacturer": "南京港华燃气",
            "model": "getPersonalCenterInfo + billInfo",
        }

    @property
    def native_value(self) -> Any:
        return (self.coordinator.probe_state or {}).get("status", "idle")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        ps = dict(self.coordinator.probe_state or {})
        ps["in_maintenance_window"] = in_maintenance_window()
        ps["maintenance_cleared"] = self.coordinator.api.maintenance_cleared
        ps["probe_rule"] = "23:30:01 起每 30 分钟请求一次验证码，返回有效图片即视为维护结束"
        return ps
