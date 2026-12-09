# -*- coding: utf-8 -*-
"""Per-market push scheduler for the local WebUI.

At each market's morning break and daily close (close + grace), trigger:
- a stock-analysis run over that market's STOCK_LIST entries only
  (``main.py --stocks ... --no-market-review``), so the pushed dashboard
  card contains just that market's stocks, one folded panel per stock;
- that market's market review through the WebUI API, so its card contains
  just that market's recap.

Session times come from exchange-calendars, so holidays, early closes and
US daylight saving are handled automatically.
"""
import ctypes
import json
import os
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

PROJECT_ROOT = Path(__file__).resolve().parent.parent
try:
    from dotenv import dotenv_values, load_dotenv

    load_dotenv(PROJECT_ROOT / ".env")
except Exception:  # noqa: BLE001
    dotenv_values = None

sys.path.insert(0, str(PROJECT_ROOT))

LOG = PROJECT_ROOT / "logs" / "market_review_timer.log"
STATE = PROJECT_ROOT / "logs" / "market_push_state.json"
API = os.getenv("MARKET_REVIEW_API", "http://127.0.0.1:8000/api/v1/analysis/market-review")
DEFAULT_MARKETS = os.getenv("MARKET_REVIEW_TIMER_REGION", "cn,hk,us,jp")
MARKETS = [
    item.strip().lower()
    for item in os.getenv("MARKET_PUSH_MARKETS", DEFAULT_MARKETS).split(",")
    if item.strip()
]
CLOSE_GRACE_MINUTES = int(os.getenv("MARKET_PUSH_CLOSE_GRACE_MINUTES", "10"))
RETRY_ATTEMPTS = int(os.getenv("MARKET_PUSH_RETRY_ATTEMPTS", "20"))
RETRY_SECONDS = int(os.getenv("MARKET_PUSH_RETRY_SECONDS", "30"))
CATCHUP_MINUTES = int(os.getenv("MARKET_PUSH_CATCHUP_MINUTES", "20"))
LOOKAHEAD_DAYS = 12

_RUNNING: dict[str, subprocess.Popen] = {}


def log(msg: str) -> None:
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as fh:
        fh.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}\n")


def load_state() -> dict:
    try:
        payload = json.loads(STATE.read_text(encoding="utf-8"))
        return payload if isinstance(payload, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def save_state(state: dict) -> None:
    try:
        STATE.parent.mkdir(parents=True, exist_ok=True)
        STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception as exc:  # noqa: BLE001
        log(f"state save failed: {exc}")


def session_slots(market: str, start: datetime, end: datetime) -> list[tuple[datetime, str]]:
    """Return (local datetime, kind) slots for one market between start and end."""
    import exchange_calendars as xcals
    import pandas as pd

    from src.core.trading_calendar import MARKET_EXCHANGE, MARKET_TIMEZONE

    exchange = MARKET_EXCHANGE.get(market)
    if not exchange:
        return []
    timezone = ZoneInfo(MARKET_TIMEZONE[market])
    calendar = xcals.get_calendar(exchange)
    sessions = calendar.sessions_in_range(
        str(start.astimezone(timezone).date() - timedelta(days=1)),
        str(end.astimezone(timezone).date() + timedelta(days=1)),
    )
    slots: list[tuple[datetime, str]] = []
    for session in sessions:
        close = calendar.session_close(session)
        break_start = calendar.session_break_start(session)
        points: list[tuple[str, object]] = []
        if break_start is not None and not pd.isna(break_start):
            points.append(("midday", break_start))
        points.append(("close", close + pd.Timedelta(minutes=CLOSE_GRACE_MINUTES)))
        for kind, stamp in points:
            slots.append((stamp.tz_convert(timezone).to_pydatetime(), kind))
    return sorted(slots)


def read_stock_list() -> str:
    if dotenv_values is not None:
        try:
            value = (dotenv_values(PROJECT_ROOT / ".env") or {}).get("STOCK_LIST") or ""
            if value.strip():
                return value
        except Exception as exc:  # noqa: BLE001
            log(f"read STOCK_LIST from .env failed: {exc}")
    return os.getenv("STOCK_LIST", "")


def market_stock_codes(market: str) -> list[str]:
    from src.market_context import detect_market
    from src.services.stock_code_utils import resolve_daily_stock_identity
    from src.services.stock_list_parser import split_stock_list

    codes: list[str] = []
    for code in split_stock_list(read_stock_list()):
        identity = resolve_daily_stock_identity(code)
        code_market = identity.market if identity else detect_market(code)
        if code_market == market:
            codes.append(code)
    return codes


def start_stock_run(market: str) -> None:
    worker = _RUNNING.get(market)
    if worker is not None and worker.poll() is None:
        log(f"stock run for {market} still active (pid={worker.pid}); skipping")
        return
    codes = market_stock_codes(market)
    if not codes:
        log(f"no STOCK_LIST stocks for market {market}; skipping stock run")
        return
    log_path = LOG.parent / f"market_push_{market}_{datetime.now():%Y%m%d_%H%M%S}.log"
    env = os.environ.copy()
    env["RUN_IMMEDIATELY"] = "true"
    env["SCHEDULE_ENABLED"] = "false"
    env["MARKET_REVIEW_ENABLED"] = "false"
    command = [
        sys.executable,
        str(PROJECT_ROOT / "main.py"),
        "--stocks",
        ",".join(codes),
        "--no-market-review",
    ]
    with log_path.open("a", encoding="utf-8") as handle:
        worker = subprocess.Popen(
            command,
            cwd=str(PROJECT_ROOT),
            env=env,
            stdout=handle,
            stderr=subprocess.STDOUT,
        )
    _RUNNING[market] = worker
    log(f"stock run started for {market}: {','.join(codes)} pid={worker.pid} log={log_path.name}")


def trigger_market_review(market: str) -> bool:
    body = json.dumps({"region": market, "send_notification": True}).encode("utf-8")
    request = urllib.request.Request(
        API, data=body, headers={"Content-Type": "application/json"}, method="POST"
    )
    for attempt in range(1, RETRY_ATTEMPTS + 1):
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                payload = response.read().decode("utf-8", errors="replace")[:300]
                log(f"market review {market} ok status={response.status} body={payload}")
                return True
        except Exception as exc:  # noqa: BLE001
            log(f"market review {market} attempt {attempt} failed: {exc}")
            if attempt < RETRY_ATTEMPTS:
                time.sleep(RETRY_SECONDS)
    return False


def handle_slot(market: str, kind: str, when: datetime) -> None:
    log(f"slot {market}/{kind} at {when.isoformat()}")
    start_stock_run(market)
    trigger_market_review(market)


def main() -> None:
    kernel32 = ctypes.windll.kernel32
    mutex = kernel32.CreateMutexW(None, False, "Local\\DSA_MarketReviewTimer")
    if kernel32.GetLastError() == 183:
        return

    state = load_state()
    log(
        f"timer started; markets={MARKETS} close_grace={CLOSE_GRACE_MINUTES}m "
        f"catchup={CATCHUP_MINUTES}m"
    )
    while True:
        now = datetime.now().astimezone()
        due: list[tuple[datetime, str, str, str]] = []
        upcoming: list[tuple[datetime, str, str, str]] = []
        for market in MARKETS:
            try:
                slots = session_slots(market, now - timedelta(days=1), now + timedelta(days=LOOKAHEAD_DAYS))
            except Exception as exc:  # noqa: BLE001
                log(f"session calendar failed for {market}: {exc}")
                continue
            next_future = None
            for when, kind in slots:
                key = f"{market}|{when.isoformat()}"
                if when <= now:
                    if key not in state and now - when <= timedelta(minutes=CATCHUP_MINUTES):
                        due.append((when, market, kind, key))
                    continue
                if next_future is None:
                    next_future = (when, market, kind, key)
            if next_future is not None:
                upcoming.append(next_future)

        if due:
            for when, market, kind, key in sorted(due):
                handle_slot(market, kind, when)
                state[key] = datetime.now().isoformat(timespec="seconds")
                save_state(state)
            continue

        if not upcoming:
            log("no upcoming market slots; sleeping 1h")
            time.sleep(3600)
            continue

        target, market, kind, key = min(upcoming, key=lambda item: item[0])
        log(f"next push {market}/{kind} at {target:%Y-%m-%d %H:%M} ({target.isoformat()})")
        while True:
            remaining = (target - datetime.now().astimezone()).total_seconds()
            if remaining <= 0:
                break
            time.sleep(min(remaining, 300))
        handle_slot(market, kind, target)
        state[key] = datetime.now().isoformat(timespec="seconds")
        save_state(state)


if __name__ == "__main__":
    main()