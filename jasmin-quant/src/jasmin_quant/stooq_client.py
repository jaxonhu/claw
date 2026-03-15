from __future__ import annotations

import csv
from dataclasses import dataclass
from io import StringIO
from urllib.request import urlopen


@dataclass
class StooqQuote:
    symbol: str
    date: str
    time: str
    open_price: float
    high_price: float
    low_price: float
    close_price: float
    volume: float


class StooqClient:
    BASE_URL = "https://stooq.com/q/l/"

    def get_us_quote(self, symbol: str) -> StooqQuote:
        stooq_symbol = f"{symbol.lower()}.us"
        url = f"{self.BASE_URL}?s={stooq_symbol}&i=5"
        with urlopen(url, timeout=20) as resp:
            text = resp.read().decode("utf-8").strip()

        row = next(csv.reader(StringIO(text)))
        return StooqQuote(
            symbol=row[0],
            date=row[1],
            time=row[2],
            open_price=float(row[3]),
            high_price=float(row[4]),
            low_price=float(row[5]),
            close_price=float(row[6]),
            volume=float(row[7]),
        )
