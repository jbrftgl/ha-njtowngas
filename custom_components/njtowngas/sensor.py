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


SENSORS: tuple[NJTongasSensorDescription, ...] = (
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
        state_class=SensorStateClass.TOTAL,  # <--- 修复：将 MEASUREMENT 改为 TOTAL
        value_fn=lambda d: d.get("arrears"),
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
        key="bill_history",
        name="历史账单",
        icon="mdi:receipt-text-clock",
        # 优化：状态显示最新一期的账单月份，而不是冰冷的数字
        value_fn=lambda d: (
            f"{str(d.get('data', [])[0].get('billMonth', ''))[:4]}-{str(d.get('data', [])[0].get('billMonth', ''))[4:]}"
            if d.get("data") and len(str(d.get("data", [])[0].get("billMonth", ""))) == 6
            else (
                d.get("billHistory", [{}])[-1].get("billMonth", "无数据") 
                if d.get("billHistory") else "无数据"
            )
        ),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: NJTowngasCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(NJTownGasSensor(coordinator, desc) for desc in SENSORS)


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
            "model": "queryTrans + getPersonalCenterInfo + billInfo",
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
        attrs = {
            "msg": data.get("msg", ""),
            "update_time": data.get("updateTime", ""),
        }
        
        # 针对历史账单传感器，格式化数据并塞进属性中
        if self.entity_description.key == "bill_history":
            # 兼容官方 API 返回的 "data" 列表
            raw_history = data.get("data", []) or data.get("billHistory", [])
            formatted_history = []
            
            for item in raw_history:
                raw_month = item.get("billMonth", "")
                # 将 '202611' 转换成 '2026-11'
                formatted_month = f"{raw_month[:4]}-{raw_month[4:]}" if len(str(raw_month)) == 6 else str(raw_month)
                
                # 官方 API 用气量字段是 'tc'
                usage_val = item.get("tc") if item.get("tc") is not None else item.get("usage", 0)
                
                formatted_history.append({
                    "billMonth": formatted_month,
                    "usage": usage_val,
                    "totFee": item.get("totFee", 0),
                    "ispaid": item.get("ispaid", "0")
                })
            
            # 按月份倒序（最新的在最前）
            formatted_history.sort(key=lambda x: x["billMonth"], reverse=True)
            attrs["history"] = formatted_history
            
        return attrs
