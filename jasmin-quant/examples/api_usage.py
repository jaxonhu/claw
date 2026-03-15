from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.jasmin_quant import JasminQuantAPI

api = JasminQuantAPI()

# 1) 拉取并保存最新 quote（Moomoo）
quote_df = api.get_quote("HK.00700", provider="moomoo")
print("QUOTE / MOOMOO")
print(quote_df[["code", "data_date", "data_time", "last_price"]].to_string(index=False))

# 2) 拉取并保存最近的 5 分钟 bar（Moomoo）
recent_df = api.get_recent_5m_bars("HK.00700", num=12, provider="moomoo")
print("\nRECENT 5M BARS / MOOMOO")
print(recent_df[["code", "time_key", "open", "close", "high", "low", "volume"]].tail(3).to_string(index=False))

# 3) local-first 读取某一天的全部 5 分钟 bar
bars_day = api.get_day_bars("HK.00700", "2026-03-12", provider="moomoo")
print("\nDAY BARS / LOCAL")
print(bars_day.tail(3).to_string())

# 4) local-first 读取某一根 bar
one_bar = api.get_bar("HK.00700", "2026-03-12", 62, provider="moomoo")
print("\nONE BAR / LOCAL")
if hasattr(one_bar, "to_frame"):
    print(one_bar.to_frame().T.to_string(index=False))
else:
    print(one_bar)

# 5) 演示 A 股日线/quote（Tushare，需要 token）
cn_quote = api.get_quote("SH.600519", provider="tushare")
print("\nQUOTE-EQUIVALENT / TUSHARE")
print(cn_quote[["code", "data_date", "last_price"]].to_string(index=False))

cn_daily = api.get_recent_5m_bars("SH.600519", num=5, ktype="K_DAY", provider="tushare")
print("\nRECENT DAILY BARS / TUSHARE")
print(cn_daily[["code", "time_key", "open", "close", "high", "low", "volume"]].to_string(index=False))
