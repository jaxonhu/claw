from __future__ import annotations

import pandas as pd

from .analysis import IntradayAnalyzer, IntradayAnalysisResult, MultiDayTrendAnalyzer, MultiDayTrendResult
from .briefing import TradingBriefingBuilder, TradingBriefingResult
from .config import DEFAULT_AUTYPE, DEFAULT_KLINE_NUM, DEFAULT_KTYPE
from .moomoo_client import MoomooClient
from .services import LocalFirstMarketDataService
from .storage import CsvStorage
from .tushare_client import TushareClient


class JasminQuantAPI:
    """High-level Python API for local-first market data access."""

    def __init__(
        self,
        client: MoomooClient | None = None,
        storage: CsvStorage | None = None,
        service: LocalFirstMarketDataService | None = None,
        tushare_client: TushareClient | None = None,
    ) -> None:
        self.client = client or MoomooClient()
        self.storage = storage or CsvStorage()
        self.tushare_client = tushare_client
        self.service = service or LocalFirstMarketDataService(
            client=self.client,
            storage=self.storage,
            tushare_client=self.tushare_client,
        )
        self.analyzer = IntradayAnalyzer()
        self.window_analyzer = MultiDayTrendAnalyzer()
        self.briefing_builder = TradingBriefingBuilder()

    def get_quote(self, code: str, save: bool = True, provider: str = "auto") -> pd.DataFrame:
        return self.service.get_quote(code=code, save=save, provider=provider)

    def get_recent_5m_bars(
        self,
        code: str,
        num: int = DEFAULT_KLINE_NUM,
        autype: str = DEFAULT_AUTYPE,
        save: bool = True,
        ktype: str = DEFAULT_KTYPE,
        provider: str = "auto",
    ) -> pd.DataFrame:
        return self.service.get_recent_kline(
            code=code,
            num=num,
            ktype=ktype,
            autype=autype,
            save=save,
            provider=provider,
        )

    def sync_history(
        self,
        code: str,
        start: str,
        end: str,
        ktype: str = DEFAULT_KTYPE,
        autype: str = DEFAULT_AUTYPE,
        provider: str = "auto",
    ) -> pd.DataFrame:
        return self.service.sync_history(code=code, start=start, end=end, ktype=ktype, autype=autype, provider=provider)

    def load_local_bars(self, code: str, ktype: str = DEFAULT_KTYPE, indexed: bool = True) -> pd.DataFrame:
        return self.storage.read_local(kind="kline", code=code, ktype=ktype, indexed=indexed)

    def get_bar(
        self,
        code: str,
        bar_date: str,
        bar_index_5m: int,
        ktype: str = DEFAULT_KTYPE,
        autype: str = DEFAULT_AUTYPE,
        provider: str = "auto",
    ) -> pd.DataFrame:
        return self.service.get_or_fetch_bar(
            code=code,
            bar_date=bar_date,
            bar_index_5m=bar_index_5m,
            ktype=ktype,
            autype=autype,
            provider=provider,
        )

    def get_day_bars(
        self,
        code: str,
        bar_date: str,
        ktype: str = DEFAULT_KTYPE,
        autype: str = DEFAULT_AUTYPE,
        provider: str = "auto",
    ) -> pd.DataFrame:
        return self.service.get_or_fetch_day(
            code=code,
            bar_date=bar_date,
            ktype=ktype,
            autype=autype,
            provider=provider,
        )

    def get_bar_range(
        self,
        code: str,
        bar_date: str,
        start_bar_index: int,
        end_bar_index: int,
        ktype: str = DEFAULT_KTYPE,
        autype: str = DEFAULT_AUTYPE,
        provider: str = "auto",
    ) -> pd.DataFrame:
        day_df = self.get_day_bars(code=code, bar_date=bar_date, ktype=ktype, autype=autype, provider=provider)
        mask = (day_df.index.get_level_values("bar_index_5m") >= start_bar_index) & (
            day_df.index.get_level_values("bar_index_5m") <= end_bar_index
        )
        return day_df[mask]

    def analyze_day(
        self,
        code: str,
        bar_date: str,
        ktype: str = DEFAULT_KTYPE,
        autype: str = DEFAULT_AUTYPE,
        provider: str = "auto",
    ) -> IntradayAnalysisResult:
        day_df = self.get_day_bars(code=code, bar_date=bar_date, ktype=ktype, autype=autype, provider=provider)
        return self.analyzer.analyze_day(day_df)

    def get_range_bars(
        self,
        code: str,
        start: str,
        end: str,
        ktype: str = DEFAULT_KTYPE,
        autype: str = DEFAULT_AUTYPE,
        provider: str = "auto",
    ) -> pd.DataFrame:
        return self.service.get_or_fetch_range(code=code, start=start, end=end, ktype=ktype, autype=autype, provider=provider)

    def analyze_window(
        self,
        code: str,
        start: str,
        end: str,
        ktype: str = DEFAULT_KTYPE,
        autype: str = DEFAULT_AUTYPE,
        provider: str = "auto",
    ) -> MultiDayTrendResult:
        window_df = self.get_range_bars(code=code, start=start, end=end, ktype=ktype, autype=autype, provider=provider)
        return self.window_analyzer.analyze_window(window_df)

    def build_trading_briefing(
        self,
        code: str,
        focus_date: str,
        start: str,
        end: str,
        ktype: str = DEFAULT_KTYPE,
        autype: str = DEFAULT_AUTYPE,
        provider: str = "auto",
    ) -> TradingBriefingResult:
        day_result = self.analyze_day(code=code, bar_date=focus_date, ktype=ktype, autype=autype, provider=provider)
        window_result = self.analyze_window(code=code, start=start, end=end, ktype=ktype, autype=autype, provider=provider)
        return self.briefing_builder.build(day_result=day_result, window_result=window_result)
