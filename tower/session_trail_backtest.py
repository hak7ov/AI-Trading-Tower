"""Historical NQ paper experiment: combined strategy entry cap, SMT context,
and optional trailing stop. No actual orders; no future information.
News events are not available, so no news filtering or claims.
"""
from collections import Counter
from datetime import datetime, timezone
from math import isfinite
from pathlib import Path
import json, os
from nq_backtest import metrics, POINT, TICK, FEE
from nasdaq_signals import evaluate
from smt_indicator import sessions, classify
from session_rules import may_enter

PRIORITY=("ORB15","VWAP","EMA50")
CONFIGS=[(20, None),(20,10),(20,20),(40,None),(40,20),(40,40)]

def trail_stop(direction, entry, stop, best, activation, distance):
    """Update using completed candle extreme, applied next candle only."""
    if direction*(best-entry)<activation: return stop
    candidate=best-direction*distance
    return max(stop,candidate) if direction==1 else min(stop,candidate)

def prepare(nq,es,now):
    groups=sessions(nq,es,now)
    nq=nq.tz_convert("UTC").sort_index()
    nq=nq[~nq.index.duplicated(keep=False)]
    out={}
    for key,matched in groups.items():
        bars=[];ns=[];xs=[];signals=[];smts=[]
        for t,nb,eb in matched:
            op,hi,lo,cl,vol=map(float,nq.loc[t,["Open","High","Low","Close","Volume"]])
            if not all(isfinite(x) for x in (op,hi,lo,cl,vol)) or not (hi>=max(op,cl)>=min(op,cl)>=lo>0 and vol>=0):
                break
            bars.append((t.to_pydatetime(),op,hi,lo,cl,vol))
            ns.append(nb);xs.append(eb)
            signals.append(evaluate([b[2:] for b in bars])["signals"])
            smts.append(classify(ns,xs))
        if len(bars)==len(matched) and sum(b[5] for b in bars)>0:
            out[key]=(bars,signals,smts)
    return out

def choose(signals, recent):
    candidates=[(k,signals.get(k)) for k in PRIORITY if signals.get(k) in ("LONG","SHORT")]
    if not candidates:return None
    directions={d for _,d in candidates}
    if len(directions)>1:
        # Conflicting trades are skipped, not resolved by hindsight.
        return None
    name,d=candidates[0]
    latest=next((x for x in reversed(recent) if x not in ("NONE","WARMUP","INVALID")),None)
    confirmed=bool(latest and latest.startswith("BULLISH" if d=="LONG" else "BEARISH"))
    return name,(1 if d=="LONG" else -1),confirmed

def simulate(groups,initial,distance):
    results=[]
    for key,(bars,signals,smts) in sorted(groups.items(),key=lambda x:x[1][0][0][0]):
        pos=None;entries=[]
        for i,(t,op,hi,lo,cl,vol) in enumerate(bars):
            if pos is None and 0<i<len(bars)-1 and may_enter(t,entries):
                setup=choose(signals[i-1],smts[max(0,i-5):i])
                if setup:
                    name,d,confirm=setup
                    entry=op+d*TICK
                    pos={"name":name,"d":d,"entry":entry,"sl":entry-d*initial,"tp":entry+d*initial*2,"best":entry,"confirmed":confirm}
                    entries.append(t)
            if pos is None:continue
            d=pos["d"];entry=pos["entry"];sl=pos["sl"];tp=pos["tp"]
            fill=None;reason=None
            if (lo<=sl if d==1 else hi>=sl):
                fill=(min(op,sl) if d==1 else max(op,sl))-d*TICK;reason="STOP"
            elif (hi>=tp if d==1 else lo<=tp):
                fill=tp;reason="TARGET"
            elif i==len(bars)-1:
                fill=cl-d*TICK;reason="SESSION_END"
            if fill is not None:
                results.append({"session":key,"strategy":pos["name"],"confirmed":pos["confirmed"],"net":round((fill-entry)*d*POINT-FEE,2),"exit":reason})
                pos=None
            elif distance is not None:
                pos["best"]=max(pos["best"],hi) if d==1 else min(pos["best"],lo)
                pos["sl"]=trail_stop(d,entry,sl,pos["best"],initial,distance)
        assert len(entries)<=3
    return results

def result_metrics(rows):
    out=metrics([r["net"] for r in rows])
    out["confirmed"]=sum(r["confirmed"] for r in rows)
    out["max_entries_session"]=max(Counter(r["session"] for r in rows).values(),default=0)
    out["confirmed_metrics"]=metrics([r["net"] for r in rows if r["confirmed"]])
    out["unconfirmed_metrics"]=metrics([r["net"] for r in rows if not r["confirmed"]])
    out["strategies"]={n:metrics([r["net"] for r in rows if r["strategy"]==n]) for n in PRIORITY}
    return out

def main():
    import yfinance as yf
    now=datetime.now(timezone.utc)
    nq=yf.Ticker("NQ=F").history(period="5d",interval="1m",auto_adjust=False,prepost=True,raise_errors=True,timeout=15)
    es=yf.Ticker("ES=F").history(period="5d",interval="1m",auto_adjust=False,prepost=True,raise_errors=True,timeout=15)
    groups=prepare(nq,es,now)
    days=sorted({k.split(":")[1] for k in groups})
    if len(days)<2:raise ValueError("Insufficient complete matched trading dates")
    split=max(1,len(days)//2)
    train={k:v for k,v in groups.items() if k.split(":")[1] in days[:split]}
    hold={k:v for k,v in groups.items() if k.split(":")[1] in days[split:]}
    out=[]
    for initial,distance in CONFIGS:
        out.append({"initial_stop":initial,"target":2*initial,"trail_activation":initial if distance is not None else None,"trail_distance":distance,"train":result_metrics(simulate(train,initial,distance)),"holdout":result_metrics(simulate(hold,initial,distance))})
    report={"mode":"SESSION_TRAIL_RESEARCH","instrument":"NQ continuous proxy","comparison":"ES continuous proxy","updated":now.isoformat(),"sessions":len(groups),"train_sessions":len(train),"holdout_sessions":len(hold),"variants":out,"note":"No variant chosen. SMT is a logged confirmation only. News missing; 1 position and max 3 entries per session across all bots. Stops update after closed candles. Same fixed profit target for each initial stop pair. Tiny historical sample; no actual trades."}
    Path("tower/session_trail_result.json").write_text(json.dumps(report,indent=2)+"\n")
    lines=["## NQ session and trailing-stop research",f"Complete sessions: {len(groups)}; holdout: {len(hold)}.","", "| Initial stop | Target | Trail | Trades | Net USD | SMT confirmations | Max session entries |","|---:|---:|---:|---:|---:|---:|---:|"]
    for q in out:
        m=q["holdout"];lines.append(f"| {q['initial_stop']} | {q['target']} | {q['trail_distance'] or 'off'} | {m['trades']} | {m['net_usd']} | {m['confirmed']} | {m['max_entries_session']} |")
    lines += ["",report["note"],"Market/stop slippage one tick; fee $5/round trip assumed; close-out at session end."]
    value="\n".join(lines)
    print(value)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"],"a") as f:f.write(value+"\n")

def self_test():
    assert trail_stop(1,100,80,119,20,10)==80
    assert trail_stop(1,100,80,120,20,10)==110
    assert trail_stop(1,100,115,120,20,10)==115
    assert trail_stop(-1,100,120,80,20,10)==90
    assert trail_stop(-1,100,85,80,20,10)==85
    assert choose({"VWAP":"LONG"},["NONE"])==("VWAP",1,False)
    assert choose({"VWAP":"LONG"},["BULLISH_ES"])==("VWAP",1,True)
    assert choose({"VWAP":"LONG","EMA50":"SHORT"},["BULLISH_ES"]) is None
    print("Trailing and optional SMT checks passed.")
if __name__=="__main__":
    self_test()
    main()
