from __future__ import annotations

from contextlib import contextmanager
from typing import Iterable

import moomoo as ft
import pandas as pd

from .config import MOOMOO_HOST, MOOMOO_PORT


class MoomooClientError(RuntimeError):
    """Raised when moomoo/OpenD returns an error."""


class MoomooClient:
    def __init__(self, host: str = MOOMOO_HOST, port: int = MOOMOO_PORT) -> None:
        self.host = host
        self.port = port

    @contextmanager
    def quote_context(self):
        ctx = ft.OpenQuoteContext(host=self.host, port=self.port)
        try:
            yield ctx
        finally:
            ctx.close()

    def _subscribe_or_raise(self, ctx, codes: Iterable[str], sub_types: list) -> None:
        ret, msg = ctx.subscribe(list(codes), sub_types, subscribe_push=False, session=ft.Session.ALL)
        if ret != ft.RET_OK:
            raise MoomooClientError(str(msg))

    def get_stock_quote(self, code: str) -> pd.DataFrame:
        with self.quote_context() as ctx:
            self._subscribe_or_raise(ctx, [code], [ft.SubType.QUOTE])
            ret, data = ctx.get_stock_quote([code])
            if ret != ft.RET_OK:
                raise MoomooClientError(str(data))
            return data.copy()

    def get_cur_kline(self, code: str, num: int = 30, ktype: str = "K_DAY", autype: str = "QFQ") -> pd.DataFrame:
        sub_type = getattr(ft.SubType, ktype)
        auto_type = getattr(ft.AuType, autype)

        with self.quote_context() as ctx:
            self._subscribe_or_raise(ctx, [code], [sub_type])
            ret, data = ctx.get_cur_kline(code, num=num, ktype=sub_type, autype=auto_type)
            if ret != ft.RET_OK:
                raise MoomooClientError(str(data))
            return data.copy()

    def request_history_kline(
        self,
        code: str,
        start: str,
        end: str,
        ktype: str = "K_5M",
        autype: str = "QFQ",
        max_count: int = 1000,
        extended_time: bool = False,
    ) -> pd.DataFrame:
        kl_type = getattr(ft.KLType, ktype)
        auto_type = getattr(ft.AuType, autype)

        with self.quote_context() as ctx:
            page_req_key = None
            frames: list[pd.DataFrame] = []

            while True:
                ret, data, page_req_key = ctx.request_history_kline(
                    code,
                    start=start,
                    end=end,
                    ktype=kl_type,
                    autype=auto_type,
                    max_count=max_count,
                    page_req_key=page_req_key,
                    extended_time=extended_time,
                )
                if ret != ft.RET_OK:
                    raise MoomooClientError(str(data))
                frames.append(data.copy())
                if page_req_key is None:
                    break

            if not frames:
                return pd.DataFrame()
            return pd.concat(frames, ignore_index=True)
