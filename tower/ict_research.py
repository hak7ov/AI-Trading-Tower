"""Experimental ICT-style NQ rejection/FVG/liquidity research.
Mechanical interpretations, not a reconstruction of discretionary ICT.
No real orders; no future candles in decisions. News data not supplied.
"""
from datetime import datetime, timedelta, timezone
from math import isfinite
from pathlib import Path
import json, os
from nq_backtest import metrics, POINT, TICK, FEE
from session_rules import may_enter
from session_trail_backtest import prepare, trail_stop

def fvg(a,c):
    # OHLCV bars: timestamp, open, high, low, close, volume
    if c[3]>=a[2]+TICK:return [1,a[2],c[3],False]
    if c[2]<=a[3]-TICK:return [-1,c[2],a[3],False]
    return None

def zone_retest(zone,b):
    d,lo,hi,inverse=zone
    if (d==1 and b[4]<lo) or (d==-1 and b[4]>hi):
        # A close through flips original zone once. No same-bar inverse entry.
        if inverse:return None,"DROP"
        return [-d,lo,hi,True],"FLIP"
    if b[2]>=lo and b[3]<=hi and (b[4]>hi if d==1 else b[4]<lo):
        return zone,"RESPECT"
    return zone,"WAIT"

def rejection(b,low_levels,high_levels):
    _,op,hi,lo,cl,_=b
    body=max(abs(cl-op),TICK)
    lows=[x for x in low_levels if lo<=x-TICK and cl>x]
    highs=[x for x in high_levels if hi>=x+TICK and cl<x]
    bull=bool(lows) and min(op,cl)-lo>=body*.5
    bear=bool(highs) and hi-max(op,cl)>=body*.5
    if bull==bear:return None
    return (1,lo) if bull else (-1,hi)

def prior_rth(frame):
    from zoneinfo import ZoneInfo
    loc=frame.tz_convert(ZoneInfo("America/New_York"))
    out={}
    for day,rows in loc.groupby(loc.index.date):
        rows=rows.between_time("09:30","15:59")
        if [t.hour*60+t.minute for t in rows.index]!=list(range(570,960)):continue
        hi=float(rows.High.max());lo=float(rows.Low.min())
        if isfinite(hi) and isfinite(lo) and hi>=lo>0 and not rows[["High","Low"]].isna().any().any():out[day]=(hi,lo)
    return out

def contexts(nq):
    # Resampled bars timestamped at their close; only fully covered bins.
    frame=nq.tz_convert("UTC").sort_index()
    frame=frame[~frame.index.duplicated(keep=False)]
    out={}
    for period in (15,60):
        bin=frame.Close.resample(f"{period}min",label="right",closed="left")
        close=bin.last()
        out[period]=close[bin.count()==period]
    return out

def bias(ctx,now,period):
    vals=ctx[period].loc[:now].tail(2)
    if len(vals)!=2 or (now-vals.index[-1].to_pydatetime()).total_seconds()>period*60 or vals.index[1]-vals.index[0]!=timedelta(minutes=period):return 0
    return (1 if vals.iloc[-1]>vals.iloc[-2] else -1 if vals.iloc[-1]<vals.iloc[-2] else 0)

def levels(prior,history):
    h=[x[2] for x in history];l=[x[3] for x in history]
    hi=[max(h[-15:]),max(h)] if h else []
    lo=[min(l[-15:]),min(l)] if l else []
    if prior:hi.append(prior[0]);lo.append(prior[1])
    return lo,hi

def signals_for(bars,smts,prior,ctx,window,strict):
    zones=[];last_rej=None;out=[]
    for i,b in enumerate(bars):
        lows,highs=levels(prior,bars[:i])
        rej=rejection(b,lows,highs)
        smt=next((x for x in reversed(smts[max(0,i-4):i+1]) if x not in ("NONE","WARMUP","MIXED","INVALID")),None)
        # ES-only sweep can support a wick-rejection setup on NQ without NQ sweep.
        if rej is None:
            _,op,hi,lo,cl,_=b;body=max(abs(cl-op),TICK)
            if smt=="BULLISH_ES" and cl>op and min(op,cl)-lo>=body*.5:rej=(1,lo)
            elif smt=="BEARISH_ES" and cl<op and hi-max(op,cl)>=body*.5:rej=(-1,hi)
        if rej:last_rej=(i,*rej)
        nextzones=[];candidates=[]
        for born,z in zones:
            if i-born>60:continue
            updated,kind=zone_retest(z,b)
            if updated is None:continue
            if kind=="RESPECT":
                if last_rej and i-last_rej[0]<=window and updated[0]==last_rej[1]:
                    d=updated[0];t=b[0]+timedelta(minutes=1)
                    htf=bias(ctx,t,60);mid=bias(ctx,t,15)
                    # 60m dominates; strict variant also requires 15m agreement.
                    if htf==d and (not strict or mid==d):
                        candidates.append((d,last_rej[2],updated[3],smt,d==mid))
                # retire first respected retest even if not selected
                continue
            nextzones.append((born,updated))
        if i>=2:
            z=fvg(bars[i-2],b)
            if z:nextzones.append((i,z))
        zones=nextzones
        if candidates and len({c[0] for c in candidates})==1:
            d,wick,inverse,smt,mid=candidates[0]
            # Use pools known at signal close, not future extrema.
            pools=highs if d==1 else lows
            out.append((d,wick,pools,inverse,smt,mid))
            last_rej=None
        else:out.append(None)
    return out

def simulate(groups,prior,ctx,window,strict):
    result=[]
    for key,(bars,_,smts) in sorted(groups.items(),key=lambda x:x[1][0][0][0]):
        from zoneinfo import ZoneInfo
        day=bars[0][0].astimezone(ZoneInfo("America/New_York")).date()
        previous=next((prior[x] for x in sorted(prior,reverse=True) if x<day),None)
        if previous is None:continue
        sig=signals_for(bars,smts,previous,ctx,window,strict)
        pos=None;entries=[]
        for i,(t,op,hi,lo,cl,vol) in enumerate(bars):
            if pos is None and 0<i<len(bars)-1 and sig[i-1] and may_enter(t,entries):
                d,wick,pools,inverse,smt,mid=sig[i-1]
                entry=op+d*TICK;sl=wick-d*TICK;risk=d*(entry-sl)
                viable=[x for x in pools if d*(x-entry)>0]
                target=(min(viable) if d==1 else max(viable)) if viable else None
                if risk>=TICK and target is not None and d*(target-entry)>=risk:
                    pos=[d,entry,sl,target,risk,entry,inverse,bool(smt and smt.startswith("BULLISH" if d==1 else "BEARISH"))]
                    entries.append(t)
            if pos is None:continue
            d,entry,sl,tp,risk,best,inv,confirmed=pos
            fill=None;reason=None
            if (lo<=sl if d==1 else hi>=sl):fill=(min(op,sl) if d==1 else max(op,sl))-d*TICK;reason="STOP"
            elif (hi>=tp if d==1 else lo<=tp):fill=tp;reason="POOL"
            elif i==len(bars)-1:fill=cl-d*TICK;reason="SESSION_END"
            if fill is not None:
                result.append({"net":round((fill-entry)*d*POINT-FEE,2),"session":key,"inverse":inv,"smt":confirmed,"exit":reason});pos=None
            else:
                best=max(best,hi) if d==1 else min(best,lo)
                pos[5]=best;pos[2]=trail_stop(d,entry,sl,best,risk,risk)
        assert len(entries)<=3
    return result

def summarize(rows):
    out=metrics([r["net"] for r in rows])
    out.update(smt_confirmed=sum(r["smt"] for r in rows),inverse=sum(r["inverse"] for r in rows),pool_hits=sum(r["exit"]=="POOL" for r in rows))
    return out

def self_test():
    a=(None,100,101,99,100,10);c=(None,103,105,103,104,10)
    z=fvg(a,c);assert z==[1,101,103,False]
    assert zone_retest(z,(None,102,105,102,104,10))[1]=="RESPECT"
    inv,kind=zone_retest(z,(None,102,103,99,100,10));assert kind=="FLIP" and inv[0]==-1
    assert zone_retest(inv,(None,101,102,98,100,10))[1]=="RESPECT"
    assert rejection((None,101,103,97,102,10),[100],[])==(1,97)
    print("FVG inversion / rejection checks passed.")

def advisory(report):
    key=os.getenv("GROQ_API_KEY")
    if not key:return {"status":"not_connected"}
    from engine import call_groq
    out={}
    # Summary only, no raw quotes, no credentials. AI knows training results only.
    inputs={"mode":"research_only","train_sessions":report["train_sessions"],"variants":[{"window":v["window"],"strict_15m":v["strict_15m"],"train":v["train"]} for v in report["variants"]],"constraints":"Do not select live strategy; propose one falsifiable improvement and validation test. Limited sample."}
    for name,prompt in [("research","Du bist ein Research-Agent. Schlage eine präzise, falsifizierbare Regeländerung vor."),("risk","Du bist unabhängiger Risiko-Agent. Prüfe Überanpassung und Look-ahead-Risiken.")]:
        try:out[name]=call_groq(key,prompt,inputs).replace(key,"[REDACTED]")[:500]
        except Exception as exc:out[name]="Nicht verfügbar: "+type(exc).__name__
    return out

def main():
    import yfinance as yf
    now=datetime.now(timezone.utc)
    nq=yf.Ticker("NQ=F").history(period="5d",interval="1m",auto_adjust=False,prepost=True,raise_errors=True,timeout=15)
    es=yf.Ticker("ES=F").history(period="5d",interval="1m",auto_adjust=False,prepost=True,raise_errors=True,timeout=15)
    groups=prepare(nq,es,now);p=prior_rth(nq);ctx=contexts(nq)
    from zoneinfo import ZoneInfo
    groups={k:v for k,v in groups.items() if any(d<v[0][0][0].astimezone(ZoneInfo("America/New_York")).date() for d in p)}
    days=sorted({k.split(":")[1] for k in groups})
    if len(days)<2:raise ValueError("Insufficient matched dates with previous RTH levels")
    split=max(1,len(days)//2)
    train={k:v for k,v in groups.items() if k.split(":")[1] in days[:split]}
    hold={k:v for k,v in groups.items() if k.split(":")[1] in days[split:]}
    report={"mode":"ICT_RESEARCH_ONLY","updated":now.isoformat(),"sessions":len(groups),"train_sessions":len(train),"holdout_sessions":len(hold),"variants":[],"note":"Mechanical approximations; previous day = US RTH. 60m close direction dominant, optional 15m alignment. Nearest known pool target, wick stop, 1R trail. Max 3 entries per session combined within this separate model. News data absent. No live trades."}
    for window in (5,10,20):
        for strict in (False,True):
            report["variants"].append({"window":window,"strict_15m":strict,"train":summarize(simulate(train,p,ctx,window,strict)),"holdout":summarize(simulate(hold,p,ctx,window,strict))})
    report["ai"]=advisory(report)
    Path("tower/ict_result.json").write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
    lines=["## ICT rejection / FVG research",f"Sessions {len(groups)}, holdout {len(hold)}","","| Rejection window | 15m required | Trades | Net USD | SMT confirmations | Pool exits |","|---|---|---:|---:|---:|---:|"]
    for v in report["variants"]:
        m=v["holdout"];lines.append(f"| {v['window']} | {v['strict_15m']} | {m['trades']} | {m['net_usd']} | {m['smt_confirmed']} | {m['pool_hits']} |")
    lines.extend(["",report["note"]]);print("\n".join(lines))
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"],"a") as out:out.write("\n".join(lines)+"\n")
if __name__=="__main__":
    self_test()
    main()
