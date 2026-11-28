# 会员空间 · 小程序活跃面板聚合接口

`GET /api/dash/mini-activity?site_id=&period=` 一次返回管理驾驶舱里「小程序活跃」面板的六块指标：
认证覆盖率、月活跃会员企业占比、日活/月活趋势、资源大厅转化率、活动报名到场率、访问量前 10 页面。

数据只读两张来源：**S3-TRK 的日汇总表**（`trk_daily_summary` / `trk_page_daily` / `trk_hall_daily`）与
**S2-CRM 的核心对象**（会员企业、联系人、互动记录、活动报名）。**原始事件表 `s3_trk_event_raw` 从不被查询**，
这一点由测试通过 SQLAlchemy 的 `before_cursor_execute` 钩子采集全部 SQL 后断言，不靠人工保证。

## 一、依赖与运行环境

- Python 3.11+（实测 3.11.9）
- PostgreSQL 16（生产；测试可在 SQLite 内存库跑，AC3 的 SQL 断言两种后端都跑过）
- Redis（可选：未配置缓存地址时接口照常工作，只是每次都回源）

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
```

预期输出尾行形如 `Successfully installed fastapi-0.136.1 ... SQLAlchemy-2.0.49 ...`。

配置只从环境变量读，仓库里没有任何凭证：

| 变量 | 用途 | 缺省 |
| --- | --- | --- |
| `DASH_DATABASE_URL` | SQLAlchemy 连接串 | 内存 SQLite |
| `DASH_REDIS_URL` | 缓存地址 | 空（不缓存） |
| `DASH_TOKENS` | 调用方令牌表，JSON：令牌 → {agent, scopes, sites} | 空（全部 401） |
| `DASH_TOKENS_FILE` | 同上，改从文件读（与 `DASH_TOKENS` 二选一） | 空 |
| `DASH_CACHE_TTL` | 缓存秒数（0 至 86400） | 300 |

令牌表在启动时解析一次：字段类型、取值范围、令牌长度（16 至 128）、站点与 scope 的字符集都在这一步校验，不合规直接启动失败并指出出错字段（不回显取值）；进程内只保留令牌的 SHA-256 摘要，请求到达时先校验形状再按摘要查表。文档解析失败不会变成运行期 500。

### 建表与灌虚构数据

```bash
export DASH_DATABASE_URL="postgresql+psycopg://dash@db-host:5432/dashpanel"
alembic upgrade head                      # 建 10 张表
python tools/make_fixtures.py             # 生成 8 份 CSV（3257 行）
python tools/handcalc.py                  # 独立手算，落 expected/ac1.json 等答案表
```

预期输出（`make_fixtures.py`）：

```
member_company.csv           128 rows
contact.csv                  482 rows
trk_daily.csv                753 rows
crm_interaction.csv          125 rows
trk_page.csv                1524 rows
trk_hall.csv                 127 rows
event_registration.csv        27 rows
trk_event_raw.csv             90 rows
```

预期输出（`handcalc.py` 首行）：

```
ac1.json auth_coverage=0.6522(300/460) mau_ratio=0.6417(77/120)
```

### 启动

```bash
export DASH_TOKENS='{"token-demo-0001":{"agent":"panel-reader","scopes":["dash:read"],"sites":["S-1001"]}}'
.venv/Scripts/python -m uvicorn app.main:app --port 8000
```

服务默认监听 8000 端口。请求示例（`curl -H "Authorization: Bearer token-demo-0001" "$DASH_BASE/api/dash/mini-activity?site_id=S-1001&period=30d"`）。

### 跑测试

```bash
.venv/Scripts/python -m pytest tests -q
# 82 passed

export DASH_TEST_DATABASE_URL="postgresql+psycopg://dash@db-host:5432/dashpanel"
.venv/Scripts/python -m pytest tests -q
# 82 passed
```

## 二、口径（口径库编码）

| 编码 | 指标 | 计算 |
| --- | --- | --- |
| MC-001 | 认证覆盖率 | 已认证联系人 ÷ 会员企业联系人总数（软删除、`status<>'active'` 均剔除） |
| MC-002 | 月活跃会员企业占比 | 窗口内有有效互动的会员企业 ÷ 有效会员企业；**有效互动 = 小程序事件 ∪ CRM 线下互动** |
| MC-003 | 日活 / 月活趋势 | 按日返回 `{date, dau, mau}`，窗口内逐日补齐，无数据日为 0 |
| MC-004 | 资源大厅转化率 | 资源大厅有效转化数 ÷ 曝光数 |
| MC-005 | 活动报名到场率 | 实际到场人数 ÷ 报名人数 |
| MC-006 | 访问量前 10 页面 | 按 PV 降序取 10，PV 相同按 route 升序（保证可复现） |

MC-002 的分子用并集：企业只要有一条 CRM 线下互动（`visit` / `call` / `meeting`）就计入，
即使当月小程序事件为 0；反过来两类都没有的企业不进分子。实现上是两个来源分别取集合再求并，
不是 JOIN 交集。

所有比率四舍五入到小数点后 4 位，规则是 `Decimal` 的 `ROUND_HALF_UP`（不是 Python 内置 `round` 的银行家舍入）；
分母为 0 时 `value` 返回 `null` 并给 `note`，不抛 500。

## 三、响应与错误

统一信封，成功与失败同一套键：

```json
{"code": 0, "message": "ok", "data": {"cert_coverage": {"code": "MC-001", "value": 0.6522, "numerator": 300, "denominator": 460, "unit": "ratio"}, "monthly_active": {"code": "MC-002", "value": 0.6417, "numerator": 77, "denominator": 120, "unit": "ratio", "members": ["C-0001", "..."]}, "activity_sources": {"C-0011": ["crm_offline"]}, "trend": [{"date": "2026-10-30", "dau": 50, "mau": 46}], "hall_conversion": {"code": "MC-004", "value": 0.0844, "numerator": 360, "denominator": 4265, "unit": "ratio"}, "event_attendance": {"code": "MC-005", "value": 0.6667, "numerator": 18, "denominator": 27, "unit": "ratio", "attended": 18, "registered": 27}, "top_pages": [{"route": "/pages/jobs/index", "pv": 12270, "uv": 3086, "rank": 1}], "meta": {"site_id": "S-1001", "period": "30d", "window": {"start": "2026-10-30", "end": "2026-11-28", "days": 30}, "metric_version": "2026.11.1", "sources": ["..."], "cache_hit": false}}, "request_id": "1f4c2b8e5a9d4c6fb0e7a3d21c58f902"}
```

| 情况 | HTTP | 信封 `code` |
| --- | --- | --- |
| 缺令牌 / 未知令牌 | 401 | 40301 |
| 令牌缺 `dash:read` | 403 | 40302 |
| `site_id` 不在令牌可见范围（或为空） | 403 | 40303 |
| `period` 非 `7d`/`30d`/`90d` | 422 | 42201 |

越权站点返回 403 而不是 200 空数据，避免调用方把「没权限」误读成「没数据」。

## 四、缓存

- 键 `dash:mini-activity:{site_id}:{period}:{度量库版本}`，TTL 300 秒。
- 缓存命中时不执行任何 SQL（测试用同一个钩子断言语句数为 0，并断言 `meta.cache_hit=true`）。
- 口径库版本变化后旧键不再命中：`REGISTRY_VERSION` 参与组键，改口径版本即天然失效。

## 五、依赖工单与接口桩

| 依赖 | 真实对接点 | 本仓库桩 |
| --- | --- | --- |
| S3-TRK（埋点与采集） | `trk_daily_summary`、`trk_page_daily`、`trk_hall_daily` 三张日汇总表 | `app/stubs/trk_stub.py` 写明表结构与上游职责 |
| S2-CRM（CRM 核心对象） | `s2_crm_member_company`、`s2_crm_contact`、`s2_crm_interaction`、`s2_crm_event`、`s2_crm_event_registration` | `app/stubs/crm_stub.py` 写明有效互动类型白名单 |

本单按「先用接口桩或 mock 先行」的约定，把两张来源的读写都收敛在 `app/services/trk.py` 与 `app/services/crm.py` 两个只读仓储里；
上游真实表名一变，只改这两个文件即可，指标计算与测试不动。

## 六、目录

```
app/main.py                应用装配、错误处理、健康检查
app/api/dash.py            GET /api/dash/mini-activity
app/envelope.py            统一信封
app/deps.py                令牌、scope、站点可见性、缓存、时间窗依赖
app/metrics/registry.py    口径库（code → 计算函数）
app/metrics/bootstrap.py   注册 MC-001..MC-006
app/metrics/calc.py        六项计算
app/metrics/period.py      周期 → 闭区间窗口
app/services/trk.py        S3-TRK 日汇总只读仓储
app/services/crm.py        S2-CRM 只读仓储
app/stubs/                 两张来源的接口桩与对接点说明
app/sqlwatch.py            SQL 采集器（AC3 的取证工具）
app/fixtures.py            虚构数据集灌库
migrations/                Alembic 迁移（reversible）
tools/make_fixtures.py     生成虚构 CSV
tools/handcalc.py          独立手算（不 import 生产代码）
tools/report_checks.py     生成 docs/checks 下的机器可读日志
tools/bench.py             延迟基准
tests/                     82 条 pytest（10 个文件）
docs/openapi/mini-activity.yaml  OpenAPI 片段
docs/checks/               实测日志
```

## 七、口径版本

`app/metrics/registry.py` 的 `REGISTRY_VERSION = "2026.11.1"` 是缓存组键的一部分，
也是响应 `meta.metric_version` 的值：口径改动必须同时改版本号，否则旧缓存会继续命中。
