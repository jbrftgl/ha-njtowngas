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
from .coordinator import NJTownGasCoordinator


@dataclass(frozen=True)
class NJTownGasSensorDescription(SensorEntityDescription):
    """带取值函数的描述符"""

    value_fn: Callable[[dict[str, Any]], Any] = lambda _d: None


SENSORS: tuple[NJTownGasSensorDescription, ...] = (
    NJTownGasSensorDescription(
        key="state",
        name="查询状态",
        icon="mdi:information-outline",
        value_fn=lambda d: d.get("state"),
    ),
    NJTownGasSensorDescription(
        key="arrears",
        name="欠费金额",
        icon="mdi:cash-minus",
        native_unit_of_measurement="CNY",
        device_class=SensorDeviceClass.MONETARY,
        state_class=SensorStateClass.TOTAL,
        value_fn=lambda d: d.get("arrears"),
    ),
    NJTownGasSensorDescription(
        key="year_fee",
        name="年度燃气费",
        icon="mdi:cash-multiple",
        native_unit_of_measurement="CNY",
        device_class=SensorDeviceClass.MONETARY,
        state_class=SensorStateClass.TOTAL,
        value_fn=lambda d: d.get("year_fee"),
    ),
    NJTownGasSensorDescription(
        key="year_usage",
        name="本年累计用气量",
        icon="mdi:fire",
        native_unit_of_measurement="m³",
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda d: d.get("year_usage"),
    ),
    NJTownGasSensorDescription(
        key="current_ladder",
        name="当前阶梯",
        icon="mdi:stairs-up",
        value_fn=lambda d: d.get("current_ladder"),
    ),
    NJTownGasSensorDescription(
        key="current_price",
        name="当前阶梯单价",
        icon="mdi:currency-cny",
        native_unit_of_measurement="元/m³",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d.get("current_price"),
    ),
    NJTownGasSensorDescription(
        key="level1",
        name="第一阶梯上限",
        icon="mdi:stairs",
        native_unit_of_measurement="m³",
        value_fn=lambda d: d.get("level1"),
    ),
    NJTownGasSensorDescription(
        key="level2",
        name="第二阶梯上限",
        icon="mdi:stairs",
        native_unit_of_measurement="m³",
        value_fn=lambda d: d.get("level2"),
    ),
    NJTownGasSensorDescription(
        key="balance",
        name="账户余额",
        icon="mdi:cash",
        native_unit_of_measurement="CNY",
        device_class=SensorDeviceClass.MONETARY,
        state_class=SensorStateClass.TOTAL,
        value_fn=lambda d: d.get("balance"),
    ),
    NJTownGasSensorDescription(
        key="left_con",
        name="剩余气量",
        icon="mdi:gas-cylinder",
        native_unit_of_measurement="m³",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d.get("left_con"),
    ),
    NJTownGasSensorDescription(
        key="usage_month",
        name="本次用量",
        icon="mdi:fire",
        native_unit_of_measurement="m³",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d.get("usage_month"),
    ),
    NJTownGasSensorDescription(
        key="usage_total",
        name="累计用气量",
        icon="mdi:counter",
        native_unit_of_measurement="m³",
        device_class=SensorDeviceClass.GAS,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda d: d.get("usage_total"),
    ),
    NJTownGasSensorDescription(
        key="last_reading",
        name="上次抄表读数",
        icon="mdi:numeric",
        native_unit_of_measurement="m³",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d.get("last_reading"),
    ),
    NJTownGasSensorDescription(
        key="read_date",
        name="抄表日期",
        icon="mdi:calendar-check",
        value_fn=lambda d: d.get("readDate"),
    ),
    NJTownGasSensorDescription(
        key="update_time",
        name="更新时间",
        icon="mdi:clock-outline",
        value_fn=lambda d: d.get("updateTime"),
    ),
    NJTownGasSensorDescription(
        key="last_attempt_time",
        name="上次尝试时间",
        icon="mdi:clock-alert-outline",
        value_fn=lambda d: d.get("lastAttemptTime"),
    ),
    NJTownGasSensorDescription(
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
    coordinator: NJTownGasCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(NJTownGasSensor(coordinator, desc) for desc in SENSORS)


class NJTownGasSensor(CoordinatorEntity[NJTownGasCoordinator], SensorEntity):
    """单一传感器"""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: NJTownGasCoordinator,
        description: NJTownGasSensorDescription,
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

        fs = getattr(coordinator.api, "_family_size", 3)
        if description.key == "level1":
            self._attr_name = (
                "第一阶梯上限（默认3人）" if fs <= 3 else f"第一阶梯上限（{fs}人）"
            )
        elif description.key == "level2":
            self._attr_name = (
                "第二阶梯上限（默认3人）" if fs <= 3 else f"第二阶梯上限（{fs}人）"
            )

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
            # 所有实体统一暴露，卡片可直接读取
            "family_size": data.get("family_size", 3),
            "level1": data.get("level1", 400.0),
            "level2": data.get("level2", 1100.0),
            "current_ladder": data.get("current_ladder", ""),
            "current_price": data.get("current_price", 3.03),
            "ladder_rule": data.get("ladder_rule", ""),
        }

        errors = data.get("errors") or {}
        if errors:
            attrs["errors"] = errors

        if self.entity_description.key == "bill_history":
            attrs["history"] = data.get("billHistory", [])

        return attrs
