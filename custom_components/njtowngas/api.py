    async def async_save_state(self) -> None:
        if self._store is None:
            return
        data: dict[str, Any] = {
            "token": self._token,
            "visitor_id": self._visitor_id,
        }
        if self._last_result:
            data["last_result"] = self._last_result
        if self._last_history:
            data["last_history"] = self._last_history
        try:
            await self._store.async_save(data)
        except Exception as e:
            _LOGGER.warning("保存状态失败：%s", e)

    def restore_state(self, stored: dict[str, Any]) -> None:
        """从 Store 恢复 token / visitorId / 上次成功结果。"""
        if not self._token and stored.get("token"):
            self._token = stored["token"]
        if not self._visitor_id and stored.get("visitor_id"):
            self._visitor_id = stored["visitor_id"]
        if isinstance(stored.get("last_result"), dict) and stored["last_result"]:
            self._last_result = stored["last_result"]
        if isinstance(stored.get("last_history"), list) and stored["last_history"]:
            self._last_history = stored["last_history"]
