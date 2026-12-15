# -*- coding: utf-8 -*-
"""数据协调器 + 官网维护探测"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, time as dtime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import NJTowngasAPI, in_maintenance_window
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


def _next_probe_dt(now: datetime) -> datetime:
    """计算下一个探测时间：维护窗口内每半小时的 :00:01 / :30:01。

    从 23:30:01 开始，之后 00:00:01、00:30:01 ... 07:30:01；
    08:00 以后不再探测，直接等到当天 23:30:01。
    """
    if now.second == 0 and now.minute in (0, 30):
        cand = now.replace(second=1, microsecond=0)
    elif now.minute < 30:
        cand = now.replace(minute=30, second=1, microsecond=0)
    else:
        cand = now.replace(minute=0, second=1, microsecond=0) + timedelta(hours=1)

    # 仅保留维护窗口内的探测点（23:30:01 ~ 08:00 前）
    in_window = cand.time() >= dtime(23, 30, 1) or cand.time() < dtime(8, 0, 0)
    if not in_window:
        cand = cand.replace(hour=23, minute=30, second=1, microsecond=0)
        if cand < now:
            cand += timedelta(days=1)
    return cand


class NJTowngasCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """每 N 小时拉取一次账单数据，并在维护窗口每 30 分钟探测一次官网"""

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

        self._probe_task: asyncio.Task | None = None
        self.probe_state: dict[str, Any] = {
            "status": "idle",
            "last_probe_time": "",
            "next_probe_time": "",
            "last_probe_result": "",
            "probe_count": 0,
        }

    async def async_init(self) -> None:
        """从 Store 恢复 token / visitorId / 上次成功结果，并启动探测任务。"""
        try:
            stored = await self._store.async_load() or {}
        except Exception as e:
            _LOGGER.warning("读取本地缓存失败：%s", e)
            stored = {}
        self.api.restore_state(stored)
        self._start_probe_loop()

    def _start_probe_loop(self) -> None:
        if self._probe_task and not self._probe_task.done():
            return
        self._probe_task = self.hass.async_create_background_task(
            self._probe_loop(),
            name=f"{DOMAIN}_probe_{self.entry.entry_id}",
        )

    async def async_shutdown(self) -> None:
        """卸载/重载时取消探测任务。"""
        if self._probe_task and not self._probe_task.done():
            self._probe_task.cancel()
            try:
                await self._probe_task
            except asyncio.CancelledError:
                pass

    async def _probe_loop(self) -> None:
        """后台探测循环：23:30:01 开始，每 30 分钟探测一次。"""
        try:
            while True:
                now = datetime.now()
                next_dt = _next_probe_dt(now)
                self.probe_state["next_probe_time"] = next_dt.strftime(
                    "%Y-%m-%d %H:%M:%S"
                )

                if self.probe_state.get("status") != "probing":
                    if in_maintenance_window(now):
                        self.probe_state["status"] = "waiting"
                    else:
                        self.probe_state["status"] = "idle"

                self.async_update_listeners()

                wait = max((next_dt - now).total_seconds(), 1.0)
                _LOGGER.debug("下次官网维护探测：%s（%.1f 秒后）", next_dt, wait)
                await asyncio.sleep(wait)

                await self._run_probe()
        except asyncio.CancelledError:
            raise
        except Exception as e:
            _LOGGER.error("官网维护探测循环异常退出：%s", e)

    async def _run_probe(self) -> None:
        """执行一次验证码接口探测；成功则解除维护拦截并强制刷新数据。"""
        self.probe_state["status"] = "probing"
        self.probe_state["last_probe_time"] = datetime.now().strftime(
            "%Y-%m-%d %H:%M:%S"
        )
        self.probe_state["probe_count"] = int(
            self.probe_state.get("probe_count", 0)
        ) + 1
        self.async_update_listeners()

        ok, msg = await self.api.async_probe_code()
        self.probe_state["last_probe_result"] = msg
        _LOGGER.info("官网维护探测结果：%s（%s）", "恢复" if ok else "维护中", msg)

        if ok:
            self.api.mark_maintenance_cleared()
            try:
                await self.async_refresh()
            except Exception as e:
                _LOGGER.warning("探测成功后刷新数据异常：%s", e)

            data = self.data or {}
            if data.get("state") == "ok":
                self.probe_state["status"] = "available"
                _LOGGER.info("官网已恢复并成功更新数据")
            else:
                # 验证码能取，但数据接口仍异常：保留上次数据并继续视为维护
                self.api.clear_maintenance_cleared()
                self.probe_state["status"] = "maintenance"
        else:
            self.api.clear_maintenance_cleared()
            try:
                await self.async_refresh()
            except Exception as e:
                _LOGGER.warning("探测失败后刷新状态异常：%s", e)
            self.probe_state["status"] = "maintenance"

        self.async_update_listeners()

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            return await self.api.async_query_bill()
        except Exception as err:
            raise UpdateFailed(f"查询失败: {err}") from err
