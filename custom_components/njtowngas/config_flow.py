# -*- coding: utf-8 -*-
"""配置流程"""
from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
import homeassistant.helpers.config_validation as cv

from .api import NJTownGasAPI, NJTownGasAuthError
from .const import (
    DOMAIN,
    STORAGE_VERSION,
    DEFAULT_FAMILY_SIZE,
    DEFAULT_OCR_API,
    DEFAULT_SCAN_INTERVAL,
)

_LOGGER = logging.getLogger(__name__)


def _user_schema(defaults: dict[str, Any] | None = None) -> vol.Schema:
    d = defaults or {}
    return vol.Schema(
        {
            vol.Required("account", default=d.get("account", "")): cv.string,
            vol.Required("password", default=d.get("password", "")): cv.string,
            vol.Required("cust_id", default=d.get("cust_id", "")): cv.string,
            vol.Optional("visitor_id", default=d.get("visitor_id", "")): cv.string,
            vol.Optional("ocr_api", default=d.get("ocr_api", DEFAULT_OCR_API)): cv.string,
            vol.Optional("auto_login", default=d.get("auto_login", True)): cv.boolean,
            vol.Optional(
                "family_size", default=d.get("family_size", DEFAULT_FAMILY_SIZE)
            ): vol.All(vol.Coerce(int), vol.Range(min=1, max=10)),
            vol.Optional(
                "scan_interval", default=d.get("scan_interval", DEFAULT_SCAN_INTERVAL)
            ): vol.All(vol.Coerce(int), vol.Range(min=1, max=24)),
        }
    )


class NJTownGasConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """UI 配置入口"""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None):
        errors: dict[str, str] = {}

        if user_input is not None:
            await self.async_set_unique_id(user_input["account"])
            self._abort_if_unique_id_configured()

            try:
                token = await self._async_validate(user_input)
            except NJTownGasAuthError:
                errors["base"] = "invalid_auth"
            except Exception as e:  # noqa: BLE001
                _LOGGER.exception("配置验证失败：%s", e)
                errors["base"] = "cannot_connect"
            else:
                data = dict(user_input)
                data["token"] = token
                return self.async_create_entry(
                    title=f"南京港华燃气（{user_input['account']}）",
                    data=data,
                )

        return self.async_show_form(
            step_id="user",
            data_schema=_user_schema(user_input),
            errors=errors,
        )

    async def _async_validate(self, user_input: dict[str, Any]) -> str | None:
        session = async_get_clientsession(self.hass)
        api = NJTownGasAPI(
            session,
            store=None,
            account=user_input["account"],
            password=user_input["password"],
            cust_id=user_input["cust_id"],
            visitor_id=user_input.get("visitor_id", ""),
            auto_login=user_input.get("auto_login", True),
            ocr_api=user_input.get("ocr_api", DEFAULT_OCR_API),
            family_size=int(user_input.get("family_size", DEFAULT_FAMILY_SIZE)),
        )
        result = await api.async_query_bill()
        state = result.get("state")
        if state == "login_failed":
            raise NJTownGasAuthError(result.get("msg", ""))
        if state in ("ok", "maintenance", "no_token"):
            return api.token
        raise RuntimeError(result.get("msg", "未知错误"))

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: config_entries.ConfigEntry):
        return NJTownGasOptionsFlow()


class NJTownGasOptionsFlow(config_entries.OptionsFlow):
    """选项修改"""

    async def async_step_init(self, user_input: dict[str, Any] | None = None):
        conf = dict(self.config_entry.data)
        conf.update(self.config_entry.options)

        if user_input is not None:
            data = dict(user_input)

            if not str(data.get("visitor_id") or "").strip():
                old_vid = (
                    self.config_entry.options.get("visitor_id")
                    or self.config_entry.data.get("visitor_id")
                    or ""
                )
                data["visitor_id"] = old_vid

            old_account = conf.get("account", "")
            old_password = conf.get("password", "")
            old_cust_id = conf.get("cust_id", "")

            account_changed = data.get("account") != old_account
            password_changed = data.get("password") != old_password
            cust_changed = data.get("cust_id") != old_cust_id

            if account_changed or password_changed or cust_changed:
                if account_changed or password_changed:
                    data["token"] = None
                    data["visitor_id"] = ""

                store = Store(
                    self.hass,
                    STORAGE_VERSION,
                    f"{DOMAIN}.{self.config_entry.entry_id}",
                )
                try:
                    await store.async_remove()
                except Exception as e:
                    _LOGGER.warning("清理旧缓存失败：%s", e)

                if account_changed and data.get("account"):
                    self.hass.config_entries.async_update_entry(
                        self.config_entry,
                        unique_id=data["account"],
                    )

            return self.async_create_entry(title="", data=data)

        schema = vol.Schema(
            {
                vol.Required(
                    "account", default=conf.get("account", "")
                ): cv.string,
                vol.Required(
                    "cust_id", default=conf.get("cust_id", "")
                ): cv.string,
                vol.Optional(
                    "password", default=conf.get("password", "")
                ): cv.string,
                vol.Optional(
                    "visitor_id", default=conf.get("visitor_id", "")
                ): cv.string,
                vol.Optional(
                    "ocr_api", default=conf.get("ocr_api", DEFAULT_OCR_API)
                ): cv.string,
                vol.Optional(
                    "auto_login", default=conf.get("auto_login", True)
                ): cv.boolean,
                vol.Optional(
                    "family_size",
                    default=conf.get("family_size", DEFAULT_FAMILY_SIZE),
                ): vol.All(vol.Coerce(int), vol.Range(min=1, max=10)),
                vol.Optional(
                    "scan_interval",
                    default=conf.get("scan_interval", DEFAULT_SCAN_INTERVAL),
                ): vol.All(vol.Coerce(int), vol.Range(min=1, max=24)),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
