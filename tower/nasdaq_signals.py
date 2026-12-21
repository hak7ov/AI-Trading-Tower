"""Research-only interpretation of the supplied video. No orders or P&L.

The video names VWAP and EMA50 closes across their levels, a break of
the first 15 minutes, and options with near-term expiration.
For a *provisional* NQ futures adaptation these are directional signals
only. Caller supplies completed, consecutive 1-minute bars from 09:30
New York time; no premarket history. Session VWAP uses typical price
because tick data is not supplied. EMA starts with its first 50-bar SMA.
Opening range uses closes beyond the first 15 bars (not intrabar fills).
No position size, stop, target, or daily cap set: execution is disabled.
"""
from math import isfinite

STRATEGIES = ("VWAP", "EMA50", "ORB15")
DISABLED_REASON = "No approved instrument/data provider, execution and risk rules"

def cross(previous, current, previous_level, current_level):
    if previous <= previous_level and current > current_level:
        return "LONG"
    if previous >= previous_level and current < current_level:
        return "SHORT"
    return "WAIT"

def evaluate(bars):
    """Return candidate signals at the most recent *closed* bar, not trades.

    bars: iterable of (high, low, close, volume). Session data only.
    Separate strategies are intentionally not combined into an invented rule.
    """
    bars = [tuple(map(float, bar)) for bar in bars]
    if any(len(bar) != 4 or not all(isfinite(x) for x in bar) or
           not (bar[0] >= bar[2] >= bar[1] > 0) or bar[3] < 0 for bar in bars):
        raise ValueError("Invalid completed bar")
    signals = dict.fromkeys(STRATEGIES, "WARMUP")
    if len(bars) < 2:
        return {"signals": signals, "execution_enabled": False}
    closes = [b[2] for b in bars]
    cumulative_volume = cumulative_value = 0.0
    vwaps = []
    for high, low, close, volume in bars:
        cumulative_volume += volume
        cumulative_value += (high + low + close) / 3 * volume
        vwaps.append(cumulative_value / cumulative_volume if cumulative_volume else None)
    if vwaps[-2] is not None and vwaps[-1] is not None and bars[-1][3] > 0:
        signals["VWAP"] = cross(closes[-2], closes[-1], vwaps[-2], vwaps[-1])
    if len(bars) >= 51:
        ema = sum(closes[:50]) / 50
        prev_ema = ema
        for close in closes[50:]:
            prev_ema, ema = ema, ema + 2 / 51 * (close - ema)
        signals["EMA50"] = cross(closes[-2], closes[-1], prev_ema, ema)
    if len(bars) >= 16:
        high = max(b[0] for b in bars[:15])
        low = min(b[1] for b in bars[:15])
        signals["ORB15"] = ("LONG" if closes[-2] <= high < closes[-1]
                            else "SHORT" if closes[-2] >= low > closes[-1]
                            else "WAIT")
    return {"signals": signals, "execution_enabled": False}

if __name__ == "__main__":
    # Deterministic unit checks with fictitious bars, not performance results.
    flat = [(101, 99, 100, 10)] * 50
    assert evaluate(flat[:15])["signals"]["ORB15"] == "WARMUP"
    assert evaluate(flat + [(104, 102, 103, 10)])["signals"] == dict.fromkeys(STRATEGIES, "LONG")
    assert evaluate(flat + [(98, 96, 97, 10)])["signals"] == dict.fromkeys(STRATEGIES, "SHORT")
    assert evaluate(flat + [flat[0]])["signals"] == dict.fromkeys(STRATEGIES, "WAIT")
    assert not evaluate(flat)["execution_enabled"]
    print("All directional signal checks passed. Execution disabled.")
