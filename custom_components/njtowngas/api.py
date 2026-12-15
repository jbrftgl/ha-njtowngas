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
    """判断是否在已知维护窗口内（23:30-08:00）"""
    now = now or datetime.now()
    t = now.time()
    if MAINTENANCE_START <= MAINTENANCE_END:
        return MAINTENANCE_START <= t < MAINTENANCE_END
    return t >= MAINTENANCE_START or t < MAINTENANCE_END


def parse_safe_float(value: Any, default: float = 0.0) -> float:
    if value is None:
        return default
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip().replace(",", "")
    if s in ("", "null", "None", "-"):
        return default
    try:
        return float(s)
    except (ValueError, TypeError):
        return default


def gen_random_cell() -> str:
    return str(int(time.time() * 1000) % 10000000)


def gen_visitor_id() -> str:
    return uuid.uuid4().hex


class NJTowngasAPI:
    """南京港华燃气异步客户端"""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        store=None,
        *,
        account: str,
        password: str,
        cust_id: str,
        visitor_id: str = "",
        auto_login: bool = True,
        ocr_api: str,
        token: Optional[str] = None,
    ) -> None:
        self._session = session
        self._store = store
        self._account = account
        self._password = password
        self._cust_id = cust_id
        self._visitor_id = visitor_id
        self._auto_login = auto_login
        self._ocr_api = ocr_api
        self._token = token

        self._last_history: list[dict[str, Any]] = []
        self._last_result: dict[str, Any] = {}
        # 探测确认维护已结束后，允许在已知维护窗口内继续查询
        self._maintenance_cleared: bool = False

    @property
    def token(self) -> Optional[str]:
        return self._token

    @property
    def visitor_id(self) -> str:
        return self._visitor_id

    def set_token(self, token: Optional[str]) -> None:
        self._token = token

    def set_visitor_id(self, vid: str) -> None:
        self._visitor_id = vid

    def mark_maintenance_cleared(self) -> None:
        self._maintenance_cleared = True

    def clear_maintenance_cleared(self) -> None:
        self._maintenance_cleared = False

    @property
    def maintenance_cleared(self) -> bool:
        return self._maintenance_cleared

    async def async_save_state(self) -> None:
        """持久化 account / token / visitorId / 上次成功结果到 HA .storage。"""
        if self._store is None:
            return
        payload: dict[str, Any] = {
            "account": self._account,
            "token": self._token,
            "visitor_id": self._visitor_id,
        }
        if self._last_result:
            payload["last_result"] = self._last_result
        if self._last_history:
            payload["last_history"] = self._last_history
        try:
            await self._store.async_save(payload)
        except Exception as e:
            _LOGGER.warning("保存状态失败：%s", e)

    def restore_state(self, stored: dict[str, Any]) -> None:
        """从 Store 恢复 token / visitorId / 上次成功结果（账号变化时忽略旧缓存）。"""
        stored_account = stored.get("account")
        if stored_account and stored_account != self._account:
            _LOGGER.info(
                "检测到登录账号变更（%s -> %s），忽略旧账号缓存",
                stored_account,
                self._account,
            )
            return

        if not self._token and stored.get("token"):
            self._token = stored["token"]
        if not self._visitor_id and stored.get("visitor_id"):
            self._visitor_id = stored["visitor_id"]
        if isinstance(stored.get("last_result"), dict) and stored["last_result"]:
            self._last_result = stored["last_result"]
        if isinstance(stored.get("last_history"), list) and stored["last_history"]:
            self._last_history = stored["last_history"]
        elif self._last_result.get("billHistory"):
            self._last_history = self._last_result["billHistory"]

    async def _ensure_visitor(self) -> None:
        if not self._visitor_id:
            self._visitor_id = gen_visitor_id()
            await self.async_save_state()

    def _headers(self) -> dict[str, str]:
        h = dict(HEADERS)
        if self._token:
            h["token"] = self._token
        return h

    async def async_probe_code(self) -> tuple[bool, str]:
        """探测官网是否恢复：请求验证码接口，返回有效图片即视为恢复。

        不带 token，避免旧 token 干扰；只检查官网是否能正常返回验证码图片。
        """
        url = f"{BASE_URL}/web/api/getCode"
        random_cell = gen_random_cell()
        timeout = aiohttp.ClientTimeout(total=REQUEST_TIMEOUT)
        try:
            async with self._session.get(
                url,
                params={"cell": random_cell},
                headers=dict(HEADERS),
                timeout=timeout,
            ) as resp:
                if resp.status != 200:
                    return False, f"HTTP {resp.status}"

                img = await resp.read()
                ctype = (resp.headers.get("Content-Type") or "").lower()

            if not img or len(img) < 100:
                return False, f"返回内容过小（{len(img)} 字节），可能仍是维护页"

            is_image = (
                img[:2] == b"\xff\xd8"          # JPEG
                or img[:4] == b"\x89PNG"        # PNG
                or img[:3] == b"GIF"            # GIF
                or "image" in ctype
            )
            if not is_image:
                preview = img[:80].decode("utf-8", errors="ignore").replace("\n", " ")
                return False, f"返回非图片内容，可能仍是维护页：{preview[:80]}"

            return True, f"验证码正常返回（{len(img)} 字节）"
        except Exception as e:
            return False, f"{type(e).__name__}: {e}"

    async def _get_code(self, random_cell: str) -> bytes:
        url = f"{BASE_URL}/web/api/getCode"
        timeout = aiohttp.ClientTimeout(total=REQUEST_TIMEOUT)
        async with self._session.get(
            url, params={"cell": random_cell}, headers=self._headers(), timeout=timeout
        ) as resp:
            if resp.status != 200:
                raise RuntimeError(f"获取验证码失败 HTTP {resp.status}")
            img = await resp.read()
        if not img or len(img) < 100:
            raise RuntimeError(f"验证码图片过小（{len(img)} 字节）")
        return img

    async def _recognize_captcha(self, img: bytes) -> str:
        b64 = base64.b64encode(img).decode()
        timeout = aiohttp.ClientTimeout(total=OCR_TIMEOUT)
        try:
            async with self._session.post(
                self._ocr_api, json={"image": b64}, timeout=timeout
            ) as resp:
                if resp.status != 200:
                    _LOGGER.warning("OCR 服务 HTTP %s", resp.status)
                    return ""
                raw = (await resp.text()).strip()
        except Exception as e:
            _LOGGER.warning("OCR 服务异常：%s", e)
            return ""

        text = ""
        try:
            data = json.loads(raw)
            if isinstance(data, str):
                text = data
            elif isinstance(data, dict):
                for key in ("result", "data", "text", "code_text", "captcha", "msg", "code"):
                    val = data.get(key)
                    if isinstance(val, str) and val.strip():
                        text = val
                        break
        except ValueError:
            text = raw

        cleaned = re.sub(r"[^0-9a-zA-Z]", "", text).lower()
        _LOGGER.debug("OCR 原始返回：%r -> 清洗后：%r", raw[:80], cleaned)
        return cleaned

    async def _login(self, code: str, random_cell: str) -> dict[str, Any]:
        url = f"{BASE_URL}/web/api/getLogin"
        payload = {
            "cell": self._account,
            "password": self._password,
            "code": code,
            "randomCell": int(random_cell),
            "visitorId": self._visitor_id,
        }
        timeout = aiohttp.ClientTimeout(total=REQUEST_TIMEOUT)
        async with self._session.post(
            url, json=payload, headers=self._headers(), timeout=timeout
        ) as resp:
            text = await resp.text()
            if resp.status != 200:
                raise RuntimeError(f"登录请求失败 HTTP {resp.status}: {text[:300]}")
        try:
            return json.loads(text)
        except ValueError as e:
            raise RuntimeError(f"登录响应非 JSON: {text[:300]}") from e

    async def async_login(self) -> tuple[bool, str]:
        if not self._password:
            return False, "未配置密码"

        await self._ensure_visitor()

        for attempt in range(1, MAX_LOGIN_RETRY + 1):
            try:
                random_cell = gen_random_cell()
                img = await self._get_code(random_cell)
                code = await self._recognize_captcha(img)
                if len(code) < 4:
                    _LOGGER.debug("验证码识别过短（第 %s 次），重试", attempt)
                    continue

                result = await self._login(code, random_cell)
                resp_code = result.get("code")
                resp_msg = result.get("msg") or ""
                token = result.get("data")

                if resp_code == 0 and isinstance(token, str) and len(token) > 20:
                    self._token = token
                    new_vid = result.get("visitorId")
                    if isinstance(new_vid, str) and new_vid.strip():
                        self._visitor_id = new_vid.strip()
                    await self.async_save_state()
                    _LOGGER.info("登录成功")
                    return True, "登录成功"

                if any(k in str(resp_msg) for k in ("验证码", "校验", "code", "图形")):
                    _LOGGER.debug("验证码错误：%s，重试", resp_msg)
                    continue

                return False, str(resp_msg) or f"登录失败（code={resp_code}）"

            except Exception as e:
                _LOGGER.warning("登录第 %s 次异常：%s: %s", attempt, type(e).__name__, e)
                await asyncio.sleep(1)

        return False, f"连续 {MAX_LOGIN_RETRY} 次登录失败"

    async def _api_query_trans(self) -> dict[str, Any]:
        """保留不调用：原费用接口"""
        url = f"{BASE_URL}/web/api/queryTrans"
        params = {
            "queryValue": self._cust_id,
            "acctOrgNo": "",
            "busiType": "11",
            "queryType": "0",
            "bgnYm": "",
            "endYm": "",
            "extend": "",
            "key": self._account,
            "visitorId": self._visitor_id,
        }
        timeout = aiohttp.ClientTimeout(total=REQUEST_TIMEOUT)
        async with self._session.post(
            url, params=params, data=b"", headers=self._headers(), timeout=timeout
        ) as resp:
            text = await resp.text()
            if resp.status != 200:
                raise RuntimeError(f"queryTrans HTTP {resp.status}: {text[:300]}")
            return json.loads(text)

    async def _api_personal_center(self) -> dict[str, Any]:
        url = f"{BASE_URL}/web/api/getPersonalCenterInfo"
        params = {
            "custId": self._cust_id,
            "key": self._account,
            "visitorId": self._visitor_id,
        }
        timeout = aiohttp.ClientTimeout(total=REQUEST_TIMEOUT)
        async with self._session.get(
            url, params=params, headers=self._headers(), timeout=timeout
        ) as resp:
            text = await resp.text()
            if resp.status != 200:
                raise RuntimeError(f"getPersonalCenterInfo HTTP {resp.status}: {text[:300]}")
            return json.loads(text)

    async def _api_bill_info(self) -> dict[str, Any]:
        url = f"{BASE_URL}/web/api/billInfo"
        params = {
            "custId": self._cust_id,
            "userId": self._account,
            "key": self._account,
            "visitorId": self._visitor_id,
        }
        timeout = aiohttp.ClientTimeout(total=REQUEST_TIMEOUT)
        async with self._session.get(
            url, params=params, headers=self._headers(), timeout=timeout
        ) as resp:
            text = await resp.text()
            if resp.status != 200:
                raise RuntimeError(f"billInfo HTTP {resp.status}: {text[:300]}")
            return json.loads(text)

    @staticmethod
    def _parse_trans(data: dict[str, Any]) -> dict[str, Any]:
        rtn_code = str(data.get("rtnCode", ""))
        rtn_msg = (data.get("rtnMsg") or "").strip()
        if rtn_code != "9999":
            return {"ok": False, "msg": rtn_msg or f"rtnCode={rtn_code}"}

        det = data.get("rcvblDet") or []
        latest_ym = ""
        if isinstance(det, list) and det:
            latest_ym = str(det[-1].get("ym", "") or "")

        return {
            "ok": True,
            "msg": rtn_msg or "ok",
            "totalOweAmt": parse_safe_float(data.get("totalOweAmt")),
            "balance": parse_safe_float(data.get("balance")),
            "prepayAmt": parse_safe_float(data.get("prepayAmt")),
            "totalRcvblAmt": parse_safe_float(data.get("totalRcvblAmt")),
            "totalRcvdAmt": parse_safe_float(data.get("totalRcvdAmt")),
            "totalPenalty": parse_safe_float(data.get("totalPenalty")),
            "latestYm": latest_ym,
        }

    @staticmethod
    def _parse_personal_center(body: dict[str, Any]) -> dict[str, Any]:
        if not body or body.get("code") != 0:
            return {
                "ok": False,
                "msg": (body or {}).get("msg") or f"code={(body or {}).get('code')}",
            }
        d = body.get("data") or {}
        if not d:
            return {"ok": False, "msg": "data 为空"}

        cur = parse_safe_float(d.get("curRead"))
        last = parse_safe_float(d.get("lastRead"))
        tc = parse_safe_float(d.get("tc"))
        if tc == 0 and cur > last:
            tc = cur - last

        return {
            "ok": True,
            "usage_month": tc,
            "usage_total": cur,
            "last_reading": last,
            "readDate": d.get("readDate", "") or "",
            "leftCon": parse_safe_float(d.get("leftCon")),
            "balance_pc": parse_safe_float(d.get("balance")),
        }

    @staticmethod
    def _parse_bill_info(body: dict[str, Any]) -> list[dict[str, Any]]:
        if not body or body.get("code") != 0:
            return []
        data = body.get("data") or []
        history = []
        for item in data:
            month_str = str(item.get("billMonth", ""))
            if len(month_str) == 6:
                month_str = f"{month_str[:4]}-{month_str[4:]}"
            history.append({
                "billMonth": month_str,
                "totFee": parse_safe_float(item.get("totFee")),
                "usage": parse_safe_float(item.get("tc")),
                "ispaid": str(item.get("ispaid")) == "1",
                "payDate": item.get("payDate", ""),
            })
        history.sort(key=lambda x: x["billMonth"])
        return history

    @staticmethod
    def _should_relogin(msg: str) -> bool:
        s = str(msg).lower()
        return any(k in s for k in (
            "401", "403", "token", "登录", "鉴权", "失效",
            "未授权", "unauthorized", "session", "过期", "重新登录",
        ))

    def _cached_result(
        self,
        *,
        state: str,
        msg: str,
        errors: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        now = _now()
        if self._last_result:
            base = dict(self._last_result)
            base.update({
                "state": state,
                "msg": msg,
                "lastAttemptTime": now,
                "errors": errors or {},
            })
            return base
        return {
            "state": state,
            "msg": msg,
            "updateTime": now,
            "lastAttemptTime": now,
            "billHistory": self._last_history,
            "errors": errors or {},
        }

    async def async_query_bill(self) -> dict[str, Any]:
        # 离开已知维护窗口后，重置探测解除标记，为下一个维护窗口做准备
        if not in_maintenance_window():
            self._maintenance_cleared = False

        # 已知维护窗口（23:30-08:00）：未通过探测解除前直接返回缓存
        if in_maintenance_window() and not self._maintenance_cleared:
            return self._cached_result(
                state="maintenance",
                msg="已知维护时间（23:30-08:00），暂停查询，保留上次数据",
            )

        await self._ensure_visitor()

        if not self._token:
            if not self._auto_login:
                return self._cached_result(
                    state="no_token",
                    msg="未找到 Token，且自动登录未开启，保留上次数据",
                )
            ok, msg = await self.async_login()
            if not ok:
                return self._cached_result(
                    state="login_failed",
                    msg=msg,
                )

        errors: dict[str, str] = {}

        # 1. 先调 getPersonalCenterInfo
        usage: dict[str, Any] = {}
        try:
            raw = await self._api_personal_center()
            parsed = self._parse_personal_center(raw)
            if parsed.get("ok"):
                usage = parsed
            elif self._auto_login and self._should_relogin(parsed.get("msg", "")):
                _LOGGER.info("getPersonalCenterInfo 疑似登录失效，尝试重新登录...")
                ok, _ = await self.async_login()
                if ok:
                    raw = await self._api_personal_center()
                    parsed = self._parse_personal_center(raw)
                    if parsed.get("ok"):
                        usage = parsed
                    else:
                        errors["getPersonalCenterInfo"] = parsed.get("msg", "解析失败")
                else:
                    errors["getPersonalCenterInfo"] = "重新登录失败"
            else:
                errors["getPersonalCenterInfo"] = parsed.get("msg", "解析失败")
        except Exception as e:
            err_msg = f"{type(e).__name__}: {e}"
            _LOGGER.warning("getPersonalCenterInfo 异常：%s", err_msg)
            errors["getPersonalCenterInfo"] = err_msg
            if self._auto_login and self._should_relogin(err_msg):
                _LOGGER.info("getPersonalCenterInfo 异常疑似登录失效，尝试重新登录...")
                ok, _ = await self.async_login()
                if ok:
                    try:
                        raw = await self._api_personal_center()
                        parsed = self._parse_personal_center(raw)
                        if parsed.get("ok"):
                            usage = parsed
                            errors.pop("getPersonalCenterInfo", None)
                        else:
                            errors["getPersonalCenterInfo"] = parsed.get("msg", "解析失败")
                    except Exception as e2:
                        errors["getPersonalCenterInfo"] = f"{type(e2).__name__}: {e2}"

        # 2. 两次接口调用间隔 0.5s
        await asyncio.sleep(0.5)

        # 3. 再调 billInfo
        history: list[dict[str, Any]] = []
        try:
            raw2 = await self._api_bill_info()
            parsed2 = self._parse_bill_info(raw2)
            if parsed2:
                self._last_history = parsed2
                history = parsed2
                _LOGGER.info("成功获取历史账单，条数：%s", len(parsed2))
            else:
                _LOGGER.warning("billInfo 返回空列表，沿用上次历史账单")
                history = self._last_history
                errors["billInfo"] = "返回空列表"
        except Exception as e:
            _LOGGER.error("billInfo 接口异常：%s", e)
            history = self._last_history
            errors["billInfo"] = f"{type(e).__name__}: {e}"

        # 4. 核心数据为空：保留上次数据
        if not usage:
            self._maintenance_cleared = False
            return self._cached_result(
                state="maintenance",
                msg="网站维护或接口暂不可用，保留上次数据",
                errors=errors,
            )

        # 5. 欠费 = 未缴账单 totFee 之和
        arrears = sum(
            item.get("totFee", 0.0)
            for item in history
            if not item.get("ispaid", False)
        )

        now = _now()
        result: dict[str, Any] = {
            "state": "ok",
            "msg": usage.get("msg") or "",
            "arrears": round(arrears, 2),
            "balance": usage.get("balance_pc", 0.0),
            "left_con": usage.get("leftCon", 0.0),
            "usage_month": usage.get("usage_month", 0.0),
            "usage_total": usage.get("usage_total", 0.0),
            "last_reading": usage.get("last_reading", 0.0),
            "readDate": usage.get("readDate", ""),
            "updateTime": now,
            "lastAttemptTime": now,
            "billHistory": history,
            "errors": errors,
        }

        if errors and not result["msg"]:
            result["msg"] = "；".join(f"{k}: {v}" for k, v in errors.items())

        self._last_result = dict(result)
        await self.async_save_state()
        return result
