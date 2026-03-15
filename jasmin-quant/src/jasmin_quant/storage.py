from __future__ import annotations

from datetime import time
from pathlib import Path
from typing import Literal

import pandas as pd

from .config import KLINE_DIR, QUOTE_DIR

DataKind = Literal["quote", "kline"]

SESSION_WINDOWS = {
    # HK historical 5m bars from moomoo include 12:00 and typically resume at 13:05.
    "HK": [(time(9, 30), time(12, 0)), (time(13, 5), time(16, 0))],
    "US": [(time(9, 30), time(16, 0))],
    "SH": [(time(9, 30), time(11, 30)), (time(13, 0), time(15, 0))],
    "SZ": [(time(9, 30), time(11, 30)), (time(13, 0), time(15, 0))],
}


class CsvStorage:
    def quote_path(self, code: str) -> Path:
        return QUOTE_DIR / f"{code}.csv"

    def kline_path(self, code: str, ktype: str) -> Path:
        return KLINE_DIR / f"{code}_{ktype}.csv"

    def save_quote(self, code: str, df: pd.DataFrame) -> Path:
        path = self.quote_path(code)
        self._merge_and_save(path, df, dedupe_cols=["code", "data_date", "data_time"])
        return path

    def save_kline(self, code: str, ktype: str, df: pd.DataFrame) -> Path:
        path = self.kline_path(code, ktype)
        normalized_new = self._normalize_kline(df)

        if path.exists():
            old_df = pd.read_csv(path)
            normalized_old = self._normalize_kline(old_df)
            combined = pd.concat([normalized_old, normalized_new], ignore_index=True)
        else:
            combined = normalized_new.copy()

        combined = combined.drop_duplicates(subset=["code", "bar_date", "bar_index_5m"], keep="last")
        combined = combined.sort_values(by=["code", "bar_date", "bar_index_5m"]).reset_index(drop=True)
        path.parent.mkdir(parents=True, exist_ok=True)
        combined.to_csv(path, index=False)
        return path

    def read_local(self, kind: DataKind, code: str, ktype: str = "K_5M", indexed: bool = True) -> pd.DataFrame:
        path = self.quote_path(code) if kind == "quote" else self.kline_path(code, ktype)
        if not path.exists():
            raise FileNotFoundError(f"Local CSV not found: {path}")
        df = pd.read_csv(path)
        if kind == "kline":
            df = self._normalize_kline(df)
            if indexed:
                return self.index_kline(df)
        return df

    def get_kline_bar(self, code: str, bar_date: str, bar_index_5m: int, ktype: str = "K_5M") -> pd.DataFrame:
        indexed = self.read_local(kind="kline", code=code, ktype=ktype, indexed=True)
        return indexed.loc[(bar_date, bar_index_5m, code)]

    def index_kline(self, df: pd.DataFrame) -> pd.DataFrame:
        required = ["bar_date", "bar_index_5m", "code"]
        missing = [col for col in required if col not in df.columns]
        if missing:
            raise ValueError(f"Missing required kline index columns: {missing}")
        return df.sort_values(by=required).set_index(required)

    def _normalize_kline(self, df: pd.DataFrame) -> pd.DataFrame:
        normalized = df.copy()
        dt = pd.to_datetime(normalized["time_key"])
        normalized["bar_date"] = dt.dt.strftime("%Y-%m-%d")
        normalized["bar_time"] = dt.dt.strftime("%H:%M:%S")
        normalized["clock_bar_index_5m"] = ((dt.dt.hour * 60 + dt.dt.minute) // 5).astype(int)
        normalized["bar_index_5m"] = [self._session_bar_index(code, ts) for code, ts in zip(normalized["code"], dt)]
        normalized["bar_key"] = (
            normalized["code"].astype(str)
            + "|"
            + normalized["bar_date"].astype(str)
            + "|"
            + normalized["bar_index_5m"].astype(str)
        )
        return normalized

    def _session_bar_index(self, code: str, ts: pd.Timestamp) -> int:
        market = str(code).split(".")[0]
        windows = SESSION_WINDOWS.get(market)
        current_minutes = ts.hour * 60 + ts.minute

        if not windows:
            return current_minutes // 5

        offset = 0
        for start, end in windows:
            start_minutes = start.hour * 60 + start.minute
            end_minutes = end.hour * 60 + end.minute
            slots_in_session = ((end_minutes - start_minutes) // 5) + 1

            if start_minutes <= current_minutes <= end_minutes:
                return offset + ((current_minutes - start_minutes) // 5)
            offset += slots_in_session

        return current_minutes // 5

    def _merge_and_save(self, path: Path, new_df: pd.DataFrame, dedupe_cols: list[str]) -> None:
        if path.exists():
            old_df = pd.read_csv(path)
            combined = pd.concat([old_df, new_df], ignore_index=True)
        else:
            combined = new_df.copy()

        combined = combined.drop_duplicates(subset=dedupe_cols, keep="last")
        combined = combined.sort_values(by=dedupe_cols).reset_index(drop=True)
        path.parent.mkdir(parents=True, exist_ok=True)
        combined.to_csv(path, index=False)
