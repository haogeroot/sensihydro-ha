"""Async client for the Emerson Sensi Hydro cloud API.

Protocol reverse-engineered from the official Android app
(com.emerson.sensihydro.insinkerator 3.1.4, Ionic/Cordova hybrid app).

Envelope: {"status": 0, "message": ..., "data": ..., "token": ...}
- status == 0  -> success; a fresh token may be attached to any response
- status == 998 -> missing/expired token (re-login required)
- other        -> business error, `message` is a message code
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any

import aiohttp

from .const import API_BASE_URL, SERVER_MESSAGES, TOKEN_HEADER

_LOGGER = logging.getLogger(__name__)

REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=25)


class SensiHydroApiError(Exception):
    """General API error."""

    def __init__(self, message: str, code: str | None = None) -> None:
        super().__init__(message)
        self.code = code


class SensiHydroAuthError(SensiHydroApiError):
    """Authentication failed / token expired."""


class SensiHydroApiClient:
    """Thin wrapper around the Sensi Hydro REST API."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        mobile_phone: str,
        password: str,
        base_url: str = API_BASE_URL,
    ) -> None:
        self._session = session
        self._mobile_phone = mobile_phone
        self._password = password
        self._base_url = base_url.rstrip("/") + "/"
        self._token: str | None = None
        self._login_lock = asyncio.Lock()

    @property
    def token(self) -> str | None:
        """Return the current access token."""
        return self._token

    async def async_login(self) -> dict[str, Any]:
        """Log in with mobile phone + password and store the token."""
        resp = await self._request(
            "POST",
            "login",
            json={"mobilePhone": self._mobile_phone, "password": self._password},
            use_token=False,
            auth_retry=False,
        )
        return resp.get("data") or {}

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json: dict[str, Any] | None = None,
        use_token: bool = True,
        auth_retry: bool = True,
    ) -> dict[str, Any]:
        headers = {"Content-Type": "application/json"}
        token_used = self._token if use_token else None
        if token_used:
            headers[TOKEN_HEADER] = token_used
        url = self._base_url + path.lstrip("/")
        try:
            async with self._session.request(
                method,
                url,
                params=params,
                json=json,
                headers=headers,
                timeout=REQUEST_TIMEOUT,
            ) as resp:
                if resp.status in (401, 403):
                    raise SensiHydroAuthError(f"HTTP {resp.status}")
                resp.raise_for_status()
                data = await resp.json(content_type=None)
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise SensiHydroApiError(f"与服务器通信失败: {err}") from err
        except ValueError as err:
            raise SensiHydroApiError("服务器响应不是有效的 JSON") from err

        if not isinstance(data, dict):
            raise SensiHydroApiError("服务器响应格式异常")

        # Any response may carry a refreshed token (sliding expiration).
        if data.get("token"):
            self._token = data["token"]

        status = str(data.get("status"))
        if status == "0":
            return data

        if status == "998":
            if auth_retry:
                async with self._login_lock:
                    # Another concurrent request may already have re-logged in.
                    if self._token == token_used:
                        await self.async_login()
                return await self._request(
                    method,
                    path,
                    params=params,
                    json=json,
                    use_token=use_token,
                    auth_retry=False,
                )
            raise SensiHydroAuthError("登录状态已失效,请重新认证")

        code = data.get("message") or None
        message = SERVER_MESSAGES.get(code, code or f"服务器错误(status={status})")
        raise SensiHydroApiError(message, code=code)

    # ---- read endpoints -------------------------------------------------

    async def async_get_devices(self) -> list[dict[str, Any]]:
        """GET device/list -> list of outdoor units (hosts)."""
        resp = await self._request("GET", "device/list")
        return resp.get("data") or []

    async def async_get_units(self, device_id: str) -> list[dict[str, Any]]:
        """GET unit/list/{deviceId} -> indoor units of a host."""
        resp = await self._request("GET", f"unit/list/{device_id}")
        return resp.get("data") or []

    async def async_get_unit_detail(self, unit_id: str) -> dict[str, Any]:
        """GET unit/selectById/{unitId}."""
        resp = await self._request("GET", f"unit/selectById/{unit_id}")
        return resp.get("data") or {}

    async def async_get_device_params(self, serialno: str) -> dict[str, Any]:
        """GET customservice/selectConfigById/{serialno} -> running parameters."""
        resp = await self._request("GET", f"customservice/selectConfigById/{serialno}")
        return resp.get("data") or {}

    async def async_check_online(self, serialno: str) -> bool:
        """GET device/checkOnline/{serialno} -> DTU online check."""
        resp = await self._request("GET", f"device/checkOnline/{serialno}")
        return resp.get("data") == "ok"

    # ---- write endpoints ------------------------------------------------

    async def async_update_unit(self, payload: dict[str, Any]) -> Any:
        """POST unit/update (modifyVal selects which field is changed)."""
        resp = await self._request("POST", "unit/update", json=payload)
        return resp.get("data")

    async def async_device_toggle(
        self, device_id: str, serialno: str, current_status: int
    ) -> Any:
        """POST device/deviceToggle.

        The app sends the *current* status and the server flips it
        (send 1 while running -> all-off; send 0 while off -> on).
        """
        resp = await self._request(
            "POST",
            "device/deviceToggle",
            json={"id": device_id, "serialno": serialno, "status": current_status},
        )
        return resp.get("data")

    async def async_device_update_mode(self, device_id: str, device_mode: str) -> Any:
        """POST device/updateMode (eco/silent/boost combination code 0..8)."""
        resp = await self._request(
            "POST", "device/updateMode", json={"id": device_id, "deviceMode": device_mode}
        )
        return resp.get("data")
