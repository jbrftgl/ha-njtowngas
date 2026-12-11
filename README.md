# 南京港华燃气 Home Assistant 集成

通过 Home Assistant UI 配置的南京港华燃气账单集成，自动登录（OCR 验证码）、定时拉取欠费、余额、用气量等数据并以传感器实体暴露。

## 特性

- UI 配置流程，无需编辑 YAML
- 自动登录（依赖外部 OCR 服务识别验证码，OCR参考了https://github.com/crossgg/docker-images/tree/master/ddddocr-docker）
- Token / visitorId 本地持久化（HA `.storage`）
- 23:00–01:00 维护窗口自动跳过查询
- 12 个传感器实体，含金额、用量、日期等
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
| sensor.nanjing_towngas_state | – | 查询状态（ok / maintenance / login_failed / error） |
| sensor.nanjing_towngas_arrears | CNY | 欠费金额 |
| sensor.nanjing_towngas_balance | CNY | 账户余额 |
| sensor.nanjing_towngas_prepay_amt | CNY | 预存金额 |
| sensor.nanjing_towngas_total_rcvbl_amt | CNY | 应缴总额 |
| sensor.nanjing_towngas_total_penalty | CNY | 违约金 |
| sensor.nanjing_towngas_latest_ym | – | 最新账期 |
| sensor.nanjing_towngas_usage_month | m³ | 本次用量 |
| sensor.nanjing_towngas_usage_total | m³ | 累计用气量（可用作能源面板 gas） |
| sensor.nanjing_towngas_last_reading | m³ | 上次抄表读数 |
| sensor.nanjing_towngas_read_date | – | 抄表日期 |
| sensor.nanjing_towngas_update_time | – | 更新时间 |

## 截图
<img width="1912" height="922" alt="image" src="https://github.com/user-attachments/assets/811b63f4-9c7c-4b43-bf24-f4e159e60f13" />

## OCR 服务

集成依赖外部 OCR 服务识别登录验证码。请求格式：

```http
POST http://<host>:7777/classification
Content-Type: application/json

{"image": "<base64-encoded-jpeg>"}


