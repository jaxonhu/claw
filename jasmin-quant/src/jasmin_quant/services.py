from __future__ import annotations

from datetime import datetime

import pandas as pd

from .code_utils import is_cn_code
from .config import DEFAULT_AUTYPE, DEFAULT_KTYPE
from .moomoo_client import MoomooClient
from .storage import CsvStorage
from .tushare_client import TushareClient


class LocalFirstMarketDataService:
    def __init__(
        self,
        client: MoomooClient | None = None,
        storage: CsvStorage | None = None,
        tushare_client: TushareClient | None = None,
    ) -> None:
        self.client = client or MoomooClient()
        self.storage = storage or CsvStorage()
        self.tushare_client = tushare_client

    def sync_history(
        self,
        code: str,
        start: str,
        end: str,
        ktype: str = DEFAULT_KTYPE,
        autype: str = DEFAULT_AUTYPE,
        provider: str = "auto",
    ) -> pd.DataFrame:
        provider_name, client = self._resolve_client(code=code, provider=provider, ktype=ktype, operation="history")
        df = client.request_history_kline(code=code, start=start, end=end, ktype=ktype, autype=autype)
        enriched = self._enrich_fetch_metadata(df, source=f"{provider_name}_history")
        self.storage.save_kline(code, ktype, enriched)
        return enriched

    def get_or_fetch_bar(
        self,
        code: str,
        bar_date: str,
        bar_index_5m: int,
        ktype: str = DEFAULT_KTYPE,
        autype: str = DEFAULT_AUTYPE,
        provider: str = "auto",
    ) -> pd.DataFrame:
        try:
            return self.storage.get_kline_bar(code=code, bar_date=bar_date, bar_index_5m=bar_index_5m, ktype=ktype)
        except (FileNotFoundError, KeyError):
            self.sync_history(code=code, start=bar_date, end=bar_date, ktype=ktype, autype=autype, provider=provider)
            return self.storage.get_kline_bar(code=code, bar_date=bar_date, bar_index_5m=bar_index_5m, ktype=ktype)

    def get_or_fetch_day(
        self,
        code: str,
        bar_date: str,
        ktype: str = DEFAULT_KTYPE,
        autype: str = DEFAULT_AUTYPE,
        provider: str = "auto",
    ) -> pd.DataFrame:
        try:
            df = self.storage.read_local(kind="kline", code=code, ktype=ktype, indexed=True)
            return df.loc[bar_date]
        except (FileNotFoundError, KeyError):
            self.sync_history(code=code, start=bar_date, end=bar_date, ktype=ktype, autype=autype, provider=provider)
            df = self.storage.read_local(kind="kline", code=code, ktype=ktype, indexed=True)
            return df.loc[bar_date]

    def get_or_fetch_range(
        self,
        code: str,
        start: str,
        end: str,
        ktype: str = DEFAULT_KTYPE,
        autype: str = DEFAULT_AUTYPE,
        provider: str = "auto",
    ) -> pd.DataFrame:
        self.sync_history(code=code, start=start, end=end, ktype=ktype, autype=autype, provider=provider)
        df = self.storage.read_local(kind="kline", code=code, ktype=ktype, indexed=True)
        date_index = df.index.get_level_values("bar_date")
        mask = (date_index >= start) & (date_index <= end)
        return df[mask]

    def get_quote(
        self,
        code: str,
        save: bool = True,
        provider: str = "auto",
    ) -> pd.DataFrame:
        provider_name, client = self._resolve_client(code=code, provider=provider, ktype="QUOTE", operation="quote")
        df = client.get_stock_quote(code)
        enriched = self._enrich_fetch_metadata(df, source=f"{provider_name}_quote")
        if save:
            self.storage.save_quote(code, enriched)
        return enriched

    def get_recent_kline(
        self,
        code: str,
        num: int,
        ktype: str = DEFAULT_KTYPE,
        autype: str = DEFAULT_AUTYPE,
        save: bool = True,
        provider: str = "auto",
    ) -> pd.DataFrame:
        provider_name, client = self._resolve_client(code=code, provider=provider, ktype=ktype, operation="recent")
        df = client.get_cur_kline(code=code, num=num, ktype=ktype, autype=autype)
        enriched = self._enrich_fetch_metadata(df, source=f"{provider_name}_recent_kline")
        if save:
            self.storage.save_kline(code, ktype, enriched)
        return enriched

    def _resolve_client(self, code: str, provider: str, ktype: str, operation: str):
        normalized_provider = (provider or "auto").lower()
        if normalized_provider == "moomoo":
            return "moomoo", self.client
        if normalized_provider == "tushare":
            return "tushare", self._get_tushare_client()
        if normalized_provider != "auto":
            raise ValueError(f"Unsupported provider: {provider}. Supported values: auto / moomoo / tushare")

        if is_cn_code(code) and (operation == "quote" or ktype == "K_DAY"):
            return "tushare", self._get_tushare_client()
        return "moomoo", self.client

    def _get_tushare_client(self) -> TushareClient:
        if self.tushare_client is None:
            self.tushare_client = TushareClient()
        return self.tushare_client

    def _enrich_fetch_metadata(self, df: pd.DataFrame, source: str) -> pd.DataFrame:
        enriched = df.copy()
        enriched["fetched_at"] = datetime.now().isoformat(timespec="seconds")
        enriched["source"] = source
        return enriched
