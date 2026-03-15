from __future__ import annotations


def normalize_code(code: str) -> str:
    return str(code or "").strip().upper()


def is_cn_code(code: str) -> bool:
    return normalize_code(code).startswith(("SH.", "SZ."))


def split_cn_code(code: str) -> tuple[str, str]:
    normalized = normalize_code(code)
    if "." not in normalized:
        raise ValueError(f"Expected stock code like SH.600519 or SZ.000001, got: {code}")
    market, symbol = normalized.split(".", 1)
    if market not in {"SH", "SZ"}:
        raise ValueError(f"A-share provider only supports SH./SZ. codes, got: {code}")
    if not symbol or not symbol.isdigit():
        raise ValueError(f"A-share provider expects a numeric symbol after SH./SZ., got: {code}")
    return symbol, market


def to_tushare_code(code: str) -> str:
    symbol, market = split_cn_code(code)
    return f"{symbol}.{market}"


def from_tushare_code(ts_code: str) -> str:
    normalized = normalize_code(ts_code)
    if "." not in normalized:
        raise ValueError(f"Expected Tushare ts_code like 600519.SH or 000001.SZ, got: {ts_code}")
    symbol, market = normalized.split(".", 1)
    if market not in {"SH", "SZ"}:
        raise ValueError(f"Unsupported Tushare market suffix in ts_code: {ts_code}")
    if not symbol or not symbol.isdigit():
        raise ValueError(f"Expected numeric symbol in Tushare ts_code, got: {ts_code}")
    return f"{market}.{symbol}"


def to_tushare_adj(autype: str) -> str | None:
    normalized = str(autype or "").upper()
    if normalized == "QFQ":
        return "qfq"
    if normalized == "HFQ":
        return "hfq"
    if normalized == "NONE":
        return None
    raise ValueError(f"Unsupported adjust type for Tushare: {autype}")
