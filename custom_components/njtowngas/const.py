# -*- coding: utf-8 -*-
"""常量定义"""
from __future__ import annotations

from datetime import time as dtime

DOMAIN = "njtowngas"
STORAGE_VERSION = 1

DEFAULT_SCAN_INTERVAL = 6          # 小时
DEFAULT_OCR_API = "http://192.168.10.50:7777/classification"
DEFAULT_FAMILY_SIZE = 3            # 默认3人及以下：400 / 1100

# 家庭人口阶梯规则
LADDER_PER_PERSON_L1 = 125.0       # 4人及以上：每人第一档 125 m³/年
LADDER_PER_PERSON_L2 = 285.0       # 4人及以上：每人第二档 285 m³/年
LADDER_DEFAULT_L1 = 400.0          # 3人及以下：第一档 400 m³/年
LADDER_DEFAULT_L2 = 1100.0         # 3人及以下：第二档 1100 m³/年

# 阶梯单价（元/m³）
PRICE_TIER_1 = 3.03
PRICE_TIER_2 = 3.64
PRICE_TIER_3 = 4.24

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
MAINTENANCE_START = dtime(23, 30)
MAINTENANCE_END = dtime(5, 0)

MAX_LOGIN_RETRY = 6
REQUEST_TIMEOUT = 20
OCR_TIMEOUT = 15
