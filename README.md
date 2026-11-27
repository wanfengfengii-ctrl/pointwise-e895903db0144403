# 柳岸社区跑会计时与颁发服务

终点裁判收整批跑号和计时事件，按精确毫秒暂排，在同毫秒组中凭照片定序。颁发志愿者据正式结果逐名办理。交班人员核对欠单，齐备后按轮号封存并重读原成绩及原凭单。

## 运行

使用 Python 3.11 标准库。在项目根目录运行完整业务回归。

```sh
python3 -B check_project.py
```

错印换证的两种先后与失答续办由下面两条入口演示和核验，细节见 `REPLACEMENT.md`。

```sh
python3 -B verify_project.py
python3 -B replacement_demo.py
```

复演整日样例。演示启动两个真实环回 HTTP 服务并使用两份临时 SQLite 库。业务断言失败时返回非零。

```sh
python3 -B -m unittest -v tests.test_day.DayFlowTests.test_sample_day
```

独立运行时，分别在两个终端以不同数据库路径启动。

```sh
python3 -B -m heats.timing_http --db timing.sqlite3 --port 8151 --peer http://127.0.0.1:8152
python3 -B -m awards.awards_http --db awards.sqlite3 --port 8152 --peer http://127.0.0.1:8151
```

样例文件为 `samples/day.json`。用下列命令尝试登记样例轮次。重复登记已有轮时保留其实际名册、起跑、定稿、实发和交班内容。冲线、裁定、出单和封件按下列接口分别办理。

```sh
python3 -B sample_day.py --timing http://127.0.0.1:8151
```

## JSON HTTP 接口

所有业务路径接收 `POST` 和 `Content-Type: application/json`。字段名区分大小写。编号为非空字符串，毫秒值为整数，名次为正整数。成功返回 HTTP 200。请求格式错误为 400，目标不存在为 404，业务冲突或欠单为 409，远端暂不可核实为 503。错误响应有 `error` 字段，部分错误含具体字段或名次。

| 服务 | 路径 | 请求字段 | 成功响应 |
| --- | --- | --- | --- |
| 计时 | `/open` | `heat_id`, `runners`, `start_ms` | 原轮号、有序名册、起跑毫秒 |
| 计时 | `/punch` | `heat_id`, `runner`, `event_id`, `finish_ms` | 原冲线字段及 `elapsed_ms` |
| 计时 | `/provisional` | `heat_id`，可选布尔 `close` | `heat_id`, `closed`, `groups`。每组有 `place`, `elapsed_ms`, `events` |
| 计时 | `/publish` | `heat_id`，可选 `rulings` | `result_id`, `heat_id`, `rows` |
| 计时 | `/result` | `result_id` | 冻结整轮成绩 |
| 颁发 | `/issue` | `request_id`, `result_id`, `place`, `runner` | 实发原凭单 |
| 颁发 | `/receipt` | `request_id` | 本库实发原凭单 |
| 颁发 | `/actuals` | `result_id` | `result_id`, `receipts`，按名次升序 |
| 计时 | `/seal` | `heat_id`, `result_id` | `heat_id`, `result_id`, `result`, `receipts` |
| 计时 | `/report` | `heat_id` | 冻结交班件 |
| 颁发 | `/replace` | `request_id`, `original_request_id` | 实发换证单 |
| 颁发 | `/finalize` | `result_id`, `places` | `result_id`, `receipts`, `missing_places` |

`/open` 同参返回原记录，换序、换跑号或改起跑返回 `heat_conflict`。`/punch` 优先复领已入账事件，原号异参返回 `event_conflict`，同跑号新事件返回 `runner_already_finished`。首次冲线须属于本轮冻结名册，且不早于起跑。关闭采集后仍可复领，新增冲线返回 `capture_closed`。

净用时为冲线毫秒减起跑毫秒。以净用时升序分组，同组共享暂排名次，组内按名册顺序展示。未完赛跑号不进入暂排或正式成绩。`/publish` 要求采集已关闭且至少一名完赛者。`rulings` 默认为空列表，每个并列组必须有一条包含 `elapsed_ms`、`photo_id`、`order` 的判读，`order` 是该组全部跑号的唯一顺序。不同组的先后保持，无并列的正式行 `photo_id` 为 `null`。正式行含 `place`、`runner`、`event_id`、`finish_ms`、`elapsed_ms` 和 `photo_id`。同轮同一裁定重投保留原成绩号。

首次发凭单时，颁发台向计时台核对当次成绩及该名次跑号。凭单含正式行的所有字段，并带 `receipt_id`、`request_id`、`result_id` 和 `heat_id`。无法核对返回 `result_pending`，不产生凭单。已发请求按原号同参复领，同号异参返回 `request_conflict`。不同请求号争用一个成绩名次时，后到落账的一方收到 `place_already_issued`。

`/seal` 按逐名次身份和来源核对实发。欠单响应为 `missing_awards`，随附 `missing_places`。颁发台不可核实返回 `actuals_pending`。实发齐备后，交班件即是本轮结束记录。已封件复领和 `/report` 使用计时库里的冻结证据。

## 样例日

R 的名册为 A、B、C、D、E，起跑为 1000 毫秒。A、B 在 2400 冲线，C 在 2601，D 在 2999。E 未冲线。暂排为并列第一、第三、第四。在第一组采用照片 P01，正式顺序为 B、A、C、D。先办第一、第三，交班应报欠第二和第四。补齐后冻结，重开计时台并停颁发台，按 R 读回同一整轮成绩和四张原凭单。完整回归另检查精确组界、错组、丢成功回包、并发争用、断联续办和样例重装。
