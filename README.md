# China Calendar（中国日历）

一个 Home Assistant 自定义集成。填入一个远程 ICS 日历地址（如中国节假日 + 调休），自动生成 **4 个实体**：2 个可分色的日历 + 1 个工作日判断实体 + 1 个日期类型显示实体。

## 功能

- **配置页面**：和 HA 自带的 Remote Calendar 一样，填 URL、名称、是否验证 SSL、可选用户名密码、更新间隔。
- **重新配置**：地址填错时可原地修改，自动清除旧数据并重新加载，实体 ID 不变。
- **2 个日历实体**（可分别设置颜色）：
  - `工作日` 日历：只包含“上班（补班）”事件 —— 原本是周末但因调休要上班的日子。
  - `节假日` 日历：包含所有放假事件（元旦、春节、清明……）。
- **1 个自动化条件实体**（binary_sensor）：`on` = 工作日，`off` = 休息日。
- **1 个界面显示实体**（sensor）：状态为 `工作日` / `节假日` / `调休工作日` / `周末`，适合 Markdown 卡片展示。

## 判断逻辑

判断实体**直接解析 ICS 事件数据**，不依赖日历实体的 `message` 属性，更可靠：

| 条件 | 结果 |
|---|---|
| 当天事件标题含“上班” | 调休工作日（on） |
| 当天有其他事件（假期/节） | 节假日（off） |
| 当天无事件，且周一~周五 | 工作日（on） |
| 当天无事件，且周六/周日 | 周末（off） |

补班事件优先判断，确保“假期最后一天同时是补班日”被正确算作工作日。

## 数据来源

配置时需要提供一个 **`.ics` 格式的日历订阅地址**，内容应包含法定节假日与调休上班日（例如社区维护的中国节假日日历）。本集成只要求事件标题能区分“上班（补班）”与“假期”，具体来源由你自行选择。

如果你的 HA 访问该地址时证书校验失败，在配置页面**关闭“验证 SSL 证书”**即可。

## 安装

### HACS（推荐）

1. HACS → 集成 → 右上角菜单 → 自定义存储库
2. 类别选「集成」，填入本仓库地址
3. 搜索「China Calendar」并安装
4. 重启 HA → 设置 → 设备与服务 → 添加集成 → 搜索「China Calendar」

### 手动

1. 把 `custom_components/china_calendar` 整个文件夹复制到 HA 配置目录的 `custom_components/` 下
2. 重启 HA
3. 设置 → 设备与服务 → 添加集成 → 搜索「China Calendar」

## 配置

添加集成时填写：

- **日历网址**：ICS 地址（必填）
- **名称**：实体名称前缀（默认“中国日历”）
- **验证 SSL 证书**：默认开启；HA 证书链有问题时关闭
- **用户名 / 密码**：需要认证的日历才填
- **更新间隔（小时）**：默认 24

同一个 ICS 地址只能配置一次（以 URL 作为唯一 ID）。需要多个日历源可分别添加不同 URL。

### 填错了地址？重新设置（无需删除集成）

如果订阅地址填错（例如填成了二十四节气、日历一直空白），不用删除集成再重新添加：

1. 设置 → 设备与服务 → **China Calendar** → 点击对应条目
2. 右上角三个点（或“配置”按钮）→ **重新配置 / Reconfigure**
3. 改成正确的 `.ics` 地址，其他参数按需调整，提交

保存后集成会**自动清除旧数据、重新拉取并重新加载**，实体 ID 完全不变 —— 仪表盘卡片和自动化无需任何修改。表单会预填当前的值，方便只改其中一个字段。

> 注：HA 菜单里显示为“重新配置”，这是 HA 对 reconfigure 流程的标准叫法。

## 更新机制

| 实体 | 更新时机 |
|---|---|
| 2 个日历实体 | 每次查询读取最新解析数据；数据每 24 小时（可配置）拉取一次 |
| binary_sensor / sensor | 数据刷新时 + 每天 00:00:01（跨天）+ HA 启动时 |

拉取失败时保留上一次成功的数据，不会清空日历或让判断实体变为未知。

> 说明：判断实体在每天零点后一秒重算，是因为它判断的是“今天”。普通 trigger-based 模板实体在跨天时不会自动更新，本集成用 `async_track_time_change` + `EVENT_HOMEASSISTANT_STARTED` 主动驱动，避免状态停留在昨天或显示 unknown。

## 生成的实体

以名称“中国日历”为例（实体 ID 以实际生成为准）：

| 实体 | 用途 |
|---|---|
| `calendar.china_calendar_*_workday` | 工作日（补班）日历，UI 中设颜色 |
| `calendar.china_calendar_*_holiday` | 节假日日历，UI 中设颜色 |
| `binary_sensor.*_is_workday` | 自动化条件：on=工作日 |
| `sensor.*_day_type` | 日期类型文本，Markdown 卡片用 |

## Markdown 卡片示例

```yaml
type: markdown
content: |
  今天是 **{{ states('sensor.xxx_day_type') }}**
  {% if is_state('binary_sensor.xxx_is_workday', 'on') %}
  工作日，记得上班。
  {% else %}
  休息日，好好放松。
  {% endif %}
```

把 `xxx` 替换成你的实际实体 ID。

## 自动化示例（仅工作日执行）

```yaml
alias: 工作日早上提醒
triggers:
  - trigger: time
    at: "08:00:00"
conditions:
  - condition: state
    entity_id: binary_sensor.xxx_is_workday
    state: "on"
actions:
  - action: notify.persistent_notification
    data:
      message: "今天工作日"
```

## 许可

MIT
