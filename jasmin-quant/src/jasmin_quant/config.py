from pathlib import Path
import os

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.getenv("JASMIN_QUANT_DATA_DIR", PROJECT_ROOT / "data"))
QUOTE_DIR = DATA_DIR / "quotes"
KLINE_DIR = DATA_DIR / "kline"

MOOMOO_HOST = os.getenv("MOOMOO_HOST", "127.0.0.1")
MOOMOO_PORT = int(os.getenv("MOOMOO_PORT", "11111"))

DEFAULT_AUTYPE = os.getenv("JASMIN_QUANT_AUTYPE", "QFQ")
DEFAULT_KTYPE = os.getenv("JASMIN_QUANT_KTYPE", "K_5M")
DEFAULT_KLINE_NUM = int(os.getenv("JASMIN_QUANT_KLINE_NUM", "120"))
DEFAULT_PROVIDER = os.getenv("JASMIN_QUANT_PROVIDER", "auto")

for path in (DATA_DIR, QUOTE_DIR, KLINE_DIR):
    path.mkdir(parents=True, exist_ok=True)
