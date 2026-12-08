# Emerson Sensi Hydro — 艾默生(心海悦)Home Assistant 集成

适用于 **艾默生 / 谷轮(Copeland)心海悦 Sensi Hydro 空气源热泵系统**(空调风盘 + 地暖 + 热水两联供/三联供)的
Home Assistant 自定义集成。协议逆向自官方安卓 App `com.emerson.sensihydro.insinkerator` v3.1.4
(详见 [ANALYSIS.md](ANALYSIS.md))。

> ⚠️ 云端集成:设备通过 DTU 模块连接 `sensihydro.copeland.cn`,官方 App 未提供局域网本地接口,
> 本集成同样走云端轮询(默认 30 秒,可在集成选项中调整 10–600 秒)。需要互联网连接。

## 功能

- **每个室内机(温控区)一个 climate 实体**
  - HVAC 模式:关 / 制冷(冷风)/ 制热(热风)/ 除湿 / 送风
  - 预设:`floor_heat` = 地暖,`heat_floor` = 热+暖(热风+地暖),`none` = 普通热风
  - 目标温度 5–32℃(0.5℃ 步进,云端为步进协议,大跨度调温会自动连续步进)
  - 风扇模式:`auto` + 数字档位(直流 1–10 档;交流 3/5 档),另有风速档位滑条 number 实体
- **室内机睡眠开关**(开机且非送风时可用)
- **主机开关**:节能 / 静音 / 强热(强热仅制热时可用)
- **一键关机按钮**(关闭整套系统,与 App 一致;云端不支持一键开机)
- **传感器**:当前温度、系统模式(制冷/制热/送风/除湿)、运行模式组合、
  运行参数(水温、频率等,诊断类,可关闭)、在线/电源/故障告警二元传感器
- 登录失效自动提示重新认证(Reauth),token 滑动续期自动处理
- 中文 / 英文界面翻译

## 安装

### 方式一:手动复制

把 `custom_components/sensihydro` 整个目录复制到 HA 配置目录:

```text
/config/custom_components/sensihydro/
```

重启 Home Assistant。

### 方式二:HACS 自定义仓库

1. HACS → 右上角 ⋮ → 自定义仓库(Custom repositories)
2. 填入仓库地址 `https://github.com/haogeroot/sensihydro-ha`,类别选 **Integration**
3. 下载 "Emerson Sensi Hydro (艾默生心海悦)" 后重启

> 要求 Home Assistant **2024.12** 或更新版本。
> 已兼容 HA **2026.12** 的新设备注册 API(`via_device_id`)与 climate 原生温度 API(`native_*`),
> 在 2026.12.0 生产环境实测通过、无弃用警告;旧版本自动回退到传统 API。

## 配置

1. 设置 → 设备与服务 → 添加集成 → 搜索 **Sensi Hydro** 或 **心海悦**
2. 输入 **Sensi 海悦 App 的手机号和密码**(设备必须已在 App 中绑定)
3. 完成后自动生成设备与实体:
   - 每台外机一个设备(名称 = App 中的设备名)
   - 每个室内机一个子设备(通过 via_device 挂在外机下)

选项(集成页 → 配置):
- **轮询间隔**:默认 30 秒
- **运行参数传感器**:默认开启;关闭后不再请求 `customservice/selectConfigById`,可减少云端请求

## 自动化示例

```yaml
# 客厅夜间地暖 26℃
action:
  - action: climate.set_preset_mode
    target: {entity_id: climate.ke_ting}
    data: {preset_mode: floor_heat}
  - action: climate.set_temperature
    target: {entity_id: climate.ke_ting}
    data: {temperature: 26}
```

```yaml
# 离家一键关机
action:
  - action: button.press
    target: {entity_id: button.xxx_yi_jian_guan_ji}
```

## 已知限制

- **纯云端**:断网不可用;控制延迟取决于云端与 DTU 链路。
- **温度步进**:云端只接受 ±0.5℃ 步进命令,设定远目标温度时会连续发送多条命令(与 App 行为一致)。
- **模式冲突**:整套系统同一时间只能制冷或制热,服务器会拒绝冲突切换(报错 0019/0020),集成会原样提示。
- **一键开机**:App 与云端均不支持,只能通过各室内机开机。
- 定时任务(unitSchedule)、峰谷电费(electric/list)暂未接入,可在后续版本扩展。
- 账号密码以明文保存在 HA 配置条目中(与所有 HA 集成一致);登录走 HTTPS。

## 免责声明

本项目为个人互操作目的对官方 App 的兼容性实现,与艾默生/谷轮无关联。
使用自有账号控制自有设备;请勿用于未授权访问。接口可能随官方升级变化。

## 开发与测试

集成已通过 38 项自动化测试(Home Assistant 2025.1.4 + pytest-homeassistant-custom-component),
并在 Home Assistant 2026.12.0 真实环境验证(设备/实体注册、配置流程、云端数据轮询),
覆盖:配置/重认证/选项流程、climate 全模式与温度步进协议、睡眠/节能/静音/强热开关、
一键关机、风速档位、传感器与故障告警、token 失效(998)自动重登录。

```bash
python3.12 -m venv .venv && . .venv/bin/activate
pip install "homeassistant==2025.1.4" "pytest-homeassistant-custom-component==0.13.205"
pytest tests -q
```
