"""Experimental, historical NQ paper backtest. No brokerage or orders."""
from datetime import datetime, time
from itertools import product
from math import isfinite
import json, os
from pathlib import Path
from market_probe import NY
from nasdaq_signals import evaluate, STRATEGIES

POINT = 20.0
TICK = .25
FEE = 5.0  # assumed USD total per round trip, not broker quote
GRID = tuple(product((10,20,40),(1,2)))

def load_sessions(frame, now):
    if frame.empty or frame.index.tz is None: return []
    frame = frame.tz_convert(NY).sort_index()
    frame = frame[~frame.index.duplicated(keep=False)]
    out = []
    for day, rows in frame.groupby(frame.index.date):
        if day > now.date() or (day == now.date() and now.time() < time(16,20)): continue
        rows = rows.between_time("09:30","15:59")
        if [t.hour*60+t.minute for t in rows.index] != list(range(570,960)): continue
        bars = [tuple(map(float,r)) for r in rows[["Open","High","Low","Close","Volume"]].itertuples(index=False,name=None)]
        if not all(all(isfinite(x) for x in b) and b[1]>=max(b[0],b[3])>=min(b[0],b[3])>=b[2]>0 and b[4]>=0 for b in bars): continue
        if sum(b[4] for b in bars)<=0: continue
        ohlcv = [b[1:] for b in bars]
        signals = [evaluate(ohlcv[:i+1])["signals"] for i in range(len(bars))]
        out.append((bars,signals))
    return out

def trades(sessions,name,stop,rr):
    results=[]
    for bars,signals in sessions:
        pos=None
        for i,(op,hi,lo,cl,vol) in enumerate(bars):
            if pos is None and 0<i<len(bars)-1:
                signal=signals[i-1][name]
                if signal in ("LONG","SHORT"):
                    d=1 if signal=="LONG" else -1
                    entry=op+d*TICK
                    pos=(d,entry,entry-d*stop,entry+d*stop*rr)
            if pos is None: continue
            d,entry,sl,tp=pos
            # If hit together, adverse stop has priority. Stop gaps fill at worse open.
            exit_price=None
            if (lo<=sl if d==1 else hi>=sl):
                exit_price=(min(op,sl) if d==1 else max(op,sl))-d*TICK
            elif (hi>=tp if d==1 else lo<=tp):
                exit_price=tp  # assumed limit fill; no price improvement
            elif i==len(bars)-1:
                exit_price=cl-d*TICK
            if exit_price is not None:
                results.append(round((exit_price-entry)*d*POINT-FEE,2))
                pos=None
    return results

def metrics(values):
    total=peak=dd=0
    for v in values:
        total+=v; peak=max(peak,total); dd=max(dd,peak-total)
    n=len(values)
    return dict(trades=n, net_usd=round(total,2), win_pct=round(100*sum(v>0 for v in values)/n,1) if n else None,closed_drawdown_usd=round(dd,2))

def run(sessions):
    if len(sessions)<2: raise ValueError("Need at least two complete sessions")
    split=max(1,len(sessions)*2//3)
    train,hold=sessions[:split],sessions[split:]
    report=[]
    for name in STRATEGIES:
        candidates=[]
        for stop,rr in GRID:
            m=metrics(trades(train,name,stop,rr))
            candidates.append((stop,rr,m))
        ranked=sorted(candidates,key=lambda x:(x[2]["trades"]>0,x[2]["net_usd"],-x[2]["closed_drawdown_usd"]),reverse=True)
        s,r,m=ranked[0]
        report.append({"name":name,"stop_points":s,"target_points":s*r,"train":m,"holdout":metrics(trades(hold,name,s,r)),"variants":[{"stop":a,"target":a*b,**c} for a,b,c in candidates]})
    return {"mode":"HISTORICAL_PAPER_ONLY","instrument":"NQ continuous proxy","sessions":len(sessions),"train_sessions":len(train),"holdout_sessions":len(hold),"fee_roundtrip_usd":FEE,"slippage_market_stop_ticks":1,"point_value":POINT,"strategies":report,"updated":datetime.now(NY).isoformat(),"note":"Short historical sample; no daily cap, margin simulation, actual executions or live P&L. Closed-trade drawdown only."}

def self_test():
    sig=dict.fromkeys(STRATEGIES,"WAIT")
    buy={**sig,"VWAP":"LONG"}
    sell={**sig,"VWAP":"SHORT"}
    bars=[(100,101,99,100,1),(100,125,85,101,1),(100,101,99,100,1)]
    assert trades([(bars,[buy,sig,sig])],"VWAP",10,2)==[-210.0]
    assert trades([(bars,[sell,sig,sig])],"VWAP",10,2)==[-210.0]
    assert metrics([20,-30,10])["closed_drawdown_usd"]==30
    print("Backtest checks passed.")

if __name__ == "__main__":
    self_test()
    import yfinance as yf
    frame=yf.Ticker("NQ=F").history(period="5d",interval="1m",auto_adjust=False,prepost=True,raise_errors=True,timeout=15)
    result=run(load_sessions(frame,datetime.now(NY)))
    Path("tower/nq_backtest_result.json").write_text(json.dumps(result,indent=2)+"\n")
    lines=["## NQ historical paper backtest",f"Sessions: {result['sessions']} (training {result['train_sessions']}, holdout {result['holdout_sessions']}).", "", "| Strategy | Stop / Target points | Holdout trades | Net USD | Win % | Closed DD USD |","|---|---:|---:|---:|---:|---:|"]
    for s in result["strategies"]:
        m=s["holdout"]
        lines.append(f"| {s['name']} | {s['stop_points']} / {s['target_points']} | {m['trades']} | {m['net_usd']} | {m['win_pct']} | {m['closed_drawdown_usd']} |")
    lines += ["",result["note"],"Costs assumed: $5 round-trip fee, one tick market/stop slippage. Grid selection on training only. Options excluded."]
    report="\n".join(lines)
    print(report)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"],"a") as out: out.write(report+"\n")
