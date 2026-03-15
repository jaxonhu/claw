from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from typing import Any


DEFAULT_NOTES_FOLDER = "OpenClaw"
DEFAULT_NOTES_TITLE = "Trading List"


class AppleNotesError(RuntimeError):
    pass


class AppleNotesWatchlistSource:
    def read_note(self, folder: str = DEFAULT_NOTES_FOLDER, title: str = DEFAULT_NOTES_TITLE) -> str:
        script = """
        on run argv
            set folderName to item 1 of argv
            set noteTitle to item 2 of argv
            tell application "Notes"
                repeat with acc in accounts
                    try
                        set targetFolder to first folder of acc whose name is folderName
                        set targetNote to first note of targetFolder whose name is noteTitle
                        try
                            return plaintext of targetNote
                        on error
                            return body of targetNote
                        end try
                    end try
                end repeat
            end tell
            error "Note not found: " & folderName & "/" & noteTitle
        end run
        """
        result = subprocess.run(
            ["osascript", "-e", script, folder, title],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            stderr = (result.stderr or result.stdout or "").strip()
            raise AppleNotesError(stderr or f"Failed to read Apple Notes note {folder}/{title}")
        return self._normalize_note_text(result.stdout or "")

    def load_watchlist(self, folder: str = DEFAULT_NOTES_FOLDER, title: str = DEFAULT_NOTES_TITLE) -> dict[str, Any]:
        raw_text = self.read_note(folder=folder, title=title)
        watches = parse_notes_watch_items(raw_text)
        return {
            "source": {
                "type": "apple_notes",
                "folder": folder,
                "title": title,
            },
            "raw_text": raw_text,
            "watches": watches,
        }

    def _normalize_note_text(self, text: str) -> str:
        cleaned = text.replace("\r\n", "\n").replace("\r", "\n")
        cleaned = cleaned.replace("\u2028", "\n").replace("\u2029", "\n")
        cleaned = cleaned.strip()
        if "<" in cleaned and ">" in cleaned:
            cleaned = re.sub(r"<br\s*/?>", "\n", cleaned, flags=re.IGNORECASE)
            cleaned = re.sub(r"</(div|p|li|ul|ol|h[1-6])>", "\n", cleaned, flags=re.IGNORECASE)
            cleaned = re.sub(r"<[^>]+>", "", cleaned)
            cleaned = cleaned.replace("&nbsp;", " ")
            cleaned = cleaned.replace("&amp;", "&")
            cleaned = cleaned.strip()
        return cleaned


def parse_notes_watch_items(note_text: str) -> list[dict[str, Any]]:
    grouped: dict[str, dict[str, Any]] = {}
    for parsed in _extract_watch_entries(note_text):
        existing = grouped.setdefault(parsed["code"], {"code": parsed["code"], "rules": []})
        existing["rules"].extend(parsed.get("rules", []))
    return list(grouped.values())


def _normalize_line(raw_line: str) -> str:
    line = raw_line.strip().replace("\u00a0", " ")
    line = re.sub(r"^[\-\*•·\d\.)\s]+", "", line).strip()
    if not line:
        return ""
    if line.startswith("#") or line.startswith("//"):
        return ""
    return line


def _extract_watch_entries(note_text: str) -> list[dict[str, Any]]:
    lines = [_normalize_line(line) for line in note_text.splitlines()]
    lines = [line for line in lines if line]

    entries: list[dict[str, Any]] = []
    current_code: str | None = None
    current_parts: list[str] = []

    def flush_current() -> None:
        nonlocal current_code, current_parts
        if not current_code:
            return
        description = " ".join(part for part in current_parts if part).strip()
        entries.append(_build_watch_entry(current_code, description))
        current_code = None
        current_parts = []

    for line in lines:
        if _is_ignored_line(line):
            continue

        labeled_code = _extract_labeled_code(line)
        if labeled_code is not None:
            flush_current()
            current_code = labeled_code
            remainder = re.sub(r"^代码[:：]\s*[A-Z]{2}\.[A-Z0-9]+\s*", "", line).strip()
            if remainder:
                current_parts.append(remainder)
            continue

        inline = _parse_inline_watch_line(line)
        if inline is not None:
            flush_current()
            entries.append(inline)
            continue

        if current_code and any(line.startswith(prefix) for prefix in ["模式：", "模式:", "监控模式：", "监控模式:", "备注：", "备注:", "状态：", "状态:"]):
            current_parts.append(line.split("：", 1)[-1].split(":", 1)[-1].strip())
            continue

        if current_code:
            current_parts.append(line)

    flush_current()
    return entries


def _is_ignored_line(line: str) -> bool:
    lowered = line.lower()
    if line in {"Trading List", "录入格式", "Current items", "（待添加）", "(待添加)"}:
        return True
    if lowered.startswith("用于每5分钟") or lowered.startswith("代码：hk.00700 / us.aapl"):
        return True
    if lowered.startswith("监控模式：如") or lowered.startswith("阈值：如有则填写") or lowered.startswith("备注：可选"):
        return True
    return False


def _extract_labeled_code(line: str) -> str | None:
    if not (line.startswith("代码：") or line.startswith("代码:")):
        return None
    matches = re.findall(r"[A-Z]{2}\.[A-Z0-9]+", line)
    if len(matches) != 1:
        return None
    return matches[0]


def _parse_inline_watch_line(line: str) -> dict[str, Any] | None:
    match = re.match(r"^(?P<code>[A-Z]{2}\.[A-Z0-9]+)\s*(?P<rest>.*)$", line)
    if not match:
        return None
    return _build_watch_entry(match.group("code"), match.group("rest").strip() or line)


def _build_watch_entry(code: str, description: str) -> dict[str, Any]:
    lower = description.lower()
    rules: list[dict[str, Any]] = []

    w_bottom_tokens = ["w-bottom", "w bottom", "w底", "w 底", "w底部", "w 底部", "double bottom", "双底"]
    volume_tokens = ["放量", "量增", "量能放大", "volume", "vol expansion", "with volume"]

    if any(token in lower for token in w_bottom_tokens):
        base_rule: dict[str, Any] = {
            "low_tolerance_pct": 0.004,
            "min_bounce_pct": 0.003,
            "min_separation_bars": 2,
            "max_span_bars": 24,
            "source_text": description or code,
        }
        if any(token in lower for token in volume_tokens):
            rules.append(
                {
                    "type": "intraday_w_bottom_volume_breakout",
                    "name": "5m W底放量突破",
                    "volume_avg_bars": 5,
                    **base_rule,
                }
            )
        else:
            rules.append(
                {
                    "type": "intraday_w_bottom_breakout",
                    "name": "5m W底突破",
                    **base_rule,
                }
            )

    if not rules and not description:
        return {"code": code, "rules": []}

    if not rules:
        return {
            "code": code,
            "rules": [
                {
                    "type": "notes_text_unmapped",
                    "name": f"未映射备注: {description}",
                    "source_text": description or code,
                }
            ],
        }

    return {"code": code, "rules": rules}


def render_watchlist_preview(config: dict[str, Any]) -> str:
    lines: list[str] = []
    source = config.get("source") or {}
    if source:
        lines.append(
            f"Source: {source.get('type')} {source.get('folder', '')}/{source.get('title', '')}".rstrip("/")
        )
    raw_text = config.get("raw_text")
    if raw_text is not None:
        lines.append("Raw note:")
        lines.append(raw_text)
        lines.append("")
    market_filter = config.get("market_filter") or {}
    if market_filter.get("open_markets_only"):
        lines.append(f"Market filter: currently open markets only -> {market_filter.get('markets', [])}")
    elif market_filter.get("markets"):
        lines.append(f"Market filter: {market_filter.get('markets', [])}")
    lines.append("Parsed watches:")
    watches = config.get("watches", [])
    if not watches:
        lines.append("- <empty>")
        return "\n".join(lines)

    for watch in watches:
        market = watch.get("market")
        suffix = f" [{market}]" if market else ""
        lines.append(f"- {watch.get('code')}{suffix}")
        for rule in watch.get("rules", []):
            lines.append(f"  - {json.dumps(rule, ensure_ascii=False, sort_keys=True)}")
    return "\n".join(lines)
