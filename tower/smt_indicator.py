"""Experimental, synchronized NQ/ES SMT range-divergence proxy.
No orders. A 15-bar lookback is a provisional mechanical approximation,
not an assertion that SMT predicts reversals or matches discretionary pivots.
"""
from collections import Counter
from datetime import datetime, timedelta, timezone
from math import isfinite
from pathlib import Path
import json, os
from session_rules import session_id

LOOKBACK = 15
TICK = .25

def classify(nq, es, lookback=LOOKBACK):
    """Lists of matched CLOSED (high, low) bars, in same timestamp order."""
    if len(nq)!=len(es) or len(nq)<lookback+1:
        return "WARMUP"
    n,e=nq[-(lookback+1):],es[-(lookback+1):]
    if not all(isfinite(h) and isfinite(l) and h>=l>0 for h,l in n+e):
        return "INVALID"
    n_high=n[-1][0]>=max(x[0] for x in n[:-1])+TICK
    e_high=e[-1][0]>=max(x[0] for x in e[:-1])+TICK
    n_low=n[-1][1]<=min(x[1] for x in n[:-1])-TICK
    e_low=e[-1][1]<=min(x[1] for x in e[:-1])-TICK
    bearish=n_high!=e_high
    bullish=n_low!=e_low
    if bearish and bullish: return "MIXED"
    if bearish: return "BEARISH_NQ" if n_high else "BEARISH_ES"
    if bullish: return "BULLISH_NQ" if n_low else "BULLISH_ES"
    return "NONE"

def sessions(nq,es,now):
    if nq.empty or es.empty or nq.index.tz is None or es.index.tz is None: return {}
    def clean(df,prefix):
        df=df.tz_convert("UTC").sort_index()
        df=df[~df.index.duplicated(keep=False)][["High","Low"]]
        return df.rename(columns={"High":prefix+"H","Low":prefix+"L"})
    rows=clean(nq,"n").join(clean(es,"e"),how="inner")
    groups={}
    for t,nh,nl,eh,el in rows.itertuples(name=None):
        day=session_id(t.to_pydatetime())
        if day is None or t.to_pydatetime()+timedelta(minutes=21)>now: continue
        if not all(isfinite(x) for x in (nh,nl,eh,el)) or not (nh>=nl>0 and eh>=el>0): continue
        groups.setdefault(day,[]).append((t,(nh,nl),(eh,el)))
    valid={}
    for key,bars in groups.items():
        expected=240 if key.startswith("LONDON:") else 120
        if len(bars)!=expected or any(b[0]-a[0]!=timedelta(minutes=1) for a,b in zip(bars,bars[1:])): continue
        valid[key]=bars
    return valid

def analyze(groups):
    by_session={}
    for key,bars in groups.items():
        area=key.split(":")[0]
        record=by_session.setdefault(area,{"sessions":0,"bullish":0,"bearish":0,"mixed":0})
        record["sessions"]+=1
        n,e=[],[]
        previous="NONE"
        for _,nb,eb in bars:
            n.append(nb);e.append(eb)
            value=classify(n,e)
            if value!=previous:
                if value.startswith("BULLISH"): record["bullish"]+=1
                if value.startswith("BEARISH"): record["bearish"]+=1
                if value=="MIXED": record["mixed"]+=1
            previous=value
    return by_session

def self_test():
    n=[(101,99)]*LOOKBACK
    e=[(51,49)]*LOOKBACK
    assert classify(n+[(102,99)],e+[(51,49)])=="BEARISH_NQ"
    assert classify(n+[(101,99)],e+[(51,48)])=="BULLISH_ES"
    assert classify(n+[(102,99)],e+[(52,49)])=="NONE"
    assert classify(n+[(102,98)],e+[(51,49)])=="MIXED"
    assert classify(n,e)=="WARMUP"
    print("SMT proxy checks passed.")

if __name__=="__main__":
    self_test()
    import yfinance as yf
    now=datetime.now(timezone.utc)
    nq=yf.Ticker("NQ=F").history(period="5d",interval="1m",auto_adjust=False,prepost=True,raise_errors=True,timeout=15)
    es=yf.Ticker("ES=F").history(period="5d",interval="1m",auto_adjust=False,prepost=True,raise_errors=True,timeout=15)
    result=analyze(sessions(nq,es,now))
    if not result: raise RuntimeError("No complete synchronized NQ/ES sessions")
    payload={"mode":"HISTORICAL_SMT_RESEARCH","instrument_pair":["NQ=F","ES=F"],"lookback":LOOKBACK,"updated":now.isoformat(),"sessions":result,"note":"Count of range-divergence candidates, not trades. Continuous futures proxies can roll. Session windows provisional. No raw quotes published."}
    Path("tower/smt_result.json").write_text(json.dumps(payload,indent=2)+"\n")
    lines=["## NQ vs ES SMT candidate research","", "| Session | Complete | Bullish | Bearish | Mixed |","|---|---:|---:|---:|---:|"]
    for name,d in result.items():
        lines.append(f"| {name} | {d['sessions']} | {d['bullish']} | {d['bearish']} | {d['mixed']} |")
    lines.append(payload["note"])
    report="\n".join(lines)
    print(report)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"],"a") as out: out.write(report+"\n")
