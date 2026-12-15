# 南京港华燃气 Home Assistant 集成

通过 Home Assistant UI 配置的南京港华燃气账单集成，自动登录（OCR 验证码）、定时拉取余额、用气量、历史账单等数据并以传感器实体暴露。

## 特性

- UI 配置流程，无需编辑 YAML
- 自动登录（依赖外部 OCR 服务识别验证码，OCR需自行安装！！！ 参考了 https://github.com/crossgg/docker-images/tree/master/ddddocr-docker）
- Token / visitorId / 上次成功结果本地持久化（HA `.storage`）
- **重启保留数据**：HA 重启时即使正值维护时间，也会从 `.storage` 恢复上次成功数据，实体不会变 `unknown`
- 查询流程：先 `getPersonalCenterInfo` 取余额 / 用气量 / 余量 → 间隔 0.5s → 再 `billInfo` 取历史账单
- 已知维护窗口 23:30–08:00 暂停查询；**官网维护时间不确定，白天也可能临时维护/抽风**，任何接口失败或无数据时自动保留上次成功数据
- 11 个传感器实体，含金额、用量、日期、历史账单等
- 支持 HACS 安装

## 安装

### HACS（推荐）
1. HACS → 集成 → 右上角三个点 → 自定义存储库
2. 添加 `https://github.com/jbrftgl/ha-njtowngas`，类别选择"集成"
3. 搜索 "南京港华燃气" 安装并重启 HA

### 手动
把 `custom_components/njtowngas` 复制到 HA 的 `config/custom_components/` 下，重启。

## 配置

设置 → 设备与服务 → 添加集成 → 南京港华燃气，填写：

| 字段 | 说明 |
|------|------|
| 手机号 | 登录账号 |
| 密码 | 登录密码 |
| 燃气户号 | custId，如 `1234567890` |
| visitorId | 可选，不填自动生成 |
| OCR 接口 | 验证码识别服务，默认 `http://192.168.10.50:7777/classification` |
| 自动登录 | 需 OCR 服务可用 |
| 刷新间隔 | 1–24 小时，默认 6 |

## 传感器

| 实体 | 单位 | 说明 |
|------|------|------|
| sensor.nanjing_towngas_state | – | 查询状态（ok / maintenance / error / login_failed / no_token） |
| sensor.nanjing_towngas_arrears | CNY | 欠费金额（未缴账单 totFee 之和） |
| sensor.nanjing_towngas_balance | CNY | 账户余额 |
| sensor.nanjing_towngas_left_con | m³ | 剩余气量 |
| sensor.nanjing_towngas_usage_month | m³ | 本次用量 |
| sensor.nanjing_towngas_usage_total | m³ | 累计用气量（可用作能源面板 gas） |
| sensor.nanjing_towngas_last_reading | m³ | 上次抄表读数 |
| sensor.nanjing_towngas_read_date | – | 抄表日期 |
| sensor.nanjing_towngas_update_time | – | 数据更新时间（上次成功获取的时间） |
| sensor.nanjing_towngas_last_attempt_time | – | 上次尝试查询时间 |
| sensor.nanjing_towngas_bill_history | – | 最新账期（完整列表见属性 `history`） |
| sensor.nanjing_towngas_maintenance_probe | – | 官网维护探测状态（idle / waiting / probing / maintenance / available） |

### 传感器属性

所有传感器均带以下属性，便于排查：

| 属性 | 说明 |
|------|------|
| `msg` | 接口返回信息或失败原因摘要 |
| `update_time` | 上次成功获取数据的时间 |
| `last_attempt_time` | 最近一次尝试查询的时间 |
| `errors` | 各接口失败原因（`{接口名: 错误}`），无错误时不出现 |

`bill_history` 传感器额外带：

| 属性 | 说明 |
|------|------|
| `history` | 历史账单列表（按账期升序），每项含 `billMonth` / `totFee` / `usage` / `ispaid` / `payDate` |

## 数据行为说明

已知维护窗口为 23:30–08:00，但官网维护时间不确定，白天也可能临时维护或接口抽风。集成会将上次成功结果持久化到 `.storage`，并在失败时保留旧数据。

| 场景 | `state` | 数值传感器 | `update_time` |
|------|---------|-----------|---------------|
| 查询成功 | `ok` | 新数据并写入 `.storage` | 当前时间 |
| 已知维护窗口 23:30–08:00 | `maintenance` | 保留上次成功数据 | 上次成功时间（不变） |
| 白天临时维护 / 接口异常 / 返回空数据 | `maintenance` | 保留上次成功数据（来自内存或 `.storage`） | 上次成功时间（不变） |
| 登录失败 | `login_failed` | 保留上次成功数据 | 上次成功时间（不变） |
| HA 在维护窗口内重启 | `maintenance` | **从 `.storage` 恢复上次成功数据** | 上次成功时间（不变） |
| 首次安装即失败（无缓存） | `maintenance` / `error` / `login_failed` | unknown | 当前时间 |

维护/失败期间，所有数值传感器仍显示上次成功的数据；`state` 和 `last_attempt_time` 告诉你当前状态，`msg` / `errors` 给出原因。

## 官网维护探测

- 探测计划：每天 23:30:01 开始，之后每 30 分钟请求一次官网验证码接口（`/web/api/getCode`），至 08:00 前结束
- 探测方式：请求验证码接口，只要 HTTP 200 且返回有效图片（JPEG/PNG/GIF 或 `Content-Type: image`），即判定官网维护结束
- 探测成功：自动解除维护拦截并触发一次强制刷新，立即更新账单/余额/用量等实体数据
- 探测失败：保留上次成功数据，探测传感器状态显示 `maintenance`
- 探测传感器属性：
  - `last_probe_time`：上次探测时间
  - `next_probe_time`：下次探测时间
  - `last_probe_result`：探测结果说明
  - `probe_count`：累计探测次数
  - `in_maintenance_window`：当前是否处于已知维护窗口
  - `maintenance_cleared`：维护拦截是否已被探测解除
  - `probe_rule`：探测规则说明

## 已知说明

- 查询顺序：登录 → `getPersonalCenterInfo` → `sleep(0.5)` → `billInfo`
- `billInfo` 接口返回的 `ispaid` 为字符串 `"1"`（已缴）/ `"0"`（未缴），欠费金额由未缴账单 `totFee` 求和得到
- `leftCon` 字段按剩余气量处理（m³）
- 原 `queryTrans` 接口已不再调用（代码保留，可随时恢复）
- 仅对疑似 token/登录失效的错误尝试重新登录；官网维护、超时、502 等失败不会反复 OCR 重试
- 上次成功结果、token、visitorId 均持久化在 HA `.storage` 中，重载/重启后自动恢复

## 截图
<img width="1912" height="922" alt="image" src="https://github.com/user-attachments/assets/811b63f4-9c7c-4b43-bf24-f4e159e60f13" />

## OCR 服务

集成依赖外部 OCR 服务识别登录验证码。请求格式：

```http
POST http://<host>:7777/classification
Content-Type: application/json

{"image": "<base64-encoded-jpeg>"}
