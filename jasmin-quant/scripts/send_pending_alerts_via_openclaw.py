#!/usr/bin/env python3
from __future__ import annotations

import subprocess
from datetime import datetime
from pathlib import Path

ROOT = Path("/Users/nino/claw/jasmin-quant")
LOG = ROOT / "data/alerts/cron.log"

WATCH_CMD = [
    "/usr/bin/python3",
    "-m",
    "src.jasmin_quant.cli",
    "watch-dispatch-once",
    "--notes",
    "--open-markets-only",
]

SEND_CMD_PREFIX = [
    "openclaw",
    "message",
    "send",
    "--channel",
    "telegram",
    "--target",
    "7173642510",
]


def log(text: str) -> None:
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as fh:
        fh.write(f"[{ts}] {text}\n")


def main() -> int:
    proc = subprocess.run(
        WATCH_CMD,
        cwd=ROOT,
        capture_output=True,
        text=True,
    )

    output = (proc.stdout or "").strip()
    err = (proc.stderr or "").strip()

    if output:
        log(output)
    if err:
        log(err)

    # 监控异常时不外发，避免把 traceback 或临时数据问题直接推给用户
    if proc.returncode != 0:
        log(f"watcher exited with code {proc.returncode}; skip Telegram send")
        return 0

    if not output or output == "NO_ALERTS":
        return 0

    send = subprocess.run(
        SEND_CMD_PREFIX + ["--message", output],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )

    send_out = (send.stdout or "").strip()
    send_err = (send.stderr or "").strip()

    if send_out:
        log(send_out)
    if send_err:
        log(send_err)

    return 0 if send.returncode == 0 else send.returncode


if __name__ == "__main__":
    raise SystemExit(main())
