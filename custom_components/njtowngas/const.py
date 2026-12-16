# -*- coding: utf-8 -*-
"""常量定义"""
from __future__ import annotations

from datetime import time as dtime

DOMAIN = "njtowngas"
STORAGE_VERSION = 1

DEFAULT_SCAN_INTERVAL = 6          # 小时
DEFAULT_OCR_API = "http://192.168.10.50:7777/classification"

BASE_URL = "https://www.njcitygas.com"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    "Referer": BASE_URL + "/obs/",
    "Origin": BASE_URL,
}

# 已知维护窗口：23:30 至次日 05:00
# 官网白天也可能临时维护/抽风，窗口外查询失败时同样保留上次数据
MAINTENANCE_START = dtime(23, 30)
MAINTENANCE_END = dtime(5, 0)

MAX_LOGIN_RETRY = 6
REQUEST_TIMEOUT = 20
OCR_TIMEOUT = 15
