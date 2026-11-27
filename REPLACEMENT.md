# 柳岸跑会错印换证

延用 README 的双台 JSON HTTP 服务。计时台与颁发台各自访问自己的 SQLite 库，经 HTTP 交接。下面约定在原接口之上新增换证业务。

## 定稿与办证

- 计时台 `/publish` 可选布尔 `replaceable`，省略等同 `false`。首次成功定稿即固定该轮的换证资格。同轮相同裁定及资格重投仍返回原成绩，同轮改资格沿用 `409 publication_conflict`。启用换证的成绩在 `/publish` 和 `/result` 响应中增加 `replaceable: true`。普通成绩及原有成绩保持原响应格式。
- 颁发台 `POST /replace` 收 `request_id` 和 `original_request_id`，均为非空字符串。后者是本台已成功首发的 `/issue` 请求号。新单沿用该原单的轮次、成绩、名次、跑号、冲线与照片字段，返回自己的 `receipt_id`、`request_id`，以及等于原单 `receipt_id` 的 `replaces_receipt_id`。每个正式名次至多换一次。
- `/issue` 与 `/replace` 的成功请求共用请求号。同一操作同参重投返回原先办出的凭单，成功号被用于异参或另一操作时返回 `409 request_conflict`。已成功的换证在封存后也按原参复领。原请求不存在返回 404。原请求指向换发件、该轮未启用换证、该名次已换过或封存已先确定终局时返回 409。拒绝的换证不产生新凭单。

## 有效件与封存

- `/receipt` 分别按原出单号和换证号返回各自的凭单。尚无实发的请求号返回 404。`/issue` 原号复领始终返回它办出的原单。
- `/actuals` 沿用 `result_id` 和 `receipts`，每个已发名次仅列当前有效件，按名次升序。换件保留 `replaces_receipt_id`，首发件沿用原格式。
- `/seal` 沿用 `heat_id` 和 `result_id`。仍按正式成绩逐名核对身份及出处。欠单返回 `409 missing_awards` 和 `missing_places`，之后仍可继续首发和换证。齐备时固定用于交班的有效凭单。换证已先取得生效决定的，交班件必须载新单和原件引用。齐备封存已先取得终局的，尚未生效的换证必须退回。请求重叠时允许任一先取得业务决定，回包顺序不改变已经取得的决定。
- `/report` 仍返回冻结的 `heat_id`、`result_id`、`result` 和 `receipts`。`result` 与该轮 `/result` 返回的正式成绩相同，`receipts` 按名次排列并保留换证引用。已冻件和原封存请求均可在颁发台停机时从计时库复领。普通轮与已有交班件照旧。
- 失答或断联时，如果需要的对台事实暂不可核实，可以返回 503。恢复联通并重开后，以原请求继续办理。已经生效的决定必须保留，不能重复换发或另取一组凭单封存。可用的本地原单和已冻报告照常可读。

## 两人样例

登记 R，名册为 A、B，起跑 1000 毫秒。两人均在 2400 冲线，事件号分别为 R-A、R-B。关闭采集后，以 `{"heat_id":"R","replaceable":true,"rulings":[{"elapsed_ms":1400,"photo_id":"P01","order":["A","B"]}]}` 定稿。以下以 `result-R` 表示返回的成绩号。

| 台 | 路径 | 请求 |
| --- | --- | --- |
| 颁发 | `/issue` | `{"request_id":"a0","result_id":"result-R","place":1,"runner":"A"}` |
| 颁发 | `/issue` | `{"request_id":"b0","result_id":"result-R","place":2,"runner":"B"}` |
| 颁发 | `/replace` | `{"request_id":"a1","original_request_id":"a0"}` |
| 计时 | `/seal` | `{"heat_id":"R","result_id":"result-R"}` |

只有 a0 时，封存报欠第二名。此后可以换发 a1，再补 b0。封存件和有效列表均按名次得到 a1、b0。a1 的 `replaces_receipt_id` 等于 a0 的凭单号，按 a0 查回的仍是原单。在另一轮先发齐原单并取得封存决定，随后提交的换证被拒，该轮报告和有效列表保留原单。若成功回包丢失，重开后以原参复领，对照有效列表、报告和两个请求号的查询结果。

## 核验入口

原回归见 README。完成后在现有 `.pointwise-runtime.json` 中让 `verify` 执行原回归与换证交班核验，让 `demo` 输出实际办出的凭单和交班件，展示上面的两种先后。保留清单版本和运行方式。命令字段使用参数数组，`setup` 是准备命令的数组。核验断言失败须返回非零。

`tests/http_fixture.py` 的 `LocalMeet` 提供暂缓投递、丢弃成功回包和同库重开。`replacement_fixture.hold_success_reply(meet, desk, path)` 可在指定台处理完一个成功请求后暂缓回包。先在后台提交请求，再等待上下文返回的事件。事件到达后可以发另一请求，退出上下文会释放原回包。`python3 -B replacement_fixture.py` 使用普通开轮验证夹具。
