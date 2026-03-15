from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time
from typing import Any, Iterable
from zoneinfo import ZoneInfo

SGT = ZoneInfo("Asia/Singapore")
NEW_YORK = ZoneInfo("America/New_York")

MARKET_CN = "CN"
MARKET_HK = "HK"
MARKET_US = "US"
SUPPORTED_MARKETS = (MARKET_CN, MARKET_HK, MARKET_US)


@dataclass(frozen=True)
class SessionWindow:
    label: str
    start: time
    end: time

    def contains(self, current: time) -> bool:
        return self.start <= current < self.end


FIXED_SGT_SESSIONS: dict[str, tuple[SessionWindow, ...]] = {
    MARKET_CN: (
        SessionWindow(label="morning", start=time(9, 30), end=time(11, 30)),
        SessionWindow(label="afternoon", start=time(13, 0), end=time(15, 0)),
    ),
    MARKET_HK: (
        SessionWindow(label="morning", start=time(9, 30), end=time(12, 0)),
        SessionWindow(label="afternoon", start=time(13, 0), end=time(16, 0)),
    ),
}


@dataclass(frozen=True)
class MarketStatus:
    market: str
    is_open: bool
    active_session: str | None
    sessions_sgt: tuple[str, ...]
    timezone_note: str


def infer_market_from_code(code: str) -> str | None:
    normalized = (code or "").strip().upper()
    if normalized.startswith("SH.") or normalized.startswith("SZ."):
        return MARKET_CN
    if normalized.startswith("HK."):
        return MARKET_HK
    if normalized.startswith("US."):
        return MARKET_US
    return None


def get_market_status(market: str, now: datetime | None = None) -> MarketStatus:
    market = market.upper()
    current = _to_sgt(now)
    if market in FIXED_SGT_SESSIONS:
        return _fixed_market_status(market, current)
    if market == MARKET_US:
        return _us_market_status(current)
    raise ValueError(f"Unsupported market: {market}")


def is_market_open(market: str, now: datetime | None = None) -> bool:
    return get_market_status(market=market, now=now).is_open


def active_markets(now: datetime | None = None) -> list[str]:
    return [market for market in SUPPORTED_MARKETS if is_market_open(market, now=now)]


def filter_watches_for_markets(watches: Iterable[dict[str, Any]], markets: Iterable[str]) -> list[dict[str, Any]]:
    market_set = {market.upper() for market in markets}
    filtered: list[dict[str, Any]] = []
    for watch in watches:
        market = infer_market_from_code(str(watch.get("code", "")))
        if market in market_set:
            filtered.append(watch)
    return filtered


def filter_watches_for_open_markets(watches: Iterable[dict[str, Any]], now: datetime | None = None) -> list[dict[str, Any]]:
    return filter_watches_for_markets(watches=watches, markets=active_markets(now=now))


def annotate_watches_with_market(watches: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    annotated: list[dict[str, Any]] = []
    for watch in watches:
        item = dict(watch)
        item["market"] = infer_market_from_code(str(item.get("code", "")))
        annotated.append(item)
    return annotated


def describe_market_sessions() -> dict[str, list[str]]:
    return {
        MARKET_CN: ["SGT Mon-Fri 09:30-11:30", "SGT Mon-Fri 13:00-15:00"],
        MARKET_HK: ["SGT Mon-Fri 09:30-12:00", "SGT Mon-Fri 13:00-16:00"],
        MARKET_US: [
            "SGT Mon-Fri 21:30-04:00 (when New York is on daylight saving time)",
            "SGT Mon-Fri 22:30-05:00 (when New York is on standard time)",
        ],
    }


def _fixed_market_status(market: str, current: datetime) -> MarketStatus:
    weekday_open = current.weekday() < 5
    sessions = FIXED_SGT_SESSIONS[market]
    current_time = current.timetz().replace(tzinfo=None)
    active_session = None
    is_open = False
    if weekday_open:
        for session in sessions:
            if session.contains(current_time):
                active_session = session.label
                is_open = True
                break
    return MarketStatus(
        market=market,
        is_open=is_open,
        active_session=active_session,
        sessions_sgt=tuple(f"{session.start.strftime('%H:%M')}-{session.end.strftime('%H:%M')}" for session in sessions),
        timezone_note="Asia/Singapore fixed hours",
    )


def _us_market_status(current_sgt: datetime) -> MarketStatus:
    current_ny = current_sgt.astimezone(NEW_YORK)
    is_weekday = current_ny.weekday() < 5
    open_time = time(9, 30)
    close_time = time(16, 0)
    ny_time = current_ny.timetz().replace(tzinfo=None)
    is_open = is_weekday and open_time <= ny_time < close_time

    jan = datetime(current_sgt.year, 1, 15, 0, 0, tzinfo=SGT).astimezone(NEW_YORK)
    jul = datetime(current_sgt.year, 7, 15, 0, 0, tzinfo=SGT).astimezone(NEW_YORK)
    jan_offset = jan.utcoffset()
    jul_offset = jul.utcoffset()
    dst_offset = max(jan_offset, jul_offset)
    std_offset = min(jan_offset, jul_offset)

    sessions = []
    for label, offset in (("dst", dst_offset), ("standard", std_offset)):
        if offset is None:
            continue
        start_sgt, end_sgt = _convert_us_session_to_sgt(offset)
        sessions.append(
            f"{start_sgt.strftime('%H:%M')}-{end_sgt.strftime('%H:%M')} ({label})"
        )

    timezone_note = f"Dynamic from America/New_York; current NY offset {current_ny.utcoffset()}"
    return MarketStatus(
        market=MARKET_US,
        is_open=is_open,
        active_session="regular" if is_open else None,
        sessions_sgt=tuple(sessions),
        timezone_note=timezone_note,
    )


def _convert_us_session_to_sgt(ny_offset) -> tuple[time, time]:
    diff_hours = int((SGT.utcoffset(datetime.now()) - ny_offset).total_seconds() // 3600)
    start_hour = (9 + diff_hours) % 24
    start_minute = 30
    end_hour = (16 + diff_hours) % 24
    end_minute = 0
    return time(start_hour, start_minute), time(end_hour, end_minute)


def _to_sgt(now: datetime | None) -> datetime:
    if now is None:
        return datetime.now(SGT)
    if now.tzinfo is None:
        return now.replace(tzinfo=SGT)
    return now.astimezone(SGT)
