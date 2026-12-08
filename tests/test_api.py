"""API client envelope handling tests (no network)."""
import asyncio
from contextlib import asynccontextmanager

import pytest

from custom_components.sensihydro.api import (
    SensiHydroApiClient,
    SensiHydroApiError,
    SensiHydroAuthError,
)


class FakeResponse:
    def __init__(self, payload, status=200):
        self._payload = payload
        self.status = status

    def raise_for_status(self):
        pass

    async def json(self, content_type=None):
        return self._payload


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    @asynccontextmanager
    async def request(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        yield FakeResponse(self.responses.pop(0))


def make_client(session):
    return SensiHydroApiClient(session, "13800138000", "Pass1234")


async def test_login_stores_token():
    session = FakeSession([
        {"status": 0, "message": "message.info.1005",
         "data": {"userId": "1"}, "token": "tok1"},
    ])
    client = make_client(session)
    data = await client.async_login()
    assert data == {"userId": "1"}
    assert client.token == "tok1"
    method, url, kwargs = session.calls[0]
    assert method == "POST" and url.endswith("/api/v2/login")
    assert kwargs["json"] == {"mobilePhone": "13800138000", "password": "Pass1234"}


async def test_token_refresh_on_any_response():
    session = FakeSession([
        {"status": 0, "data": [], "token": "tok2"},
    ])
    client = make_client(session)
    client._token = "tok1"
    await client.async_get_devices()
    assert client.token == "tok2"
    assert session.calls[0][2]["headers"]["x-access-token"] == "tok1"


async def test_998_triggers_relogin_and_retry():
    session = FakeSession([
        {"status": 998, "data": None, "token": None},
        {"status": 0, "data": {"userId": "1"}, "token": "tokNew"},
        {"status": 0, "data": [{"id": 1}], "token": None},
    ])
    client = make_client(session)
    client._token = "tokOld"
    devices = await client.async_get_devices()
    assert devices == [{"id": 1}]
    assert client.token == "tokNew"
    assert len(session.calls) == 3
    assert session.calls[1][1].endswith("/login")
    assert session.calls[2][2]["headers"]["x-access-token"] == "tokNew"


async def test_998_after_relogin_raises_auth():
    session = FakeSession([
        {"status": 998},
        {"status": 0, "data": {}, "token": "tokNew"},
        {"status": 998},
    ])
    client = make_client(session)
    client._token = "tokOld"
    with pytest.raises(SensiHydroAuthError):
        await client.async_get_devices()


async def test_business_error_translated():
    session = FakeSession([
        {"status": 1, "message": "message.error.0019", "data": None, "token": None},
    ])
    client = make_client(session)
    client._token = "tok"
    with pytest.raises(SensiHydroApiError) as exc:
        await client.async_update_unit({"id": "1"})
    assert "制冷" in str(exc.value)
    assert exc.value.code == "message.error.0019"


async def test_login_bad_password():
    session = FakeSession([
        {"status": 1, "message": "message.info.1007", "data": None, "token": None},
    ])
    client = make_client(session)
    with pytest.raises(SensiHydroApiError) as exc:
        await client.async_login()
    assert exc.value.code == "message.info.1007"
