# -*- coding: utf-8 -*-
"""数据协调器"""
from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import NJTowngasAPI
from .const import (
    DOMAIN,
    DEFAULT_OCR_API,
    DEFAULT_SCAN_INTERVAL,
    STORAGE_VERSION,
)

_LOGGER = logging.getLogger(__name__)


def entry_config(entry: ConfigEntry) -> dict[str, Any]:
    conf = dict(entry.data)
    conf.update(entry.options)
    return conf


class NJTowngasCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """每 N 小时拉取一次账单数据"""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.entry = entry
        conf = entry_config(entry)
        interval = int(conf.get("scan_interval", DEFAULT_SCAN_INTERVAL))
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{entry.entry_id}",
            update_interval=timedelta(hours=interval),
        )

        self._store = Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}")
        session = async_get_clientsession(hass)
        self.api = NJTowngasAPI(
            session,
            store=self._store,
            account=conf["account"],
            password=conf.get("password", ""),
            cust_id=conf["cust_id"],
            visitor_id=conf.get("visitor_id", ""),
            auto_login=conf.get("auto_login", True),
            ocr_api=conf.get("ocr_api", DEFAULT_OCR_API),
            token=conf.get("token"),
        )

    async def async_init(self) -> None:
        """从 Store 加载 token / visitorId（优先级低于 entry.data）"""
        try:
            stored = await self._store.async_load() or {}
        except Exception as e:  # noqa: BLE001
            _LOGGER.warning("读取本地缓存失败：%s", e)
            stored = {}
        if not self.api.token and stored.get("token"):
            self.api.set_token(stored["token"])
        if not self.api.visitor_id and stored.get("visitor_id"):
            self.api.set_visitor_id(stored["visitor_id"])

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            return await self.api.async_query_bill()
        except Exception as err:  # noqa: BLE001
            raise UpdateFailed(f"查询失败: {err}") from err
