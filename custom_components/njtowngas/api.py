# -*- coding: utf-8 -*-
"""异步 API 客户端（aiohttp）"""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import re
import time
import uuid
from datetime import datetime
from typing import Any, Optional

import aiohttp

from .const import (
    BASE_URL,
    HEADERS,
    MAINTENANCE_START,
    MAINTENANCE_END,
    MAX_LOGIN_RETRY,
    OCR_TIMEOUT,
    REQUEST_TIMEOUT,
)

_LOGGER = logging.getLogger(__name__)


class NJTowngasAuthError(Exception):
    """登录/鉴权失败"""


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def in_maintenance_window(now: Optional[datetime] = None) -> bool:
    """判断是否在维护窗口内（23:00-08:00）"""
    now = now or datetime.now()
    t = now.time()
    if MAINTENANCE_START <= MAINTENANCE_END:
        return MAINTENANCE_START <= t < MAINTENANCE_END
    return t >= MAINTENANCE_START or t < MAINTENANCE_END


def parse_safe_float(value: Any, default: float = 0.0) -> float:
    ...
