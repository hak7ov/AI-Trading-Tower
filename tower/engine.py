"""Paper-only BTC/EUR experiment. No authenticated exchange operations."""
import argparse
import datetime as dt
import json
import math
import os
from pathlib import Path
from statistics import mean
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
INITIAL = 10_000.0
FEE = 0.0025
SLIPPAGE = 0.001
POSIT_SIZE = 0.10

def fresh():
    return {"cash": INITIAL, "quantity": 0.0, "entry": None, "prices": [], "trades": [], "agents": [], "equity": INITIAL, "updated": None}

def quote():
    req = Request("https://api.kraken.com/0/public/Ticker?pair=xbteur", headers={"User-Agent": "PaperTradingTower/1.0"})
    with urlopen(req, timeout=15) as response:
        payload = json.load(response)
    if payload["error"]:
        raise RuntimeError(str(payload["error"]))
    ticker = next(iter(payload["result"].values()))
    return float(ticker["c"][0])

def tick(state, price, timestamp):
    if not math.isfinite(price) or price <= 0:
        raise ValueError("Invalid price")
    if state["updated"] and timestamp <= state["updated"]:
        return state
    prices = state["prices"] = (state["prices"] + [{"time": timestamp, "price": price}])[-168:]
    samples = [x["price"] for x in prices]
    signal = "WARMUP"
    if len(samples) >= 12:
        signal = "BUY" if mean(samples[-4:]) > mean(samples[-12:]) else "SELL"
    qty, cash = state["quantity"], state["cash"]
    reason = "Keine Aktion"
    if qty > 0 and (signal == "SELL" or price <= state["entry"] * .97):
        fill = price * (1-SLIPPAGE)
        gross = qty * fill
        cash += gross * (1-FEE)
        state["trades"].append({"time": timestamp, "side": "SELL", "price": fill, "quantity": qty, "fee": gross*FEE})
        qty, state["entry"] = 0.0, None
        reason = "Simulierter Verkauf"
    elif qty == 0 and signal == "BUY":
        budget = cash * POSIT_SIZE
        fill = price * (1+SLIPPAGE)
        qty = budget/(fill*(1+FEE))
        cash -= budget
        state["entry"] = fill
        state["trades"].append({"time": timestamp, "side": "BUY", "price": fill, "quantity": qty, "fee": qty*fill*FEE})
        reason = "Simulierter Kauf"
    state.update(cash=cash, quantity=qty, equity=cash+qty*price, updated=timestamp, price=price, signal=signal, mode="PAPER_ONLY")
    state["agents"] = [
        {"name":"Manager","floor":5,"status":"completed","detail":"Zyklus koordiniert (regelbasiert)"},
        {"name":"Marktanalyst","floor":4,"status":"completed","detail":f"BTC/EUR: {price:.2f} EUR"},
        {"name":"Strategie","floor":3,"status":"completed","detail":f"Signal: {signal}; {len(samples)} Beobachtungen"},
        {"name":"Risiko","floor":2,"status":"completed","detail":"Max. 10% des Bargelds je Einstieg; kein Hebel"},
        {"name":"Trader","floor":1,"status":"completed","detail":reason},
        {"name":"Auditor","floor":0,"status":"completed","detail":f"Bilanz: {state['equity']:.2f} EUR"},
        {"name":"KI-Research","floor":4,"status":"offline","detail":"KI-API noch nicht verbunden"},
        {"name":"KI-News","floor":4,"status":"offline","detail":"KI-API noch nicht verbunden"},
        {"name":"Backtester","floor":2,"status":"offline","detail":"Noch nicht implementiert"},
        {"name":"Optimierer","floor":3,"status":"offline","detail":"Noch nicht implementiert"}
    ]
    state["trades"] = state["trades"][-200:]
    return state

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--state", type=Path, default=ROOT/"state.json")
    args = parser.parse_args()
    state = json.loads(args.state.read_text()) if args.state.exists() else fresh()
    timestamp = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    price = quote()
    tick(state, price, timestamp)
    tmp = args.state.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2))
    os.replace(tmp, args.state)
    summary = f"## Paper-Trading: BTC/EUR\n\n- Zeit: {timestamp}\n- Kurs: {price:.2f} EUR\n- Virtuelles Vermögen: {state['equity']:.2f} EUR\n- Signal: {state['signal']}\n- Letzte Aktion: {state['agents'][4]['detail']}\n\nNur Simulation. Ki-API noch nicht verbunden.\n"
    print(summary)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as out:
            out.write(summary)

if __name__ == "__main__":
    main()
