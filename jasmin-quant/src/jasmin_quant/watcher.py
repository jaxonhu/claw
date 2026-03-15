from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pandas as pd

from .api import JasminQuantAPI
from .config import DATA_DIR, DEFAULT_AUTYPE, DEFAULT_KTYPE
from .market_hours import active_markets, annotate_watches_with_market, filter_watches_for_markets
from .notes_watchlist import AppleNotesWatchlistSource


@dataclass
class AlertEvent:
    code: str
    stock_name: str
    bar_date: str
    bar_time: str
    bar_index_5m: int
    rule_type: str
    rule_name: str
    message: str
    telegram_text: str
    event_key: str
    created_at: str

    def to_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


class AlertStore:
    def __init__(self, path: Path | None = None, dispatched_path: Path | None = None) -> None:
        self.path = path or (DATA_DIR / "alerts" / "events.jsonl")
        self.dispatched_path = dispatched_path or (DATA_DIR / "alerts" / "dispatched.jsonl")
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def seen(self, event_key: str) -> bool:
        if not self.path.exists():
            return False
        with self.path.open("r", encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                try:
                    payload = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if payload.get("event_key") == event_key:
                    return True
        return False

    def append(self, event: AlertEvent) -> None:
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(event.to_dict(), ensure_ascii=False) + "\n")

    def sent(self, event_key: str) -> bool:
        if not self.dispatched_path.exists():
            return False
        with self.dispatched_path.open("r", encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                try:
                    payload = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if payload.get("event_key") == event_key:
                    return True
        return False

    def mark_sent(self, event: AlertEvent) -> None:
        with self.dispatched_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(event.to_dict(), ensure_ascii=False) + "\n")

    def pending(self, max_items: int = 10) -> list[AlertEvent]:
        events: list[AlertEvent] = []
        if not self.path.exists():
            return events
        with self.path.open("r", encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                try:
                    payload = json.loads(line)
                except json.JSONDecodeError:
                    continue
                event_key = payload.get("event_key")
                if not event_key or self.sent(event_key):
                    continue
                events.append(AlertEvent(**payload))
                if len(events) >= max_items:
                    break
        return events


class WatcherService:
    def __init__(self, api: JasminQuantAPI | None = None, store: AlertStore | None = None) -> None:
        self.api = api or JasminQuantAPI()
        self.store = store or AlertStore()
        self.notes_source = AppleNotesWatchlistSource()

    def load_config(self, path: str | Path) -> dict[str, Any]:
        with Path(path).open("r", encoding="utf-8") as fh:
            return json.load(fh)

    def load_watch_source(
        self,
        config_path: str | Path | None = None,
        notes_folder: str | None = None,
        notes_title: str | None = None,
        markets: list[str] | None = None,
        open_markets_only: bool = False,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        if config_path:
            config = self.load_config(config_path)
        elif notes_folder and notes_title:
            config = self.notes_source.load_watchlist(folder=notes_folder, title=notes_title)
        else:
            raise ValueError("Either config_path or both notes_folder and notes_title are required")

        requested_markets = [market.upper() for market in (markets or [])]
        effective_markets = requested_markets
        if open_markets_only:
            open_now = set(active_markets(now=now))
            effective_markets = [market for market in requested_markets if market in open_now] if requested_markets else sorted(open_now)

        watches = annotate_watches_with_market(config.get("watches", []))
        if effective_markets:
            watches = filter_watches_for_markets(watches=watches, markets=effective_markets)

        enriched = dict(config)
        enriched["watches"] = watches
        enriched["market_filter"] = {
            "open_markets_only": open_markets_only,
            "markets": effective_markets,
        }
        return enriched

    def watch_once(
        self,
        config_path: str | Path | None = None,
        bar_date: str | None = None,
        ktype: str = DEFAULT_KTYPE,
        autype: str = DEFAULT_AUTYPE,
        allow_duplicate: bool = False,
        notes_folder: str | None = None,
        notes_title: str | None = None,
        markets: list[str] | None = None,
        open_markets_only: bool = False,
        now: datetime | None = None,
    ) -> list[AlertEvent]:
        bar_date = bar_date or self._today_sgt()
        config = self.load_watch_source(
            config_path=config_path,
            notes_folder=notes_folder,
            notes_title=notes_title,
            markets=markets,
            open_markets_only=open_markets_only,
            now=now,
        )
        events: list[AlertEvent] = []
        for watch in config.get("watches", []):
            events.extend(
                self.evaluate_code(
                    code=watch["code"],
                    bar_date=bar_date,
                    rules=watch.get("rules", []),
                    ktype=ktype,
                    autype=autype,
                    allow_duplicate=allow_duplicate,
                )
            )
        return events

    def watch_dispatch_once(
        self,
        config_path: str | Path | None = None,
        bar_date: str | None = None,
        ktype: str = DEFAULT_KTYPE,
        autype: str = DEFAULT_AUTYPE,
        allow_duplicate: bool = False,
        max_items: int = 5,
        notes_folder: str | None = None,
        notes_title: str | None = None,
        markets: list[str] | None = None,
        open_markets_only: bool = False,
        now: datetime | None = None,
    ) -> str | None:
        self.watch_once(
            config_path=config_path,
            bar_date=bar_date,
            ktype=ktype,
            autype=autype,
            allow_duplicate=allow_duplicate,
            notes_folder=notes_folder,
            notes_title=notes_title,
            markets=markets,
            open_markets_only=open_markets_only,
            now=now,
        )
        return self.dispatch_pending(max_items=max_items)

    def dispatch_pending(self, max_items: int = 5) -> str | None:
        events = self.store.pending(max_items=max_items)
        if not events:
            return None
        chunks: list[str] = []
        for event in events:
            chunks.append(event.telegram_text)
            self.store.mark_sent(event)
        return "\n\n------------------------------\n\n".join(chunks)

    def evaluate_code(
        self,
        code: str,
        bar_date: str,
        rules: list[dict[str, Any]],
        ktype: str = DEFAULT_KTYPE,
        autype: str = DEFAULT_AUTYPE,
        allow_duplicate: bool = False,
    ) -> list[AlertEvent]:
        if bar_date == self._today_sgt():
            try:
                self.api.get_recent_5m_bars(code=code, ktype=ktype, autype=autype, save=True)
            except Exception:
                pass

        day_result = self.api.analyze_day(code=code, bar_date=bar_date, ktype=ktype, autype=autype)
        bars = self.api.get_day_bars(code=code, bar_date=bar_date, ktype=ktype, autype=autype).reset_index()
        latest = bars.iloc[-1]
        prev = bars.iloc[-2] if len(bars) >= 2 else latest
        latest_close = float(latest["close"])
        latest_high = float(latest["high"])
        latest_low = float(latest["low"])
        latest_time = str(latest["bar_time"])
        latest_index = int(latest["bar_index_5m"])
        stock_name = str(latest.get("name", code))

        events: list[AlertEvent] = []
        for rule in rules:
            event = self._evaluate_rule(
                code=code,
                stock_name=stock_name,
                bar_date=bar_date,
                bars=bars,
                prev=prev,
                latest_close=latest_close,
                latest_high=latest_high,
                latest_low=latest_low,
                latest_time=latest_time,
                latest_index=latest_index,
                day_result=day_result,
                rule=rule,
            )
            if event is None:
                continue
            if not allow_duplicate and self.store.seen(event.event_key):
                continue
            self.store.append(event)
            events.append(event)
        return events

    def _evaluate_rule(
        self,
        code: str,
        stock_name: str,
        bar_date: str,
        bars: pd.DataFrame,
        prev: pd.Series,
        latest_close: float,
        latest_high: float,
        latest_low: float,
        latest_time: str,
        latest_index: int,
        day_result,
        rule: dict[str, Any],
    ) -> AlertEvent | None:
        rule_type = str(rule["type"])
        rule_name = str(rule.get("name") or rule_type)
        value = rule.get("value")
        message: str | None = None

        if rule_type == "notes_text_unmapped":
            return None
        if rule_type == "price_above" and value is not None and latest_close >= float(value):
            message = f"{stock_name}({code}) 最新 5m 收盘价 {latest_close:.2f} 已上破 {float(value):.2f}"
        elif rule_type == "price_below" and value is not None and latest_close <= float(value):
            message = f"{stock_name}({code}) 最新 5m 收盘价 {latest_close:.2f} 已跌破 {float(value):.2f}"
        elif rule_type == "break_opening_range_high" and day_result.opening_range_high is not None and latest_close > day_result.opening_range_high:
            message = f"{stock_name}({code}) 最新 5m 收盘价 {latest_close:.2f} 已站上首 30 分钟高点 {day_result.opening_range_high:.2f}"
        elif rule_type == "break_opening_range_low" and day_result.opening_range_low is not None and latest_close < day_result.opening_range_low:
            message = f"{stock_name}({code}) 最新 5m 收盘价 {latest_close:.2f} 已跌破首 30 分钟低点 {day_result.opening_range_low:.2f}"
        elif rule_type == "vwap_reclaim" and day_result.vwap is not None and float(prev["close"]) <= day_result.vwap < latest_close:
            message = f"{stock_name}({code}) 最新 5m 出现 VWAP reclaim，最新收盘 {latest_close:.2f}，VWAP {day_result.vwap:.2f}"
        elif rule_type == "vwap_breakdown" and day_result.vwap is not None and float(prev["close"]) >= day_result.vwap > latest_close:
            message = f"{stock_name}({code}) 最新 5m 出现 VWAP breakdown，最新收盘 {latest_close:.2f}，VWAP {day_result.vwap:.2f}"
        elif rule_type == "close_near_day_high" and day_result.close_position is not None and day_result.close_position >= float(rule.get("threshold", 0.8)):
            message = f"{stock_name}({code}) 收盘接近日高，close_position={day_result.close_position:.2%}"
        elif rule_type == "close_near_day_low" and day_result.close_position is not None and day_result.close_position <= float(rule.get("threshold", 0.2)):
            message = f"{stock_name}({code}) 收盘接近日低，close_position={day_result.close_position:.2%}"
        elif rule_type == "livermore_bias_is" and str(rule.get("value")) == str(day_result.livermore_bias):
            message = f"{stock_name}({code}) 当天 Livermore 判断命中：{day_result.livermore_bias}"
        elif rule_type == "actionable_signal_contains":
            needle = str(rule.get("value", ""))
            hit = next((sig for sig in day_result.actionable_signals if needle in sig), None)
            if hit:
                message = f"{stock_name}({code}) 盘中信号命中：{hit}"
        elif rule_type == "intraday_w_bottom_breakout":
            setup = self._detect_intraday_w_bottom_breakout(bars=bars, rule=rule)
            if setup is not None:
                message = (
                    f"{stock_name}({code}) 5m W 底突破：第一低点 {setup['first_low']:.2f}，"
                    f"第二低点 {setup['second_low']:.2f}，颈线 {setup['neckline']:.2f}，"
                    f"最新收盘 {setup['latest_close']:.2f}"
                )
        elif rule_type == "intraday_w_bottom_volume_breakout":
            setup = self._detect_intraday_w_bottom_volume_breakout(bars=bars, rule=rule)
            if setup is not None:
                message = (
                    f"{stock_name}({code}) 5m W 底放量突破：第二低点 {setup['second_low']:.2f}，"
                    f"颈线 {setup['neckline']:.2f}，最新收盘 {setup['latest_close']:.2f}，"
                    f"触发量 {setup['trigger_volume']:.0f} > 前 {setup['volume_avg_bars']} 根均量 {setup['avg_volume']:.0f}"
                )

        if message is None:
            return None

        rule_signature = self._rule_signature(rule)
        event_key = f"{code}|{bar_date}|{latest_index}|{rule_type}|{rule_signature}"
        telegram_text = self._format_telegram_text(
            code=code,
            stock_name=stock_name,
            bar_date=bar_date,
            bar_time=latest_time,
            rule_name=rule_name,
            message=message,
            day_result=day_result,
        )
        return AlertEvent(
            code=code,
            stock_name=stock_name,
            bar_date=bar_date,
            bar_time=latest_time,
            bar_index_5m=latest_index,
            rule_type=rule_type,
            rule_name=rule_name,
            message=message,
            telegram_text=telegram_text,
            event_key=event_key,
            created_at=datetime.now().isoformat(timespec="seconds"),
        )

    def _detect_intraday_w_bottom_breakout(self, bars: pd.DataFrame, rule: dict[str, Any]) -> dict[str, float | int] | None:
        if len(bars) < 7:
            return None

        low_tolerance_pct = float(rule.get("low_tolerance_pct", 0.004))
        min_bounce_pct = float(rule.get("min_bounce_pct", 0.003))
        min_separation_bars = int(rule.get("min_separation_bars", 2))
        max_span_bars = int(rule.get("max_span_bars", 24))
        breakout_buffer_pct = float(rule.get("breakout_buffer_pct", 0.0))

        latest = bars.iloc[-1]
        prev = bars.iloc[-2]
        prior = bars.iloc[:-1].reset_index(drop=True)
        if len(prior) < min_separation_bars + 2:
            return None

        candidate: dict[str, float | int] | None = None
        lows = prior["low"].astype(float).tolist()

        for left in range(0, len(prior) - min_separation_bars - 1):
            first_low = lows[left]
            right_start = left + min_separation_bars
            right_end = min(len(prior), left + max_span_bars + 1)
            for right in range(right_start, right_end):
                second_low = lows[right]
                lower_bound = first_low * (1 - low_tolerance_pct)
                upper_bound = first_low * (1 + low_tolerance_pct)
                if not (lower_bound <= second_low <= upper_bound):
                    continue

                mid_slice = prior.iloc[left + 1 : right]
                if mid_slice.empty:
                    continue
                neckline = float(mid_slice["high"].max())
                if neckline < max(first_low, second_low) * (1 + min_bounce_pct):
                    continue

                breakout_level = neckline * (1 + breakout_buffer_pct)
                if float(prev["close"]) > breakout_level:
                    continue
                if float(latest["close"]) <= breakout_level:
                    continue
                if float(latest["high"]) <= neckline:
                    continue

                candidate = {
                    "first_low": float(first_low),
                    "second_low": float(second_low),
                    "neckline": float(neckline),
                    "latest_close": float(latest["close"]),
                    "first_low_bar_index": int(prior.iloc[left]["bar_index_5m"]),
                    "second_low_bar_index": int(prior.iloc[right]["bar_index_5m"]),
                }

        return candidate

    def _detect_intraday_w_bottom_volume_breakout(self, bars: pd.DataFrame, rule: dict[str, Any]) -> dict[str, float | int] | None:
        volume_avg_bars = int(rule.get("volume_avg_bars", 5))
        if volume_avg_bars < 1 or len(bars) < volume_avg_bars + 2:
            return None

        setup = self._detect_intraday_w_bottom_breakout(bars=bars, rule=rule)
        if setup is None:
            return None

        latest = bars.iloc[-1]
        prior = bars.iloc[:-1].reset_index(drop=True)
        if len(prior) < volume_avg_bars + 1:
            return None

        prev_volumes = prior["volume"].tail(volume_avg_bars)
        avg_volume = float(prev_volumes.mean()) if not prev_volumes.empty else 0.0
        trigger_volume = float(latest["volume"])
        if avg_volume <= 0 or trigger_volume <= avg_volume:
            return None

        return {
            **setup,
            "trigger_volume": trigger_volume,
            "avg_volume": avg_volume,
            "volume_avg_bars": volume_avg_bars,
        }

    def _rule_signature(self, rule: dict[str, Any]) -> str:
        normalized = {k: v for k, v in rule.items() if k != "name"}
        return json.dumps(normalized, ensure_ascii=False, sort_keys=True, separators=(",", ":"))

    def _today_sgt(self) -> str:
        return datetime.now(ZoneInfo("Asia/Singapore")).date().isoformat()

    def _format_telegram_text(self, code: str, stock_name: str, bar_date: str, bar_time: str, rule_name: str, message: str, day_result) -> str:
        return (
            f"【Jasmin Quant Alert】\n"
            f"代码：{code}\n"
            f"名称：{stock_name}\n"
            f"日期：{bar_date} {bar_time}\n"
            f"规则：{rule_name}\n"
            f"触发：{message}\n"
            f"Livermore：{day_result.livermore_bias}\n"
            f"日内结构：{day_result.structure_label}\n"
            f"做多触发：{day_result.bullish_trigger}\n"
            f"防守触发：{day_result.bearish_trigger}"
        )
