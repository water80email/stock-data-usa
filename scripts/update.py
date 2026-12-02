"""Publish available daily bars for completed XNYS sessions."""
import csv
import io
import json
import math
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import exchange_calendars as xc
from curl_cffi import requests

ROOT = Path(__file__).resolve().parents[1]
DAILY = ROOT / "data/daily"
START = "2026-12-01"
NY = ZoneInfo("America/New_York")
FIELDS = ("ticker", "date", "open", "high", "low", "close", "adjusted_close", "volume")


def download(job):
    symbol, wanted = job
    dates = sorted(wanted)
    begin = datetime.fromisoformat(dates[0]).replace(tzinfo=NY)
    end = datetime.fromisoformat(dates[-1]).replace(tzinfo=NY) + timedelta(days=1)
    params = dict(period1=int(begin.timestamp()), period2=int(end.timestamp()), interval="1d")
    remote = symbol.replace(".", "-")
    for host in ("query1", "query2"):
        try:
            response = requests.get(f"https://{host}.finance.yahoo.com/v8/finance/chart/{remote}",
                                    params=params, impersonate="chrome", timeout=12)
            response.raise_for_status()
            result = response.json()["chart"]["result"][0]
            meta = result["meta"]
            if meta["symbol"].upper() != remote or meta["currency"] != "USD":
                raise ValueError("Unexpected instrument or currency")
            if symbol == "SATS" and "strive" not in meta.get("shortName", "").lower():
                raise ValueError("SATS issuer mismatch")
            series = result["indicators"]["quote"][0]
            adj = result["indicators"].get("adjclose", [{}])[0].get("adjclose", [])
            rows = []
            for i, stamp in enumerate(result.get("timestamp", [])):
                day = datetime.fromtimestamp(stamp, NY).date().isoformat()
                if day not in wanted:
                    continue
                o, h, l, c = [series[k][i] for k in ("open", "high", "low", "close")]
                if not all(isinstance(v, (float, int)) and math.isfinite(v) and v > 0
                           for v in (o, h, l, c)) or not l <= min(o, c) <= max(o, c) <= h:
                    continue
                rows.append(dict(zip(FIELDS, (symbol, day, o, h, l, c,
                                              adj[i] if i < len(adj) else None, series["volume"][i]))))
            return rows
        except Exception as exc:
            if host == "query2":
                print(f"{symbol}: {type(exc).__name__}", file=sys.stderr)
    return []


def main():
    now = datetime.now(timezone.utc)
    today = now.astimezone(NY).date().isoformat()
    if today < START:
        return
    calendar = xc.get_calendar("XNYS", start="2026-11-25", end=(now + timedelta(days=14)).date().isoformat())
    sessions = [str(s.date()) for s in calendar.sessions_in_range(START, today)
                if calendar.session_close(s) <= now]
    if not sessions:
        return
    with (ROOT / "snapshot/coverage.csv").open() as f:
        symbols = {r["ticker"] for r in csv.DictReader(f) if int(r["price_rows"])}
    boundaries = json.loads((ROOT / "snapshot/boundaries.json").read_text())["symbols"]
    symbols -= {symbol for symbol, record in boundaries.items() if record.get("last_trading_date")}
    DAILY.mkdir(parents=True, exist_ok=True)
    index = ROOT / "data/status.json"
    previous = json.loads(index.read_text()) if index.exists() else {}
    complete = set(previous.get("complete_sessions", []))
    if previous.get("tracked_symbols") != len(symbols):
        complete.clear()
    pending = [d for d in sessions if d not in complete]
    if not pending:
        return
    tables = {}
    jobs = {}
    for day in pending:
        path = DAILY / f"{day}.csv"
        rows = {}
        if path.exists():
            with path.open() as f:
                rows = {r["ticker"]: r for r in csv.DictReader(f)}
        tables[day] = rows
        for symbol in symbols - rows.keys():
            jobs.setdefault(symbol, set()).add(day)
    updated = set()
    with ThreadPoolExecutor(max_workers=5) as pool:
        for rows in pool.map(download, sorted(jobs.items())):
            for row in rows:
                day = row["date"]
                tables[day][row["ticker"]] = row
                updated.add(day)
    for day in updated:
        buf = io.StringIO(newline="")
        writer = csv.DictWriter(buf, FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(tables[day][key] for key in sorted(tables[day]))
        (DAILY / f"{day}.csv").write_bytes(buf.getvalue().encode())
    missing = {}
    for day, rows in tables.items():
        absent = sorted(symbols - rows.keys())
        if absent:
            missing[day] = absent
        else:
            complete.add(day)
    status = dict(latest_closed_session=sessions[-1], tracked_symbols=len(symbols),
                  complete_sessions=sorted(complete), missing_by_session=missing)
    index.write_text(json.dumps(status, indent=2) + "\n")
    if jobs and not updated:
        print("Provider returned no new bars for outstanding requests.", file=sys.stderr)
        if sessions[-1] in tables and not tables[sessions[-1]]:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
