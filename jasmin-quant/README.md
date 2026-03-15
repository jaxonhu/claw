# jasmin-quant

一个本地优先（local-first）的轻量量化数据工作台。

现在项目的数据分工是：

- **Tushare**：负责 **A 股（SH./SZ.）日线历史数据** 与 **quote-equivalent（日线近似报价）**
- **Moomoo / OpenD**：继续负责 **港股 / 美股** 的实时 quote、分钟线、历史 K 线，以及现有 intraday 工作流

目标不是推翻原架构，而是在现有 CSV 落地 + local-first 读取的基础上，把 **A 股 provider 明确收口到 Tushare**，同时保持 **HK / US 继续走 Moomoo**。

---

## 当前能力

### Moomoo 路径（保持原有能力）

- 查询实时行情（quote）
- 查询当前 K 线（默认 5 分钟 bar / `K_5M`）
- 自动保存到本地 CSV
- local-first 读取单根 bar、单日、区间数据
- 对 5 分钟 bar 生成 `bar_date + bar_index_5m + code` 索引字段
- 支持 Apple Notes watchlist / watcher / briefing / 分析流程

### Tushare 路径（A 股当前主路径）

- 支持 **A 股代码**：`SH.600519`、`SZ.000001`
- 支持 **日线历史同步** 到本地 CSV
- 支持 **读取最近 N 根日线**（`K_DAY`）
- 支持 **quote-equivalent**：用最近一个交易日的日线数据生成统一 quote 结构并落地本地 CSV
- 支持 `autype=QFQ / HFQ / NONE`
- 保持和现有存储层兼容，不另起一套数据目录

> 当前 Tushare 接入先聚焦 **A 股 `quote + K_DAY history`**。
> A 股分钟级数据接口暂未接入；A 股日内监控/分钟线相关能力暂不走 Tushare。

---

## 目录结构

```text
jasmin-quant/
├─ README.md
├─ requirements.txt
├─ .gitignore
├─ config/
├─ data/
│  ├─ quotes/
│  └─ kline/
└─ src/
   └─ jasmin_quant/
      ├─ api.py
      ├─ cli.py
      ├─ code_utils.py
      ├─ config.py
      ├─ moomoo_client.py
      ├─ services.py
      ├─ storage.py
      └─ tushare_client.py
```

---

## 环境要求

- Python 3.9+
- `pandas`
- `tushare`（A 股日线/quote-equivalent）
- `moomoo-api`（港股 / 美股 / 分钟线 / OpenD 路径）
- 本机运行 OpenD（仅 Moomoo 路径需要）

---

## 安装

```bash
cd /Users/nino/claw/jasmin-quant
python3 -m pip install -r requirements.txt
```

---

## 配置

### Moomoo

默认读取：

- `MOOMOO_HOST`，默认 `127.0.0.1`
- `MOOMOO_PORT`，默认 `11111`

### Tushare

A 股路径现在要求 token。支持以下环境变量：

- `JASMIN_QUANT_TUSHARE_TOKEN`
- `TUSHARE_TOKEN`

示例：

```bash
export TUSHARE_TOKEN="你的_tushare_token"
```

如果没有 token，A 股 `SH./SZ.` 的 `quote` / `K_DAY` 请求会直接报清晰错误，而不会偷偷回退到别的 provider。

---

## Provider 说明

CLI 和 API 现在支持：

- `--provider moomoo`
- `--provider tushare`
- `--provider auto`（默认）

`auto` 的规则：

- **A 股 `fetch-quote`** → 自动走 **Tushare**
- **A 股 `K_DAY` 历史/最近日线** → 自动走 **Tushare**
- **HK / US** → 继续走 **Moomoo**
- **A 股非 `K_DAY` 的分钟/intraday 请求** → 不会自动切去 Tushare；这类能力当前仍不在 Tushare provider 范围内

这样可以保持：

- **A 股日级数据来源明确统一**
- **HK / US 现有 Moomoo 流程不被破坏**
- **local-first 架构不变**

---

## 常用代码格式

- 港股：`HK.00700`
- 美股：`US.AAPL`
- 沪市：`SH.600519`
- 深市：`SZ.000001`

项目对外继续使用 `SH.` / `SZ.` 风格；Tushare 内部会自动转换成 `600519.SH` / `000001.SZ` 这类 `ts_code`。

---

## 用法

### 1) 查询并保存实时行情（港股 / 美股，Moomoo）

```bash
python3 -m src.jasmin_quant.cli fetch-quote --code HK.00700 --provider moomoo
```

### 2) 查询并保存 A 股 quote-equivalent（Tushare）

```bash
python3 -m src.jasmin_quant.cli fetch-quote --code SH.600519 --provider tushare
```

如果你用默认 `auto`，A 股 quote 也会自动走 Tushare：

```bash
python3 -m src.jasmin_quant.cli fetch-quote --code SZ.000001
```

说明：

- 这里的“quote”对 Tushare 这条实现来说不是逐笔实时盘口
- 它是用**最近一个交易日的日线数据**统一成现有 quote CSV 结构
- 适合本地归档、日级别分析输入、基础本地查询

### 3) 查询并保存 Moomoo 5 分钟 K 线

```bash
python3 -m src.jasmin_quant.cli fetch-kline --code HK.00700 --num 120 --provider moomoo
```

### 4) 查询并保存 A 股最近 N 根日线（Tushare）

```bash
python3 -m src.jasmin_quant.cli fetch-kline --code SH.600519 --ktype K_DAY --num 30 --provider tushare
```

默认保存到：

```text
data/kline/SH.600519_K_DAY.csv
```

### 5) 同步一段 A 股日线历史到本地 CSV

```bash
python3 -m src.jasmin_quant.cli sync-history \
  --code SH.600519 \
  --start 2025-01-01 \
  --end 2025-03-14 \
  --ktype K_DAY \
  --provider tushare
```

如果用默认 `auto`，A 股 `K_DAY` 也会自动走 Tushare：

```bash
python3 -m src.jasmin_quant.cli sync-history \
  --code SZ.000001 \
  --start 2025-01-01 \
  --end 2025-03-14 \
  --ktype K_DAY
```

### 6) 查看本地 quote CSV

```bash
python3 -m src.jasmin_quant.cli read-local --kind quote --code SH.600519
```

### 7) 查看本地 kline CSV

```bash
python3 -m src.jasmin_quant.cli read-local --kind kline --code SH.600519 --ktype K_DAY
```

### 8) 继续使用原有 local-first 读取 bar/day/range

这些接口都还在，原有 HK / US 5m 工作流不变：

```bash
python3 -m src.jasmin_quant.cli read-bar --code HK.00700 --date 2026-03-13 --bar-index 62 --ktype K_5M
python3 -m src.jasmin_quant.cli read-day --code HK.00700 --date 2026-03-12 --ktype K_5M
python3 -m src.jasmin_quant.cli analyze-day --code HK.00700 --date 2026-03-12 --ktype K_5M
python3 -m src.jasmin_quant.cli analyze-window --code HK.00700 --start 2026-03-10 --end 2026-03-13 --ktype K_5M
python3 -m src.jasmin_quant.cli briefing --code HK.00700 --focus-date 2026-03-13 --start 2026-03-10 --end 2026-03-13 --ktype K_5M
```

---

## 默认数据路径

- Quote：`data/quotes/<CODE>.csv`
- Kline：`data/kline/<CODE>_<KTYPE>.csv`

---

## Python API

```python
from src.jasmin_quant import JasminQuantAPI

api = JasminQuantAPI()

# 港股 quote（Moomoo）
hk_quote = api.get_quote("HK.00700", provider="moomoo")

# A 股 quote-equivalent（Tushare）
cn_quote = api.get_quote("SH.600519", provider="tushare")

# A 股最近 30 根日线
cn_daily = api.get_recent_5m_bars(
    "SH.600519",
    num=30,
    ktype="K_DAY",
    provider="tushare",
)

# A 股日线历史同步
hist = api.sync_history(
    "SZ.000001",
    start="2025-01-01",
    end="2025-03-14",
    ktype="K_DAY",
    provider="tushare",
)
```

---

## Notes / Watcher / 市场时段

Apple Notes watchlist、market-aware watcher、Telegram-ready dispatch、CN/HK/US 交易时段过滤这些原有功能保持不变。

其中 watcher 现在同时支持两类日内 W 底触发：

- `intraday_w_bottom_breakout`：只检查结构本身（两次低点接近、二次回踩不明显破坏、反弹形成颈线、最新 5m 收盘突破颈线）
- `intraday_w_bottom_volume_breakout`：在同样结构基础上，额外要求触发 bar 成交量大于前 `volume_avg_bars` 根均量
- Apple Notes 自然语言里，类似“当日内形成 W 底时通知”会映射到前者；带“放量”表述的 W 底才会映射到后者

注意：

- watcher 里依赖的日内 5 分钟形态识别，仍然更适合走 Moomoo 分钟数据
- 本次 Tushare 路径主要覆盖 **A 股日级数据**
- 如果后面要把 A 股分钟数据也切进来，可以继续在 provider 层扩展，不需要重写存储层

---

## 当前限制

- **Tushare provider 当前只实现 `K_DAY`**，没有在本项目里接入分钟线
- `provider=tushare` 当前支持 `autype=QFQ / HFQ / NONE`
- Tushare 这条“quote”实现是日线近似报价，不是实时盘口
- Tushare token 权限 / 积分不足时，请求会失败并返回明确错误
- 还没有把交易所 holiday calendar 接进统一交易日历层

---

## 适合的下一步

- 补 A 股分钟线 provider 能力
- 增加更明确的 provider protocol / interface
- 把交易日历（CN/HK/US）统一到一层 market calendar service
- 在 briefing / analysis 中为 `K_DAY` 增加更明确的日级分析入口
