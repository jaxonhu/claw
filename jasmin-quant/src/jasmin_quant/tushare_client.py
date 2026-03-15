from __future__ import annotations

from datetime import date, timedelta
import os
import time

import pandas as pd
import tushare as ts

from .code_utils import from_tushare_code, to_tushare_adj, to_tushare_code


class TushareClientError(RuntimeError):
    """Raised when Tushare is not configured or returns unusable A-share data."""


class TushareClient:
    """A-share daily data provider backed by Tushare.

    Scope is intentionally explicit for now:
    - quote-equivalent from most recent daily bar
    - K_DAY recent bars
    - K_DAY historical sync
    """

    def __init__(self, token: str | None = None) -> None:
        self.token = token or os.getenv("JASMIN_QUANT_TUSHARE_TOKEN") or os.getenv("TUSHARE_TOKEN")
        if not self.token:
            raise TushareClientError(
                "Missing Tushare token for A-share data. Set JASMIN_QUANT_TUSHARE_TOKEN or TUSHARE_TOKEN, "
                "because jasmin-quant now routes SH./SZ. daily history and quote-equivalent through Tushare."
            )
        ts.set_token(self.token)
        self.pro = ts.pro_api(self.token)
        self._name_cache: dict[str, str] = {}

    def get_stock_quote(self, code: str) -> pd.DataFrame:
        end = date.today()
        start = end - timedelta(days=15)
        daily = self.request_history_kline(code=code, start=start.isoformat(), end=end.isoformat(), ktype="K_DAY")
        if daily.empty:
            raise TushareClientError(
                f"Tushare returned no recent daily data for {code}. "
                "Check that the code is a valid A-share symbol, the token is active, and the requested dates include trading days."
            )

        latest = daily.sort_values("time_key").tail(1).copy()
        latest["data_date"] = pd.to_datetime(latest["time_key"]).dt.strftime("%Y-%m-%d")
        latest["data_time"] = "15:00:00"
        latest["last_price"] = latest["close"]
        latest["price_spread"] = latest["change"]
        return latest[
            [
                "code",
                "name",
                "data_date",
                "data_time",
                "last_price",
                "open",
                "high",
                "low",
                "pre_close",
                "price_spread",
                "pct_chg",
                "volume",
                "turnover",
                "source_api",
            ]
        ].reset_index(drop=True)

    def get_cur_kline(self, code: str, num: int = 30, ktype: str = "K_DAY", autype: str = "QFQ") -> pd.DataFrame:
        self._validate_params(ktype=ktype, autype=autype)
        end = date.today()
        lookback_days = max(num * 4, 45)
        start = end - timedelta(days=lookback_days)
        daily = self.request_history_kline(code=code, start=start.isoformat(), end=end.isoformat(), ktype=ktype, autype=autype)
        daily = daily.sort_values("time_key")
        return daily.tail(num).reset_index(drop=True)

    def request_history_kline(
        self,
        code: str,
        start: str,
        end: str,
        ktype: str = "K_DAY",
        autype: str = "QFQ",
        max_count: int = 1000,
        extended_time: bool = False,
    ) -> pd.DataFrame:
        del max_count, extended_time
        self._validate_params(ktype=ktype, autype=autype)

        ts_code = to_tushare_code(code)
        start_date = self._to_yyyymmdd(start)
        end_date = self._to_yyyymmdd(end)
        if start_date > end_date:
            raise TushareClientError(f"Start date must be <= end date, got start={start} end={end}")

        raw = self._request_daily_with_retry(ts_code=ts_code, start_date=start_date, end_date=end_date, autype=autype, code=code)
        if raw is None or raw.empty:
            return pd.DataFrame(columns=self._kline_columns())
        source_api = "tushare.daily" if autype == "NONE" else f"tushare.pro_bar[{to_tushare_adj(autype)}]"
        return self._normalize_daily(raw, source_api=source_api)

    def _request_daily_with_retry(self, ts_code: str, start_date: str, end_date: str, autype: str, code: str) -> pd.DataFrame:
        last_error: Exception | None = None
        for attempt in range(3):
            try:
                return self._request_daily(ts_code=ts_code, start_date=start_date, end_date=end_date, autype=autype)
            except Exception as exc:  # pragma: no cover - network/auth dependent
                last_error = exc
                if attempt < 2:
                    time.sleep(attempt + 1)
        message = str(last_error) if last_error else "unknown error"
        if "积分" in message or "权限" in message or "permission" in message.lower():
            raise TushareClientError(
                f"Tushare request failed for {code}: {message}. "
                "The token may lack permission/points for this endpoint."
            ) from last_error
        raise TushareClientError(f"Tushare request failed for {code}: {message}") from last_error

    def _request_daily(self, ts_code: str, start_date: str, end_date: str, autype: str) -> pd.DataFrame:
        common_fields = "ts_code,trade_date,open,high,low,close,pre_close,change,pct_chg,vol,amount"
        adj = to_tushare_adj(autype)
        if adj is None:
            return self.pro.daily(ts_code=ts_code, start_date=start_date, end_date=end_date, fields=common_fields)
        return ts.pro_bar(
            api=self.pro,
            ts_code=ts_code,
            start_date=start_date,
            end_date=end_date,
            adj=adj,
            freq="D",
            asset="E",
        )

    def _validate_params(self, ktype: str, autype: str) -> None:
        if ktype != "K_DAY":
            raise TushareClientError(
                f"Tushare A-share provider currently supports K_DAY only, got ktype={ktype}. "
                "Use provider=moomoo for HK/US minute data and existing intraday flows."
            )
        if autype not in {"QFQ", "HFQ", "NONE"}:
            raise TushareClientError(
                f"Tushare A-share provider supports autype QFQ / HFQ / NONE only, got autype={autype}."
            )

    def _normalize_daily(self, df: pd.DataFrame, source_api: str) -> pd.DataFrame:
        normalized = df.copy()
        normalized["code"] = normalized["ts_code"].map(from_tushare_code)
        normalized["time_key"] = pd.to_datetime(normalized["trade_date"], format="%Y%m%d").dt.strftime("%Y-%m-%d 15:00:00")
        normalized["volume"] = pd.to_numeric(normalized.get("vol"), errors="coerce")
        normalized["turnover"] = pd.to_numeric(normalized.get("amount"), errors="coerce")
        for column in ["open", "close", "high", "low", "pre_close", "change", "pct_chg"]:
            normalized[column] = pd.to_numeric(normalized.get(column), errors="coerce")
        normalized["name"] = normalized["ts_code"].map(self._resolve_name)
        normalized["source_api"] = source_api
        normalized = normalized.sort_values(["code", "time_key"]).reset_index(drop=True)
        for column in self._kline_columns():
            if column not in normalized.columns:
                normalized[column] = None
        return normalized[self._kline_columns()]

    def _resolve_name(self, ts_code: str) -> str:
        if ts_code in self._name_cache:
            return self._name_cache[ts_code]
        try:
            info = self.pro.stock_basic(ts_code=ts_code, fields="ts_code,name")
        except Exception:
            self._name_cache[ts_code] = ""
            return ""
        if info is None or info.empty:
            self._name_cache[ts_code] = ""
            return ""
        name = str(info.iloc[0].get("name", "") or "")
        self._name_cache[ts_code] = name
        return name

    def _to_yyyymmdd(self, value: str) -> str:
        return pd.to_datetime(value).strftime("%Y%m%d")

    def _kline_columns(self) -> list[str]:
        return [
            "code",
            "name",
            "time_key",
            "open",
            "close",
            "high",
            "low",
            "pre_close",
            "change",
            "pct_chg",
            "volume",
            "turnover",
            "source_api",
        ]
