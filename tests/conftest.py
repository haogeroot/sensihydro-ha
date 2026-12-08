"""Shared fixtures for Sensi Hydro tests."""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from custom_components.sensihydro.const import CONF_MOBILE_PHONE, DOMAIN

pytest_plugins = "pytest_homeassistant_custom_component"

PHONE = "13800138000"
PASSWORD = "Pass1234abcd"

DEVICE = {
    "id": 101,
    "serialno": "DTU000000001",
    "name": "我家热泵",
    "status": 1,
    "mode": "2",
    "deviceMode": "0",
    "deviceType": "Sensi Hydro 8kW",
}

UNIT1 = {
    "id": 201,
    "name": "客厅",
    "status": "1",
    "mode": "2",
    "actualTemperature": "24.5",
    "targetTemperature": "26.0",
    "windSpeed": 3,
    "windModel": "0",
    "sleep": "0",
    "sequence": 7,
    "sort": 1,
    "connectFlg": 0,
    "alternatingFlag": 0,
}

UNIT2 = {
    "id": 202,
    "name": "主卧",
    "status": "0",
    "mode": "0",
    "actualTemperature": "27.0",
    "targetTemperature": "24.0",
    "windSpeed": 5,
    "windModel": "1",
    "sleep": "0",
    "sequence": 3,
    "sort": 2,
    "connectFlg": 1,
    "alternatingFlag": 1,
    "alternatingMaxGear": 0,
    "minGear": 1,
}

PARAMS = {
    "paramDeviceDtoList": [
        {
            "name": "主机1",
            "deviceParamValueList": [
                {"code": "T_WATER", "name": "出水温度", "value": "35.5℃", "style": "#9ac766", "label": 0},
                {"code": "FREQ", "name": "压缩机频率", "value": "60Hz", "label": 0},
                {"code": "ERR", "name": "故障码", "value": "E03", "label": 1},
            ],
        }
    ],
    "paramUnitDtoList": [
        {
            "name": "客厅",
            "unitParamValueList": [
                {"code": "COIL", "name": "盘管温度", "value": "28℃", "label": 0}
            ],
        }
    ],
}


@pytest.fixture
def mock_api():
    """Patch every network method of the API client class."""
    with (
        patch(
            "custom_components.sensihydro.api.SensiHydroApiClient.async_login",
            new=AsyncMock(return_value={"userId": "1", "userName": "测试", "roleId": "0"}),
        ) as login,
        patch(
            "custom_components.sensihydro.api.SensiHydroApiClient.async_get_devices",
            new=AsyncMock(return_value=[dict(DEVICE)]),
        ) as devices,
        patch(
            "custom_components.sensihydro.api.SensiHydroApiClient.async_get_units",
            new=AsyncMock(return_value=[dict(UNIT1), dict(UNIT2)]),
        ) as units,
        patch(
            "custom_components.sensihydro.api.SensiHydroApiClient.async_get_device_params",
            new=AsyncMock(return_value=PARAMS),
        ) as params,
        patch(
            "custom_components.sensihydro.api.SensiHydroApiClient.async_update_unit",
            new=AsyncMock(return_value=None),
        ) as update_unit,
        patch(
            "custom_components.sensihydro.api.SensiHydroApiClient.async_device_toggle",
            new=AsyncMock(return_value=None),
        ) as toggle,
        patch(
            "custom_components.sensihydro.api.SensiHydroApiClient.async_device_update_mode",
            new=AsyncMock(return_value=None),
        ) as update_mode,
    ):
        yield {
            "login": login,
            "devices": devices,
            "units": units,
            "params": params,
            "update_unit": update_unit,
            "toggle": toggle,
            "update_mode": update_mode,
        }


@pytest.fixture
def mock_config_entry():
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    return MockConfigEntry(
        domain=DOMAIN,
        data={CONF_MOBILE_PHONE: PHONE, "password": PASSWORD},
        unique_id=PHONE,
        version=1,
        title=f"心海悦 {PHONE}",
    )


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Allow loading custom_components in all tests."""
    yield


@pytest.fixture(scope="session", autouse=True)
def _prewarm_pycares_shutdown_thread():
    """Start pycares' daemon thread before per-test thread snapshots.

    The HA client session uses aiodns/pycares; its shutdown-manager thread
    is a third-party artifact, not a leak from this integration.
    """
    try:
        import pycares

        pycares._shutdown_manager.start()
    except Exception:  # noqa: BLE001
        pass
    yield
