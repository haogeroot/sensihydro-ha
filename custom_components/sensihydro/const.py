"""Constants for the Emerson Sensi Hydro (艾默生心海悦) integration."""
from __future__ import annotations

from typing import Final

from homeassistant.const import Platform

DOMAIN: Final = "sensihydro"
MANUFACTURER: Final = "Emerson / Copeland (谷轮环境科技)"

# 云端 API(摘自官方 App com.emerson.sensihydro.insinkerator 3.1.4)
API_BASE_URL: Final = "https://sensihydro.copeland.cn/api/v2/"
TOKEN_HEADER: Final = "x-access-token"

CONF_MOBILE_PHONE: Final = "mobile_phone"
CONF_SCAN_INTERVAL: Final = "scan_interval"
CONF_ENABLE_PARAMS: Final = "enable_params"

DEFAULT_SCAN_INTERVAL: Final = 30
DEFAULT_ENABLE_PARAMS: Final = True

PLATFORMS: Final = [
    Platform.CLIMATE,
    Platform.SWITCH,
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.NUMBER,
    Platform.BUTTON,
]

# ---- 室内机(unit)模式码 ----
UNIT_MODE_COOL: Final = "0"        # 冷风
UNIT_MODE_FAN: Final = "1"         # 送风
UNIT_MODE_HEAT: Final = "2"        # 热风
UNIT_MODE_FLOOR: Final = "3"       # 地暖
UNIT_MODE_HEAT_FLOOR: Final = "4"  # 热+暖(热风+地暖)
UNIT_MODE_DRY: Final = "5"         # 除湿

# ---- unit/update 的 modifyVal 判别值 ----
MODIFY_NAME: Final = 0
MODIFY_STATUS: Final = 1
MODIFY_MODE: Final = 2
MODIFY_SLEEP: Final = 3
MODIFY_TEMPERATURE: Final = 4
MODIFY_WIND: Final = 5

TEMP_MIN: Final = 5.0
TEMP_MAX: Final = 32.0
TEMP_STEP: Final = 0.5

# 自定义预设:地暖 / 热风+地暖(睡眠用独立 switch 表达)
PRESET_FLOOR_HEAT: Final = "floor_heat"
PRESET_HEAT_FLOOR: Final = "heat_floor"

# ---- 主机 deviceMode 位组合: (节能, 静音, 强热) ----
DEVICE_MODE_TO_FLAGS: Final = {
    "0": (False, False, False),
    "1": (True, False, False),
    "2": (True, True, False),
    "3": (False, True, False),
    "5": (False, False, True),
    "6": (True, False, True),
    "7": (False, True, True),
    "8": (True, True, True),
}
FLAGS_TO_DEVICE_MODE: Final = {v: k for k, v in DEVICE_MODE_TO_FLAGS.items()}

DEVICE_MODE_OPTION: Final = {
    "0": "normal",
    "1": "eco",
    "2": "eco_silent",
    "3": "silent",
    "5": "boost",
    "6": "eco_boost",
    "7": "silent_boost",
    "8": "eco_silent_boost",
}
DEVICE_MODE_OPTIONS: Final = list(DEVICE_MODE_OPTION.values())

SYSTEM_MODE_OPTION: Final = {
    "0": "cooling",
    "1": "fan",
    "2": "heating",
    "3": "drying",
}
SYSTEM_MODE_OPTIONS: Final = ["off", "cooling", "fan", "heating", "drying", "offline", "unknown"]

# 服务器消息码 → 可读文本(用于报错提示)
SERVER_MESSAGES: Final = {
    "message.info.1004": "用户名或密码错误",
    "message.info.1006": "用户不存在",
    "message.info.1007": "用户密码错误",
    "message.error.0006": "未查询到设备信息",
    "message.error.0008": "设备密码不正确",
    "message.error.0013": "数据有误,请稍后重试",
    "message.error.0018": "温度范围为5℃至32℃",
    "message.error.0019": "无法切换为制冷模式(系统模式冲突)",
    "message.error.0020": "无法切换为制热模式(系统模式冲突)",
    "message.error.0021": "开机并且非送风情况下才能进入睡眠模式",
    "message.error.0022": "开机并且非送风情况下才能设定温度",
    "message.error.0023": "开机才能设定风速",
    "message.error.0024": "您不是该设备绑定的第一用户,无法修改",
}

# 登录失败相关的消息码
AUTH_ERROR_CODES: Final = {"message.info.1004", "message.info.1006", "message.info.1007"}
