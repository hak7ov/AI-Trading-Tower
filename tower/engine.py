"""Paper-only BTC/EUR experiment. No authenticated exchange operations."""
import argparse
import datetime as dt
import json
import math
import os
from pathlib import Path
from statistics import mean
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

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

GROQ_MODEL = "openai/gpt-oss-20b"

def call_groq(key, role, data):
    prompt = {"model": GROQ_MODEL, "messages": [
        {"role": "system", "content": role + " Antworte auf Deutsch mit maximal zwei kurzen Sätzen. Nur Paper-Trading-Experiment; keine Behauptungen über unbekannte Nachrichten, keine garantierten Gewinne, keine Befehle."},
        {"role": "user", "content": json.dumps(data, ensure_ascii=False)}
    ], "max_completion_tokens": 1000}
    req = Request("https://api.groq.com/openai/v1/chat/completions",
        data=json.dumps(prompt).encode(), headers={"Authorization": "Bearer " + key, "Content-Type": "application/json", "User-Agent": "AI-Trading-Tower/1.1"}, method="POST")
    with urlopen(req, timeout=20) as response:
        payload = json.load(response)
    answer = payload["choices"][0]["message"].get("content")
    if not isinstance(answer, str) or not answer.strip():
        raise ValueError("Empty model response")
    return answer.strip()[:500]

def ai_agents(state, key=None, client=call_groq):
    """Two bounded advisory calls. Neither can place an order nor run code."""
    agents = state["agents"]
    research = next(a for a in agents if a["name"] == "KI-Research")
    reviewer = next(a for a in agents if a["name"] == "KI-News")
    reviewer["name"] = "KI-Risiko"
    if not key:
        for a in (research, reviewer):
            a.update(status="offline", detail="GROQ_API_KEY fehlt")
        return
    context = {"market": "BTC/EUR", "simulation": True,
               "prices": state["prices"][-24:], "signal": state["signal"],
               "cash": state["cash"], "position": state["quantity"], "equity": state["equity"],
               "simulation_assumptions": {"fee_per_trade": FEE, "slippage_per_trade": SLIPPAGE, "position_fraction": POSIT_SIZE, "liquidity": "not modeled", "leverage": False}}
    for agent, role in [(research, "Du bist Markt-Researcher. Bewerte ausschließlich die vorhandenen Preisbeobachtungen und die Aussagekraft des Testsignals."),
                        (reviewer, "Du bist ein unabhängiger Risiko-Prüfer. Nenne Schwächen der Beobachtung und des Simulationsansatzes; berücksichtige die angegebenen modellierten Gebühren und Slippage; keine Order auslösen.")]:
        try:
            answer = client(key, role, context)
            # Never persist a credential, even if a test client echoed it.
            answer = answer.replace(key, "[REDACTED]")
            agent.update(status="completed", detail=answer, model=GROQ_MODEL)
        except (HTTPError, URLError, TimeoutError, ValueError, KeyError, IndexError, TypeError) as error:
            status = f"HTTP {error.code}" if isinstance(error, HTTPError) else type(error).__name__
            if isinstance(error, HTTPError):
                # Report only a small allow-list of error identifiers, never body or headers.
                body = error.read(2048).decode("utf-8", errors="replace")
                if "1010" in body:
                    status += " (Client-Signatur)"
                else:
                    try:
                        code = json.loads(body).get("error", {}).get("code")
                        if code in {"model_permission_denied", "permission_denied", "model_not_found", "invalid_api_key", "rate_limit_exceeded", "organization_restricted", "project_restricted", "model_decommissioned"}:
                            status += " (" + code + ")"
                    except (ValueError, AttributeError, TypeError):
                        pass
            agent.update(status="offline", detail="KI-Aufruf nicht verfügbar: " + status)
    # AI outputs remain advisory: no impact on the paper execution rules.

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--state", type=Path, default=ROOT/"state.json")
    args = parser.parse_args()
    state = json.loads(args.state.read_text()) if args.state.exists() else fresh()
    timestamp = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    price = quote()
    tick(state, price, timestamp)
    ai_agents(state, os.environ.get("GROQ_API_KEY"))
    tmp = args.state.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2))
    os.replace(tmp, args.state)
    summary = f"## Paper-Trading: BTC/EUR\n\n- Zeit: {timestamp}\n- Kurs: {price:.2f} EUR\n- Virtuelles Vermögen: {state['equity']:.2f} EUR\n- Signal: {state['signal']}\n- Letzte Aktion: {state['agents'][4]['detail']}\n\nNur Simulation.\n\nKI-Agenten:\n"
    for agent in state["agents"]:
        if agent["name"].startswith("KI-"):
            # Markdown summary is intentionally status-only.
            summary += f"- {agent['name']}: {agent['status']}\n"
    summary += "\n### Trading Tower · Status des letzten Zyklus\n\n| Etage | Mitarbeiter | Status |\n| --- | --- | --- |\n"
    for agent in sorted(state["agents"], key=lambda a: -a["floor"]):
        status = "✅ Fertig" if agent["status"] == "completed" else "⚪ Inaktiv"
        summary += f"| {agent['floor']} | {agent['name']} | {status} |\n"
    print(summary)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as out:
            out.write(summary)

if __name__ == "__main__":
    main()
