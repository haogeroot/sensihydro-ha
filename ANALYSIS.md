# 艾默生心海悦 App 逆向分析报告

分析对象:`com.emerson.sensihydro.insinkerator_3.1.4.apk`(Sensi 海悦,v3.1.4,2025-10-22 构建)

## 1. 应用结构

- **混合应用**:Ionic 3 (Angular 5) + Cordova,业务逻辑全部在 `assets/www/build/main.js` 中。
- APK 使用 360 加固(`libjiagu.so`),但 **JS 层未加固**,且 `main.js.map` 携带完整 `sourcesContent`,
  可直接还原全部 74 个 TypeScript 源文件(服务、页面、常量),无需脱壳。
- 运营主体:谷轮环境科技(苏州)有限公司(Copeland,原艾默生环境优化技术)。
- 产品:空气源热泵两联供/三联供系统(空调风盘 + 地暖 + 生活热水),外机经 **DTU 模块**(12 位序列号)上云。

## 2. 云端 API

- 基地址:`https://sensihydro.copeland.cn/api/v2/`
- **未发现局域网本地控制接口**,App 全部走云端 HTTP 轮询(无 WebSocket/MQTT)。
- 认证:`POST login`,JSON `{"mobilePhone": "...", "password": "..."}`(密码明文,HTTPS 传输)。
  - 成功:`{"status":0,"message":"message.info.1005","data":{"userId","mobilePhone","userName","roleId"},"token":"..."}`
  - 后续请求携带请求头 `x-access-token: <token>`;**任意响应都可能附带新 token**(滑动续期)。
  - `status=998`:token 缺失/过期(实测验证)。
  - `status=1` + `message.info.1006/1007`:用户不存在/密码错误(实测验证)。
- 统一响应包:`{"status": 0, "message": <消息码>, "data": ..., "token": ...}`,`status==0` 为成功。

### 主要端点

| 端点 | 方法 | 说明 |
|---|---|---|
| `login` | POST | 手机号+密码登录 |
| `device/list` | GET | 设备(外机)列表:id、serialno(DTU)、name、status、mode、deviceMode |
| `device/deviceToggle` | POST | 一键开关:`{id, serialno, status}`;**传当前状态,服务器取反**(传 1 → 全关) |
| `device/updateMode` | POST | `{id, deviceMode}`:主机运行模式组合码(见下) |
| `device/checkOnline/{serialno}` | GET | DTU 在线检测,data=="ok" |
| `unit/list/{deviceId}` | GET | 室内机列表 |
| `unit/selectById/{unitId}` | GET | 室内机详情 |
| `unit/update` | POST | 室内机控制(modifyVal 判别,见下) |
| `customservice/selectConfigById/{serialno}` | GET | 运行参数(水温、频率等,含告警标记) |
| `unitSchedule/list` / `unitSchedule/save` | GET/POST | 定时任务 |
| `electric/list` | GET | 月度峰谷电费 |
| `notice/selectMessageNotice` | GET | 操作失败/故障通知(App 30s 轮询) |
| `device/bind` / `device/delete` / `device/resetPassword` | POST | 设备绑定(需设备密码)/解绑/重置设备密码 |

### 设备(外机)字段

- `status`:0 关机、1 开机、2 离线(DTU 断网)。
- `mode`:系统聚合模式 0 制冷 / 1 送风 / 2 制热 / 3 除湿(由室内机汇总,用于首页图标)。
- `deviceMode`:主机运行模式**组合码**,由 节能/静音/强热 三个开关组合:

  | 码 | 含义 | 码 | 含义 |
  |---|---|---|---|
  | 0 | 常规 | 5 | 强热 |
  | 1 | 节能 | 6 | 节能+强热 |
  | 2 | 节能+静音 | 7 | 静音+强热 |
  | 3 | 静音 | 8 | 节能+静音+强热 |

  (4 未使用;强热仅在制热时可用)

### 室内机(unit)字段

`id, name, status('0'关/'1'开/'2'一键关), mode, actualTemperature, targetTemperature,
windSpeed, windModel('0'手动/'1'自动), sleep('0'/'1'), sequence, sort, connectFlg,
alternatingFlag, alternatingMaxGear, minGear`

- `mode`:0 冷风 / 1 送风 / 2 热风 / 3 地暖 / 4 热+暖 / 5 除湿。
- `connectFlg == 1`:**故障告警**(App 在名称旁显示 alert 图标)。
- 风速:直流风机 1–10 档;交流风机(`alternatingFlag=1`)3 档或 5 档(`alternatingMaxGear`),
  最小档 0 或 1(`minGear`)。`windModel=1` 为自动风。送风模式下风速固定最大、不可调。
- 温度:5–32℃,**步进 0.5℃**。
- `sequence`:每次控制必须回传的命令序列号(防重放/并发)。

### unit/update 控制协议

`POST unit/update`,公共字段:`{id, deviceId, deviceSerialno, sequence, modifyVal}`

| modifyVal | 附加字段 | 功能 |
|---|---|---|
| 0 | `name` | 改名 |
| 1 | `status: "0"/"1"` | 开/关机(目标状态) |
| 2 | `mode: "0".."5"` | 模式 |
| 3 | `sleep: "0"/"1"` | 睡眠 |
| 4 | `flag: "0"升/"1"降`, `targetTemperature: <当前值>` | 温度 ±0.5℃ 步进 |
| 5 | `windSpeed: <档>, windModel: "0"/"1"` | 风速/自动风 |

服务器约束(消息码):0019/0020 制冷/制热模式冲突禁止切换;0021 睡眠需开机且非送风;
0022 设温需开机且非送风;0023 设风速需开机;0024 仅第一绑定用户可修改。

## 3. Home Assistant 集成映射

| App 概念 | HA 实体 |
|---|---|
| 室内机 | `climate`(off/cool/heat/dry/fan_only;地暖=heat+预设 `floor_heat`,热+暖=heat+预设 `heat_floor`) |
| 室内机睡眠 | `switch`(sleep) |
| 室内机风速 | climate 风扇模式 `auto`+档位,另加 `number` 档位滑条 |
| 室内机温度 | climate 当前/目标温度 + `sensor` |
| 室内机故障 | `binary_sensor`(problem,connectFlg) |
| 外机节能/静音/强热 | 3 个 `switch`(组合码换算) |
| 外机运行模式/系统模式 | 2 个枚举 `sensor` |
| 外机在线/电源 | 2 个 `binary_sensor` |
| 一键关机 | `button`(deviceToggle 传 1) |
| 运行参数(水温等) | 动态 `sensor`(诊断类,可在选项中关闭) |

温度设定:云端仅支持 ±0.5℃ 步进,集成按 App 相同方式循环步进逼近目标值。

## 4. 实测验证(2026-12-08)

```text
POST /api/v2/login {"mobilePhone":"13800000000","password":"***"}
→ {"status":1,"message":"message.info.1006","data":null,"token":null}   (用户不存在)

GET /api/v2/device/list (无 token / 无效 token)
→ {"status":998,"message":null,"data":null,"token":null}                (鉴权失效)
```
