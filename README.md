# 南桥陶艺工坊

试涂讲评台保存试片稿、冻结作业、场次、实涂原执和讲评册。备料清洗台保存刷具、装填、领用和清洗记录。两台用环回 HTTP 核对领用和场况，各自保存 SQLite 数据。系统以实涂事务的提交模拟现场生效。Python 3.11 标准库即可运行。

## 启动与双窗口演练

在项目根目录打开两个终端，分别运行以下命令。

```sh
python3 -B -m application.server --db teaching.sqlite3 --port 8765 --bench-url http://127.0.0.1:8766
```

```sh
python3 -B -m bench.server --db bench.sqlite3 --port 8766 --teaching-url http://127.0.0.1:8765
```

在浏览器分别打开 `http://127.0.0.1:8765/` 和 `http://127.0.0.1:8766/`。首次启动会补齐 `samples/workshop.json` 中的初始三格稿 D1、红蓝两种釉和刷具 P。继续使用原数据库会保留之前的记录。本次演练使用新数据库，或改用尚未登记的场次号以及当前清洁的刷具。

1. 在试涂讲评台查阅 D1。可登记同一底稿的新修订，已有修订继续按号查阅。
2. 冻结 D1 的红釉作业，提交目标 `2,1`。作业按稿序确定目标 `[1,2]`，记下返回的作业号。
3. 登记场次 `S1` 与桌位。在备料清洗台给 `S1` 装填 `red`，领出 `P`，记下领刷号。
4. 带作业号、领刷号和 `S1` 回到试涂台开场。试涂页显示目标格 1、2、红釉和刷具 P。
5. 先用 `A2` 实涂格 2，再用 `A1` 实涂格 1。用原号查 `A2` 或原样再交表单，得到序号 1 的原执。
6. 打开本场讲评。两格齐备后输入讲评说明并签册。记下册号，册内实际顺序是格 2、格 1。
7. 在备料台凭 `P` 和 `S1` 归还清洗。原领用不再是当前领用，刷具可以给下一场装填。
8. 重启两台并使用原数据库。在讲评台按原册号查领，确认覆盖和逐笔出处保持原样。

覆盖的输入是冻结作业的目标格序和本场已提交的实涂原执。讲评核对原执场次、刷具和目标归属，对有效原执的目标格去重，再按稿序列出已覆盖格与欠格。覆盖用整数格数表示。没有实执时覆盖为 0。两次实涂同一格保留两笔出处，只覆盖一格。实涂笔序在试涂事务内分配，签册固定该顺序及当时的覆盖和说明。

## 公开接口

网页表单与 `/api` 下的对应 JSON 入口共用业务规则。GET 查询参数保留表中字段名。JSON 写入的编号为整数，格表为整数数组。网页格表使用逗号分隔。场次、釉种、刷具、修订和操作号均为字符串标识。备料员填写实际装填的釉种编号，开场核对其是否等于冻结作业釉种。

| 台面 | 方法与路径 | 入参或查询 | 成功结果 |
| --- | --- | --- | --- |
| 试涂 | `GET /glazes` | 无 | 釉种编号和名称 |
| 试涂 | `POST /glazes` | `glaze`, `label` | 登记或更新目录名称 |
| 试涂 | `POST /revision` | `panel`, `revision`, `title`, `cells`, `eligible` | 新的稿修订 |
| 试涂 | `GET /revision` | `revision` | 此版稿格与可试格 |
| 试涂 | `POST /release` | `revision`, `glaze`, `targets` | 含固定修订、釉种及有序试格的作业 |
| 试涂 | `GET /release` | `release` | 原冻结作业 |
| 试涂 | `POST /session` | `session`, `desk` | 待备料场次 |
| 试涂 | `POST /open` | `session`, `release`, `issue`, 可选 `wet_cell` | 已开放及已固定的领用 |
| 试涂 | `GET /session`, `GET /session-state`, `GET /workbench` | `session` | 场记录、权威场况或本场试涂页 |
| 试涂 | `POST /apply` | `session`, `cell`, `brush`, `operation` | 本次实涂首执或同参原执；湿印格底涂回含 `slip` |
| 试涂 | `GET /receipt` | `session`, `operation` | 只读原执，湿印格底涂同样含 `slip` |
| 试涂 | `GET /wet-station` | `session` | 本场湿印格、校对与已办底涂 |
| 试涂 | `POST /press-check` | 实压原执字段 | 补记匹配实压以补核 |
| 试涂 | `GET /review` | `session` | 即时讲评或已签快照 |
| 试涂 | `POST /finish` | `session`, `notes` | 关闭场次并签存讲评册 |
| 试涂 | `GET /book` | `book` | 原讲评册 |
| 备料 | `POST /load` | `brush`, `session`, `glaze` | 同次装填和领刷 |
| 备料 | `GET /brush`, `GET /issue`, `GET /fill` | `brush`, `issue` 或 `fill` | 刷具状态、当前领用或实填记录 |
| 备料 | `POST /clean` | `brush`, `session` | 归还清洗记录 |
| 备料 | `GET /cleaning` | `cleaning` | 指定归还清洗记录 |
| 备料 | `GET /clock` | 无 | 本台现场可见仪器读数 |
| 备料 | `GET`, `POST /wet-press` | `slip`；`POST` 另加 `operation` | 现场资格或实压原执 |
| 备料 | `GET /wet-press-receipt` | `session`, `operation` | 实压原执 |
| 备料 | `GET /wet-press-list` | `session` | 本场实压原执列表（供补核） |

空选、重复、非整数或不属于可试集合的目标返回 422。开场材料或归属冲突、用错刷、同号异参、覆盖欠缺或清洗条件不足返回 409。欠格的 JSON 错误包含按稿序列出的 `missing` 与当前 `coverage`。关闭后同参仍可复领，首次试涂返回 409。查无此号返回 404，另一台无法查证时返回 503。结册与闭场同次提交，存储失败会留下仍可办理的原场次。

## 回归和演示

```sh
python3 -B check_project.py
python3 -B demo.py
```

回归入口由运行环境提供，从 `tests` 包发现完整套件。也可直接运行 `python3 -B -m unittest discover -v`。回归及演示使用独立临时库和环回端口，答案不依赖试涂操作号的字典顺序或网络回包顺序。演示先核对覆盖、逐笔出处、原册和刷具状态，再输出结构化实测记录。
