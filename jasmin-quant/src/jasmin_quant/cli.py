from __future__ import annotations

import argparse

from .api import JasminQuantAPI
from .config import DEFAULT_AUTYPE, DEFAULT_KLINE_NUM, DEFAULT_KTYPE, DEFAULT_PROVIDER
from .moomoo_client import MoomooClientError
from .services import LocalFirstMarketDataService
from .storage import CsvStorage
from .market_hours import SUPPORTED_MARKETS, describe_market_sessions, get_market_status
from .notes_watchlist import DEFAULT_NOTES_FOLDER, DEFAULT_NOTES_TITLE, render_watchlist_preview
from .tushare_client import TushareClientError
from .watcher import WatcherService


def _add_provider_arg(parser):
    parser.add_argument(
        "--provider",
        choices=["auto", "moomoo", "tushare"],
        default=DEFAULT_PROVIDER,
        help="Data provider to use. auto routes SH./SZ. quote + K_DAY requests to Tushare, while HK/US and intraday flows stay on Moomoo.",
    )


def _add_fetch_quote(subparsers):
    parser = subparsers.add_parser("fetch-quote", help="Fetch one stock quote and save to CSV")
    parser.add_argument("--code", required=True, help="Stock code, e.g. HK.00700 / US.AAPL / SH.600519")
    _add_provider_arg(parser)
    parser.set_defaults(func=handle_fetch_quote)


def _add_fetch_kline(subparsers):
    parser = subparsers.add_parser("fetch-kline", help="Fetch kline data and save to CSV")
    parser.add_argument("--code", required=True, help="Stock code, e.g. HK.00700 / US.AAPL / SH.600519")
    parser.add_argument("--ktype", default=DEFAULT_KTYPE, help="K type, default K_5M. e.g. K_5M / K_DAY / K_60M")
    parser.add_argument("--autype", default=DEFAULT_AUTYPE, help="Adjust type, e.g. QFQ / HFQ / NONE")
    parser.add_argument("--num", type=int, default=DEFAULT_KLINE_NUM, help="Number of klines to fetch")
    _add_provider_arg(parser)
    parser.set_defaults(func=handle_fetch_kline)


def _add_read_local(subparsers):
    parser = subparsers.add_parser("read-local", help="Read local CSV")
    parser.add_argument("--kind", choices=["quote", "kline"], required=True)
    parser.add_argument("--code", required=True)
    parser.add_argument("--ktype", default=DEFAULT_KTYPE)
    parser.add_argument("--tail", type=int, default=5, help="Show last N rows")
    parser.set_defaults(func=handle_read_local)


def _add_read_bar(subparsers):
    parser = subparsers.add_parser("read-bar", help="Read one 5-minute bar by date + bar_index_5m + code (local-first)")
    parser.add_argument("--code", required=True)
    parser.add_argument("--date", required=True, help="Bar date, e.g. 2026-03-13")
    parser.add_argument("--bar-index", type=int, required=True, help="5-minute slot index from market open")
    parser.add_argument("--ktype", default=DEFAULT_KTYPE)
    parser.add_argument("--autype", default=DEFAULT_AUTYPE)
    _add_provider_arg(parser)
    parser.set_defaults(func=handle_read_bar)


def _add_sync_history(subparsers):
    parser = subparsers.add_parser("sync-history", help="Fetch historical kline data into local CSV")
    parser.add_argument("--code", required=True)
    parser.add_argument("--start", required=True, help="Start date, e.g. 2026-03-01")
    parser.add_argument("--end", required=True, help="End date, e.g. 2026-03-13")
    parser.add_argument("--ktype", default=DEFAULT_KTYPE)
    parser.add_argument("--autype", default=DEFAULT_AUTYPE)
    _add_provider_arg(parser)
    parser.set_defaults(func=handle_sync_history)


def _add_read_day(subparsers):
    parser = subparsers.add_parser("read-day", help="Read all bars for one day (local-first)")
    parser.add_argument("--code", required=True)
    parser.add_argument("--date", required=True)
    parser.add_argument("--ktype", default=DEFAULT_KTYPE)
    parser.add_argument("--autype", default=DEFAULT_AUTYPE)
    _add_provider_arg(parser)
    parser.set_defaults(func=handle_read_day)


def _add_analyze_day(subparsers):
    parser = subparsers.add_parser("analyze-day", help="Analyze one day's 5-minute bars")
    parser.add_argument("--code", required=True)
    parser.add_argument("--date", required=True)
    parser.add_argument("--ktype", default=DEFAULT_KTYPE)
    parser.add_argument("--autype", default=DEFAULT_AUTYPE)
    _add_provider_arg(parser)
    parser.set_defaults(func=handle_analyze_day)


def _add_analyze_window(subparsers):
    parser = subparsers.add_parser("analyze-window", help="Analyze multi-day trend window")
    parser.add_argument("--code", required=True)
    parser.add_argument("--start", required=True)
    parser.add_argument("--end", required=True)
    parser.add_argument("--ktype", default=DEFAULT_KTYPE)
    parser.add_argument("--autype", default=DEFAULT_AUTYPE)
    _add_provider_arg(parser)
    parser.set_defaults(func=handle_analyze_window)


def _add_briefing(subparsers):
    parser = subparsers.add_parser("briefing", help="Build a unified trading briefing")
    parser.add_argument("--code", required=True)
    parser.add_argument("--focus-date", required=True)
    parser.add_argument("--start", required=True)
    parser.add_argument("--end", required=True)
    parser.add_argument("--ktype", default=DEFAULT_KTYPE)
    parser.add_argument("--autype", default=DEFAULT_AUTYPE)
    _add_provider_arg(parser)
    parser.set_defaults(func=handle_briefing)


def _add_watch_source_args(parser):
    source_group = parser.add_mutually_exclusive_group(required=False)
    source_group.add_argument("--config", help="Path to watchlist JSON config")
    source_group.add_argument("--notes", action="store_true", help="Read watch items from Apple Notes")
    parser.add_argument("--notes-folder", default=DEFAULT_NOTES_FOLDER, help=f"Apple Notes folder, default {DEFAULT_NOTES_FOLDER}")
    parser.add_argument("--notes-title", default=DEFAULT_NOTES_TITLE, help=f"Apple Notes note title, default {DEFAULT_NOTES_TITLE}")


def _add_market_filter_args(parser):
    parser.add_argument(
        "--market",
        dest="markets",
        action="append",
        choices=SUPPORTED_MARKETS,
        help="Restrict watcher to one or more markets by code prefix: CN / HK / US",
    )
    parser.add_argument(
        "--open-markets-only",
        action="store_true",
        help="Only evaluate watch items whose market is currently open in Asia/Singapore time",
    )


def _add_watch_once(subparsers):
    parser = subparsers.add_parser("watch-once", help="Evaluate watcher rules once from JSON config or Apple Notes")
    _add_watch_source_args(parser)
    _add_market_filter_args(parser)
    parser.add_argument("--date", help="Trading date to evaluate, e.g. 2026-03-13; default today in Asia/Singapore")
    parser.add_argument("--ktype", default=DEFAULT_KTYPE)
    parser.add_argument("--autype", default=DEFAULT_AUTYPE)
    parser.add_argument("--allow-duplicate", action="store_true")
    parser.set_defaults(func=handle_watch_once)


def _add_watch_dispatch_once(subparsers):
    parser = subparsers.add_parser("watch-dispatch-once", help="Run watcher once and flush pending Telegram-ready alerts")
    _add_watch_source_args(parser)
    _add_market_filter_args(parser)
    parser.add_argument("--date", help="Trading date to evaluate; default today in Asia/Singapore")
    parser.add_argument("--ktype", default=DEFAULT_KTYPE)
    parser.add_argument("--autype", default=DEFAULT_AUTYPE)
    parser.add_argument("--allow-duplicate", action="store_true")
    parser.add_argument("--max-items", type=int, default=5)
    parser.set_defaults(func=handle_watch_dispatch_once)


def _add_notes_preview(subparsers):
    parser = subparsers.add_parser("notes-preview", help="Preview parsed watch items from Apple Notes")
    parser.add_argument("--notes-folder", default=DEFAULT_NOTES_FOLDER, help=f"Apple Notes folder, default {DEFAULT_NOTES_FOLDER}")
    parser.add_argument("--notes-title", default=DEFAULT_NOTES_TITLE, help=f"Apple Notes note title, default {DEFAULT_NOTES_TITLE}")
    _add_market_filter_args(parser)
    parser.set_defaults(func=handle_notes_preview)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="jasmin-quant", description="Local-first market data collector with Moomoo + Tushare support")
    subparsers = parser.add_subparsers(dest="command", required=True)
    _add_fetch_quote(subparsers)
    _add_fetch_kline(subparsers)
    _add_read_local(subparsers)
    _add_read_bar(subparsers)
    _add_sync_history(subparsers)
    _add_read_day(subparsers)
    _add_analyze_day(subparsers)
    _add_analyze_window(subparsers)
    _add_briefing(subparsers)
    _add_watch_once(subparsers)
    _add_watch_dispatch_once(subparsers)
    _add_notes_preview(subparsers)
    return parser


def _render_market_status_block() -> str:
    lines = ["Market sessions (Asia/Singapore):"]
    session_map = describe_market_sessions()
    for market in SUPPORTED_MARKETS:
        status = get_market_status(market)
        state = "OPEN" if status.is_open else "CLOSED"
        session_text = ", ".join(session_map.get(market, []))
        current = f", active_session={status.active_session}" if status.active_session else ""
        lines.append(f"- {market}: {state}{current} | {session_text}")
    return "\n".join(lines)


def handle_fetch_quote(args):
    api = JasminQuantAPI()
    storage = CsvStorage()
    df = api.get_quote(args.code, provider=args.provider)
    path = storage.quote_path(args.code)
    print(f"Saved quote to: {path}")
    print(df.to_string(index=False))


def handle_fetch_kline(args):
    api = JasminQuantAPI()
    storage = CsvStorage()
    df = api.get_recent_5m_bars(
        args.code,
        num=args.num,
        ktype=args.ktype,
        autype=args.autype,
        provider=args.provider,
    )
    path = storage.kline_path(args.code, args.ktype)
    print(f"Saved kline to: {path}")
    print(df.tail(min(5, len(df))).to_string(index=False))


def handle_read_local(args):
    storage = CsvStorage()
    df = storage.read_local(kind=args.kind, code=args.code, ktype=args.ktype)
    if args.kind == "kline":
        print(df.tail(args.tail).to_string())
    else:
        print(df.tail(args.tail).to_string(index=False))


def handle_read_bar(args):
    service = LocalFirstMarketDataService()
    row = service.get_or_fetch_bar(
        code=args.code,
        bar_date=args.date,
        bar_index_5m=args.bar_index,
        ktype=args.ktype,
        autype=args.autype,
        provider=args.provider,
    )
    if hasattr(row, "to_frame"):
        print(row.to_frame().T.to_string(index=False))
    else:
        print(row)


def handle_sync_history(args):
    service = LocalFirstMarketDataService()
    df = service.sync_history(
        code=args.code,
        start=args.start,
        end=args.end,
        ktype=args.ktype,
        autype=args.autype,
        provider=args.provider,
    )
    print(f"Synced {len(df)} rows into local CSV for {args.code} [{args.start} -> {args.end}]")
    print(df.tail(min(5, len(df))).to_string(index=False))


def handle_read_day(args):
    service = LocalFirstMarketDataService()
    df = service.get_or_fetch_day(
        code=args.code,
        bar_date=args.date,
        ktype=args.ktype,
        autype=args.autype,
        provider=args.provider,
    )
    print(df.to_string())


def handle_analyze_day(args):
    api = JasminQuantAPI()
    result = api.analyze_day(code=args.code, bar_date=args.date, ktype=args.ktype, autype=args.autype, provider=args.provider)
    print(result.report)


def handle_analyze_window(args):
    api = JasminQuantAPI()
    result = api.analyze_window(
        code=args.code,
        start=args.start,
        end=args.end,
        ktype=args.ktype,
        autype=args.autype,
        provider=args.provider,
    )
    print(result.report)


def handle_briefing(args):
    api = JasminQuantAPI()
    result = api.build_trading_briefing(
        code=args.code,
        focus_date=args.focus_date,
        start=args.start,
        end=args.end,
        ktype=args.ktype,
        autype=args.autype,
        provider=args.provider,
    )
    print(result.report)


def _resolve_watch_source_args(args) -> dict:
    if getattr(args, "config", None):
        base = {"config_path": args.config, "notes_folder": None, "notes_title": None}
    else:
        base = {
            "config_path": None,
            "notes_folder": getattr(args, "notes_folder", DEFAULT_NOTES_FOLDER),
            "notes_title": getattr(args, "notes_title", DEFAULT_NOTES_TITLE),
        }
    base["markets"] = getattr(args, "markets", None)
    base["open_markets_only"] = getattr(args, "open_markets_only", False)
    return base


def handle_watch_once(args):
    watcher = WatcherService()
    source_kwargs = _resolve_watch_source_args(args)
    events = watcher.watch_once(
        bar_date=args.date,
        ktype=args.ktype,
        autype=args.autype,
        allow_duplicate=args.allow_duplicate,
        **source_kwargs,
    )
    if not events:
        print("No alerts triggered.")
        return
    for idx, event in enumerate(events, start=1):
        if idx > 1:
            print("\n" + "-" * 60 + "\n")
        print(event.telegram_text)


def handle_watch_dispatch_once(args):
    watcher = WatcherService()
    source_kwargs = _resolve_watch_source_args(args)
    message = watcher.watch_dispatch_once(
        bar_date=args.date,
        ktype=args.ktype,
        autype=args.autype,
        allow_duplicate=args.allow_duplicate,
        max_items=args.max_items,
        **source_kwargs,
    )
    print(message if message else "NO_ALERTS")


def handle_notes_preview(args):
    watcher = WatcherService()
    config = watcher.load_watch_source(
        config_path=None,
        notes_folder=args.notes_folder,
        notes_title=args.notes_title,
        markets=getattr(args, "markets", None),
        open_markets_only=getattr(args, "open_markets_only", False),
    )
    print(_render_market_status_block())
    print()
    print(render_watchlist_preview(config))


def main():
    parser = build_parser()
    args = parser.parse_args()
    try:
        args.func(args)
    except FileNotFoundError as exc:
        print(f"ERROR: {exc}")
        raise SystemExit(1)
    except AttributeError as exc:
        print(f"ERROR: Invalid enum or parameter: {exc}")
        raise SystemExit(1)
    except (TushareClientError, MoomooClientError, ValueError) as exc:
        print(f"ERROR: {exc}")
        raise SystemExit(2)


if __name__ == "__main__":
    main()
