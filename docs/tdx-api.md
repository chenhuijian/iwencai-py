# TDX 行情与 K 线 API

本文面向调用本地 `iwencai-py` 服务的项目。问财用于自然语言选股，TDX 用于按股票代码读取行情与 K 线；两条链路独立。

## 1. 安装与启动

需要 Python **3.10 或更新版本**。在项目根目录安装依赖后启动：

```powershell
python -m pip install -e .
python -m iwencai_cli.server
```

也可双击 `start_iwencai_server.bat`。默认地址为 `http://127.0.0.1:8765`，管理台为 `/`，交互式接口文档为 `/docs`。

TDX 使用 `tdxdata==0.2.15` 直连行情节点，不要求安装通达信客户端、打开 Chrome 或登录问财，不消耗问财账号额度。只使用行情接口时，无需添加问财账号。

服务启动后在后台刷新地址并验活节点，不等待这一步完成才开放接口。节点尚未准备好时，取数请求也会自行尝试候选节点。管理台支持刷新状态、更新地址、验活、报价及 K 线测试；打开页面只读节点状态，若处于维护中则每 2 秒更新状态，维护结束后停止，不会自动请求测试股票的行情。

文档入口：

| 路径 | 内容 |
|---|---|
| `GET /api/docs` | 全部接入文档索引 |
| `GET /api/docs/tdx-api` | 本文的 JSON 包装 |
| `GET /api/docs/tdx-api.md` | 本文的 Markdown 原文 |
| `GET /api/docs/local-api.md` | 问财、多账号、额度和选股接口 |

## 2. 数据范围与约定

- 仅支持沪深 A 股六位字符串代码，包括主板、创业板、科创板；保留前导零。支持前缀为 `000/001/002/003/300/301/600/601/603/605/688/689`，前后空白会去除。前缀校验不代表该代码一定已上市。
- 不接受 `SH600519`、`600519.SH`、数字代码、ETF、指数和北交所代码。`000001` 固定表示深市平安银行，不表示上证指数。
- 价格单位为**元**，`volume` 为**手**（A 股一手为 100 股），`amount` 为**元**。报价、日线的原始成交量按手使用；`1m`、`5m` 的原始成交量按股返回，服务会除以 100 统一为手。成交量保留浮点数，不强制取整。
- `change_pct` 为百分数，例如 `1.25` 表示上涨 `1.25%`，不是 `0.0125`。
- 时间统一使用中国标准时间 `+08:00`。`fetched_at` 是本服务本次取数时间，**不是交易所行情发生时间**。收盘、节假日或停牌时，节点可能返回最近一次可用行情，不能仅凭 `fetched_at` 判断股票正在交易。
- K 线为**不复权**原始数据，`adjust` 固定为 `none`；当前不提供前复权或后复权。
- 无有效现价的股票不伪造为 `0`，放入 `missing_codes`。昨收或其他非关键字段缺失时为 `null`，不可计算的涨跌额、涨跌幅也为 `null`。
- 每次行情及 K 线请求重新访问节点，不缓存股票报价或 K 线结果；响应带 `Cache-Control: no-store`。仅缓存节点清单、进程内节点健康状态，同次请求内复用连接。
- 不混入腾讯、AkShare 或另一套本地 TDX HTTP 服务的数据。响应中的 `endpoint` 为实际取数节点，格式为 `host:port`。

## 3. 批量实时行情

```http
POST /api/tdx/quotes
Content-Type: application/json
```

```json
{
  "codes": ["600519", "000001"]
}
```

`codes` 必须含 1 至 50 个字符串代码，重复代码保留首次出现的一项。上限按原始数组长度检查。底层在同次连接内逐股读取，因此股票越多耗时越长；建议按实际需要分批请求。

当前客户端每次连接有固定握手等待；本机实测少量取数请求约需 13～16 秒，网络不佳、节点切换或批量请求时可能更久。该耗时不是服务时效保证，调用方应设置足够的请求超时。

PowerShell 示例：

```powershell
$payload = @{ codes = @('600519', '000001') } | ConvertTo-Json
Invoke-RestMethod -Method Post 'http://127.0.0.1:8765/api/tdx/quotes' `
  -ContentType 'application/json' -Body $payload -TimeoutSec 180
```

成功返回示意，数值仅用于说明字段：

```json
{
  "success": true,
  "source": "tdx",
  "fetched_at": "2026-12-22T10:00:03+08:00",
  "quotes": {
    "000001": {
      "code": "000001",
      "market": "SZ",
      "price": 10.1,
      "prev_close": 10.0,
      "change": 0.1,
      "change_pct": 1.0,
      "open": 10.02,
      "high": 10.2,
      "low": 9.98,
      "volume": 123456.0,
      "amount": 124690560.0,
      "fetched_at": "2026-12-22T10:00:02+08:00",
      "endpoint": "101.33.225.16:7709"
    }
  },
  "missing_codes": ["600519"],
  "errors": [
    {"code": "600519", "endpoint": "101.33.225.16:7709", "message": "未返回有效现价"}
  ]
}
```

`market` 为 `SH` 或 `SZ`。涨跌额和涨跌幅根据 TDX 现价、昨收计算，保留至 4 位小数；不包含股票名称。每只股票可有不同的取数时间和节点。

HTTP `200` 不代表所有代码都有报价，应始终检查 `missing_codes`。`errors` 包含股票缺失或节点重试信息，成功切换节点后也可能保留之前的错误。若股票停牌、代码未上市或无有效报价，可返回空 `quotes` 和对应的 `missing_codes`；节点整体无法取数则返回 `503`。

## 4. 日线与分钟线

```http
GET /api/tdx/kline?code=000001&period=1d&count=60
```

| 参数 | 类型/默认值 | 说明 |
|---|---|---|
| `code` | 必填字符串 | 六位沪深 A 股代码 |
| `period` | `1d` | `1d` 日线、`1m` 一分钟线、`5m` 五分钟线 |
| `count` | `60` | 从最近一根向过去扫描的原始 K 线条数，范围 1～10000 |
| `start_time` | 可选字符串 | 包含起点的时间筛选 |
| `end_time` | 可选字符串 | 包含终点的时间筛选 |

日期格式为 `YYYY-MM-DD`，也接受 ISO 8601 时间。不带时区时按 `+08:00` 解释，带时区时先转换为 `+08:00`。仅传日期的 `end_time` 包含该日全天；开始时间不得晚于结束时间。

**先扫描最近 `count` 根，再按时间筛选。** 时间参数不是服务端任意历史日期下载接口。例如只扫描最近 60 根，却筛选数年前日期，返回空数组；应在最大 10000 根范围内增加 `count`。节点实际保留的历史深度可能更少，分钟线也不保证能回溯到任意交易日。

超过 800 根时自动分页；结果按时间升序、同时间去重。过滤无效数据或时间范围后，返回条数可能小于请求条数。分页过程中失败会换节点重新读取整段，不把中断结果当成完整数据返回。

```powershell
Invoke-RestMethod 'http://127.0.0.1:8765/api/tdx/kline?code=000001&period=1m&count=320' -TimeoutSec 180
Invoke-RestMethod 'http://127.0.0.1:8765/api/tdx/kline?code=600519&period=1d&count=1000&start_time=2026-01-01&end_time=2026-12-22' -TimeoutSec 180
```

返回示意：

```json
{
  "success": true,
  "code": "000001",
  "period": "1d",
  "source": "tdx",
  "adjust": "none",
  "fetched_at": "2026-12-22T16:00:00+08:00",
  "endpoint": "101.33.225.16:7709",
  "bars": [
    {
      "datetime": "2026-12-22T00:00:00+08:00",
      "open": 10.02,
      "high": 10.2,
      "low": 9.98,
      "close": 10.1,
      "volume": 123456.0,
      "amount": 124690560.0
    }
  ],
  "count": 1,
  "exhausted": false
}
```

`count` 是本次实际返回条数。`exhausted=true` 表示扫描中某页少于请求条数，节点已经没有更多记录；`false` 仅表示扫描达到本次上限，**不保证更早仍有数据**。时间筛选为空不会单独令 `exhausted=true`。分钟线时间为节点返回的 K 线时间，不另行推算交易时段。

## 5. 节点状态与维护

| 接口 | 行为 |
|---|---|
| `GET /api/tdx/status` | 只读状态，不触发远程刷新、验活或股票报价 |
| `POST /api/tdx/hosts/refresh` | 下载远程地址清单并更新本地快照，不清空旧快照，不自动验活 |
| `POST /api/tdx/hosts/preflight` | 对候选节点真实读取报价和日 K，提前准备可用节点 |

```powershell
Invoke-RestMethod 'http://127.0.0.1:8765/api/tdx/status'
Invoke-RestMethod -Method Post 'http://127.0.0.1:8765/api/tdx/hosts/refresh' -TimeoutSec 60
Invoke-RestMethod -Method Post 'http://127.0.0.1:8765/api/tdx/hosts/preflight' -TimeoutSec 60
```

状态包含 `active_endpoint`、`endpoints`、`snapshot_path`、`last_refresh`、`last_preflight`、`maintenance`。各节点记录地址、`verified`、`available`、累计成功/失败次数、最近失败原因、平均请求耗时和剩余冷却秒数。`available=true` 仅表示未处于冷却期，需结合 `verified` 判断是否已真实取数验证。

`last_refresh`、`last_preflight` 初始为 `null`，执行后为包含 `finished_at` 及任务结果的对象。`maintenance.running` 为当前维护操作或 `null`，`last_error` 为最近一次维护错误或 `null`。所有节点健康统计只保留在当前进程内。

远程刷新返回 `status`：`ok` 已写入有效清单；`stale` 刷新失败但保留旧快照；`failed` 无有效清单或写入失败；`disabled` 已关闭远程清单。应同时检查 `failures` 与 `error`，不能只检查 HTTP `200` 或 `success`。刷新失败不影响配置节点、旧快照及内置节点继续工作。

预检默认最多选 12 个候选、4 个工作线程，找到 4 个可用节点或达到 20 秒预算后结束；未完成的探测会关闭连接并清理。返回 `live_count`、`live_hosts`、`probe_count`、`candidate_count`、`timed_out` 和 `status`。`status=failed` 表示本轮没有验活成功的节点，不影响问财服务。

自动维护使用 `+08:00`：启动后刷新并预检；周一至周五 `09:10`、`15:15` 刷新后预检，`12:50` 仅预检。这里按工作日安排，不额外查询交易所节假日日历。后台和手动维护互斥，正在维护时手动请求返回 `429`；维护不会定时刷新调用方的股票持仓价格。

## 6. 环境变量与持久化

启动前在 PowerShell 设置，例如：

```powershell
$env:TDX_HOST = '101.33.225.16'
$env:TDX_HOSTS = '101.35.121.35:7709;101.42.164.241:7709'
$env:TDX_HOST_COOLDOWN_SECONDS = '600'
python -m iwencai_cli.server
```

| 环境变量 | 默认/用途 |
|---|---|
| `TDX_HOST` | 可选首选地址，支持 `host:port` |
| `TDX_PORT` | 未单独写端口的地址使用此端口，默认 `7709` |
| `TDX_HOSTS` | 其他候选地址，以逗号或分号分隔，支持独立端口 |
| `TDX_REMOTE_SOURCE_URLS` | 默认下列两个 HTTPS JSON 源；逗号或分号分隔，最多使用 4 个。设置为空字符串可关闭远程刷新 |
| `TDX_HOST_COOLDOWN_SECONDS` | 节点失败后的冷却秒数，默认 `600` |
| `TDX_MAX_REQUEST_ATTEMPTS` | 每次取数最多尝试的不同节点数，默认 `5`，最小 `1` |
| `IWENCAI_DATA_DIR` | 可选数据根目录，节点快照在其 `tdx/hosts.json` 下 |
| `TDX_HOST_SNAPSHOT_PATH` | 可选快照完整路径，优先于数据根目录 |

默认远程地址源：

- [eltdx 节点清单](https://raw.githubusercontent.com/electkismet/eltdx/main/src/eltdx/tdx_server.json)
- [pyqauto 节点清单](https://raw.githubusercontent.com/tabman2026/pyqauto/main/config/pytdx_servers_extra.json)

默认节点快照位置为 Windows `%APPDATA%\iwencai-py\tdx\hosts.json`；没有 `APPDATA` 时为 `~/.iwencai-auth/tdx/hosts.json`。它独立于问财账号和 Cookie。快照使用 UTF-8 原子替换，远程全部失败时保留已有文件。

初次候选顺序为 `TDX_HOST`、`TDX_HOSTS`、本地快照、`tdxdata` 内置节点，按主机和端口去重；之后优先复用已验证节点并参考请求耗时排序。失败节点立即进入冷却，本次请求继续尝试其他节点，不要求调用方手动切换 IP。

## 7. 错误、并发与调用方责任

| HTTP 状态 | 场景 | 建议 |
|---|---|---|
| `200` | 正常读取、部分行情缺失、有效节点无目标历史记录，或节点维护已执行 | 检查 `missing_codes`、任务 `status`、空 `bars` 等业务字段 |
| `422` | 不支持的代码、参数类型错误、超量代码、非法周期/条数、时间范围错误 | 修正参数；错误信息可能是字符串或 FastAPI 校验数组 |
| `429` | 同时取数过多，或节点维护正在执行 | 按 `Retry-After` 延迟重试 |
| `503` | 没有可用节点、依赖缺失或取数重试全部失败 | 查看节点状态及服务日志，稍后重试，不使用旧报价冒充新行情 |

服务最多同时执行 4 个 TDX 取数请求，超出立即返回 `429`；该限制独立于问财查询队列。每个取数请求使用自己的连接，不跨请求共享 socket。节点切换和多页读取会增加耗时；调用方应设置适当超时，避免超时后立即重复堆积同一请求。

持仓由调用方管理。调用方应先筛出仍持有且需要报价的代码，再请求 `/api/tdx/quotes`；已全部卖出的股票不应继续进入刷新列表，其当日涨跌也应由持仓页面隐藏。TDX 服务不根据股票代码猜测持仓或交易状态。

Python（只使用标准库）调用示例：

```python
import json
from urllib.error import HTTPError
from urllib.request import Request, urlopen

request = Request(
    'http://127.0.0.1:8765/api/tdx/quotes',
    data=json.dumps({'codes': ['000001', '600519']}).encode('utf-8'),
    headers={'Content-Type': 'application/json'},
    method='POST',
)
try:
    with urlopen(request, timeout=180) as response:
        data = json.load(response)
except HTTPError as exc:
    raise RuntimeError(f'TDX HTTP {exc.code}: {exc.read().decode("utf-8")}') from exc

for code, quote in data['quotes'].items():
    print(code, quote['price'], quote['change_pct'])
if data['missing_codes']:
    print('无有效报价:', data['missing_codes'])
```

浏览器 JavaScript 示例（本机 `localhost` / `127.0.0.1` / `[::1]` 来源允许跨端口请求）：

```javascript
const response = await fetch('http://127.0.0.1:8765/api/tdx/quotes', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ codes: ['000001', '600519'] }),
});
const data = await response.json();
if (!response.ok) throw new Error(JSON.stringify(data.detail));
console.log(data.quotes, data.missing_codes);
```

## 8. 验证与排查

在项目根目录运行针对性测试，无需打包：

```powershell
python -m unittest discover -s tests -p 'test_tdx*.py'
```

无法取数时先查看 `/api/tdx/status` 中的冷却、失败原因和预检结果；再手动刷新地址、执行预检。远程清单下载失败时可配置 `TDX_HOSTS`，不必删除账号数据或节点快照。行情缺失但其他股票正常时，应检查股票代码、上市/停牌情况和源节点历史覆盖范围。

底层依赖及公共用法见 [tdxdata 项目文档](https://github.com/ShanNing-YU/a-share-tdxdata)。本服务只封装其现有公开客户端接口。
