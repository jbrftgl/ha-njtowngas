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
        # 无历史账单时返回 None -> 实体显示 unknown，而不是字符串 "无数据"
        # 完整历史列表见 extra_state_attributes["history"]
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
    async_add_entities(NJTowngasSensor(coordinator, desc) for desc in SENSORS)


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
            "model": "燃气费账户",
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

        # 暴露各接口失败原因，方便排查
        errors = data.get("errors") or {}
        if errors:
            attrs["errors"] = errors

        # 历史账单明细放属性里（升序，旧 -> 新）
        if self.entity_description.key == "bill_history":
            attrs["history"] = data.get("billHistory", [])

        return attrs
