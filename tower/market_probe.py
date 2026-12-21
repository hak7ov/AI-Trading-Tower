"""One-off market connectivity/signal research. No orders, no raw quotes saved."""
from collections import Counter
from datetime import datetime, time
from zoneinfo import ZoneInfo
from math import isfinite
from nasdaq_signals import evaluate, STRATEGIES
import os

NY = ZoneInfo("America/New_York")
SYMBOLS = (("NQ=F", "NQ continuous futures proxy"), ("QQQ", "QQQ ETF (underlying only, not options)"))

def read_sessions(frame, now):
    if frame.empty or frame.index.tz is None:
        return []
    local = frame.tz_convert(NY).sort_index()
    local = local[~local.index.duplicated(keep=False)]
    groups = []
    for day, rows in local.groupby(local.index.date):
        if day > now.date() or (day == now.date() and now.time() < time(16, 20)):
            continue
        rows = rows.between_time("09:30", "15:59")
        expected = [570 + i for i in range(390)]
        if [t.hour * 60 + t.minute for t in rows.index] != expected:
            continue
        bars = [tuple(map(float, r)) for r in rows[["High", "Low", "Close", "Volume"]].itertuples(index=False, name=None)]
        if not all(all(isfinite(x) for x in bar) and bar[0] >= bar[2] >= bar[1] > 0 and bar[3] >= 0 for bar in bars):
            continue
        if sum(b[3] for b in bars) <= 0:
            continue
        groups.append(bars)
    return groups

def summarize(sessions):
    counts = {name: Counter() for name in STRATEGIES}
    for bars in sessions:
        for i in range(2, len(bars) + 1):
            for name, value in evaluate(bars[:i])["signals"].items():
                counts[name][value] += 1
    return counts

def main():
    import yfinance as yf
    now = datetime.now(NY)
    lines = ["## Nasdaq market data probe", "", "Research signals only. No trades, simulated P&L, or raw price publication.", ""]
    primary_ok = False
    for symbol, label in SYMBOLS:
        try:
            frame = yf.Ticker(symbol).history(period="5d", interval="1m", auto_adjust=False, prepost=True, raise_errors=True, timeout=15)
            sessions = read_sessions(frame, now)
            if not sessions:
                lines += [f"### {label}", "No complete regular-session 1-minute dataset received.", ""]
                continue
            if symbol == "NQ=F":
                primary_ok = True
            lines += [f"### {label}", f"Complete 390-minute sessions: {len(sessions)}", "", "| Signal | Long crossings | Short crossings |", "|---|---:|---:|"]
            for name, cnt in summarize(sessions).items():
                lines.append(f"| {name} | {cnt['LONG']} | {cnt['SHORT']} |")
            lines.append("")
        except Exception as exc:
            lines += [f"### {label}", f"Data request failed: {type(exc).__name__}", ""]
    lines += ["QQQ options require a separate options data feed. NQ proxy may be delayed/roll between contracts. Missing sessions discarded. Nothing here is an executed trade."]
    report = "\n".join(lines)
    print(report)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as out:
            out.write(report + "\n")
    return 0 if primary_ok else 1

if __name__ == "__main__":
    raise SystemExit(main())
