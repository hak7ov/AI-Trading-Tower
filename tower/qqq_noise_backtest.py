"""QQQ Noise Band Breakout, reconstructed from public rules (paper research only).
Uses 5-minute QQQ ETF OHLCV, NOT historical option contracts or option P&L.
"""
from datetime import datetime, timezone
from pathlib import Path
import json, os, math
import numpy as np
import pandas as pd

SOURCE = 'https://www.instagram.com/reel/Df_VH7kAh6d/'
WARMUP = 20
SLIP = 0.0001  # 1 bp each side, illustrative underlying execution cost


def sessions(frame, now=None):
    now = pd.Timestamp.now(tz='America/New_York') if now is None else pd.Timestamp(now).tz_convert('America/New_York')
    frame = frame.tz_convert('America/New_York').sort_index()
    frame = frame[~frame.index.duplicated(keep=False)]
    out = []
    for day, group in frame.groupby(frame.index.date):
        if day > now.date() or (day == now.date() and (now.hour, now.minute) < (16,20)):
            continue
        g = group.between_time('09:30','15:55')
        if [x.hour*60+x.minute for x in g.index] != list(range(570,960,5)):
            continue  # no incomplete or shortened sessions
        a = g[['Open','High','Low','Close','Volume']].to_numpy(dtype=float)
        if not np.isfinite(a).all() or (a[:,:4]<=0).any() or (a[:,4]<0).any() or a[:,4].sum()<=0:
            continue
        if (a[:,1]<np.maximum(a[:,0],a[:,3])).any() or (a[:,2]>np.minimum(a[:,0],a[:,3])).any():
            continue
        out.append((str(day),a))
    return out


def prior_atr(history):
    # Arithmetic average of last five completed daily true ranges, including gaps.
    return float(np.mean([max(b[:,1].max()-b[:,2].min(), abs(b[:,1].max()-a[-1,3]), abs(b[:,2].min()-a[-1,3])) for a,b in zip(history[-6:-1],history[-5:])]))


def simulate_day(day, a, history, replay=None, confirm=False, early=False, trail=4, volume=False):
    if len(history)<20: return None
    atr = prior_atr(history)
    if atr<=0: return None
    # Mean absolute dollar displacement from session open at the same bar close.
    noise = 1.25*np.mean([np.abs(x[:,3]-x[0,0]) for x in history[-20:]],axis=0)
    vol = np.cumsum(a[:,4]); vwap = np.divide(np.cumsum(((a[:,1]+a[:,2]+a[:,3])/3)*a[:,4]),vol,out=np.full(len(a),np.nan),where=vol>0)
    hi,lo = a[:3,1].max(),a[:3,2].min()
    if replay is not None:
        base=float(a[0,0])
        norm=lambda x:round(100*(float(x)/base-1),2)
        replay.update({"date":day,"points":[[0,0,None,None,None]]+[[5*(i+1),norm(a[i,3]), norm(vwap[i]) if np.isfinite(vwap[i]) else None, norm(base+noise[i]),norm(base-noise[i])] for i in range(78)],"range":[norm(lo),norm(hi)],"checks":[],"trade":None})
    for i in range(5,30 if early else 54,2):  # bar ending 10:00 ... 14:00 NY
        c=a[i,3]
        d=1 if c>max(hi+.3*atr,a[0,0]+noise[i],vwap[i]) else -1 if c<min(lo-.3*atr,a[0,0]-noise[i],vwap[i]) else 0
        extra=[]
        if confirm:
            prev=a[i-1,3]
            extra.append([bool(prev>max(hi+.3*atr,a[0,0]+noise[i-1],vwap[i-1])),bool(prev<min(lo-.3*atr,a[0,0]-noise[i-1],vwap[i-1]))])
        if volume:
            extra.append([bool(a[i,4]>np.median([b[i,4] for b in history[-20:]]))]*2)
        if d and not all(f[0 if d==1 else 1] for f in extra):d=0
        if replay is not None:
            call=[bool(c>hi+.3*atr),bool(c>a[0,0]+noise[i]),bool(c>vwap[i])]
            put=[bool(c<lo-.3*atr),bool(c<a[0,0]-noise[i]),bool(c<vwap[i])]
            replay["checks"].append({"t":5*(i+1),"call":call+[f[0] for f in extra],"put":put+[f[1] for f in extra],"signal":int(d)})
        if not d: continue
        j=i+1 # execute at next bar open, never before signal close
        entry=float(a[j,0]); best=0.; exit_i=75; reason='TIME_1545'; exit_price=float(a[75,0]) # bar open at 15:45
        # 4 ATR is interpreted in QQQ underlying dollars; no initial SL disclosed.
        # Trail calculated from closed 5-min bars, activates on following bar.
        for k in range(j,75):
            op,h,l,cl,_=a[k]
            if best>=trail*atr:
                stop=entry+d*best*.5
                if (l<=stop if d==1 else h>=stop):
                    exit_price=float(min(op,stop) if d==1 else max(op,stop));exit_i=k;reason='TRAIL';break
            best=max(best,d*((h if d==1 else l)-entry))
        # Simulated signed underlying return (not buy/sell option return).
        gross=d*(exit_price-entry)/entry
        net=gross-SLIP*(1+exit_price/entry)
        if replay is not None:
            replay["trade"]={"entry_t":5*j,"exit_t":5*exit_i+(5 if reason=="TRAIL" else 0),"entry_y":norm(entry),"exit_y":norm(exit_price),"side":"CALL_SIGNAL" if d==1 else "PUT_SIGNAL","return_pct":round(100*net,5),"exit":reason}
        return {'date':day,'side':'CALL_SIGNAL' if d==1 else 'PUT_SIGNAL','entry_ny':f'{(570+5*j)//60:02}:{(570+5*j)%60:02}','exit_ny':f'{(570+5*exit_i)//60:02}:{(570+5*exit_i)%60:02}' if reason=='TIME_1545' else f'{(570+5*exit_i)//60:02}:{(570+5*exit_i)%60:02} bar','exit':reason,'return_pct':round(100*net,5)}
    return None


def run(frame, replay_days=None):
    data=sessions(frame); trades=[]
    for i,(day,a) in enumerate(data):
        if i<WARMUP: continue
        detail={} if replay_days is not None else None
        result=simulate_day(day,a,[x[1] for x in data[:i]],detail)
        if detail: replay_days.append(detail)
        if result: trades.append(result)
    if len(data)<=WARMUP: raise ValueError(f'Only {len(data)} full sessions; need at least 21')
    r=[x['return_pct'] for x in trades]; eq=1.; peak=1.; dd=0.
    for t in r:
        eq*=1+t/100; peak=max(peak,eq); dd=max(dd,1-eq/peak)
    wins=sum(x>0 for x in r); losses=sum(x<0 for x in r)
    return {'mode':'QQQ_UNDERLYING_RESEARCH_ONLY','source':SOURCE,'data':'Yahoo Finance QQQ 5m, 60d, regular session','updated':datetime.now(timezone.utc).isoformat(),'first_test':data[20][0],'last_test':data[-1][0],'warmup_sessions':20,'test_sessions':len(data)-20,'trades':len(r),'wins':wins,'losses':losses,'win_pct':round(100*wins/len(r),2) if r else None,'net_return_pct':round(100*(eq-1),3),'closed_drawdown_pct':round(100*dd,3),'profit_factor':round(sum(x for x in r if x>0)/-sum(x for x in r if x<0),3) if losses else None,'trail_exits':sum(x['exit']=='TRAIL' for x in trades),'option_pnl':None,'assumptions':['5-minute candles, checks every 10 minutes','20 previous full sessions, absolute dollar noise band x1.25','5-day SMA true range; VWAP approximate typical-price x volume','4 times daily ATR in underlying, 50% retracement from favorable excursion; no initial stop disclosed','No option quotes, strike or DTE selection; hypothetical underlying 1bp per side; no news filter','Missing/shortened days excluded; no optimization, no forward-looking data'], 'trade_log':trades}


def self_test():
    a=np.tile([100.,100.1,99.9,100.,1000.],(78,1)); a[5]=[100,104,100,103,1000]; a[6:]=[103,103.1,102.9,103,1000]
    h=[np.tile([100.,101.,99.,100.,1000.],(78,1)) for _ in range(20)]
    x=simulate_day('test',a,h); assert x['side']=='CALL_SIGNAL' and x['entry_ny']=='10:00' and x['exit_ny']=='15:45'
    b=a.copy(); b[5]=[100,100,96,97,1000]; b[6:]=[97,97.1,96.9,97,1000]
    assert simulate_day('test',b,h)['side']=='PUT_SIGNAL'
    assert simulate_day('test',h[0],h) is None
    assert simulate_day('test',a,h[:19]) is None
    detail={}; result=simulate_day('test',a,h,detail)
    assert detail["trade"]["entry_t"]==30 and detail["trade"]["exit_t"]==375
    assert detail["checks"][-1]["call"]==[True,True,True] and len(detail["points"])==79
    assert detail["trade"]["return_pct"]==result["return_pct"]
    print('Synthetic rule checks passed (not market performance).')


def main():
    import yfinance as yf
    self_test()
    frame=yf.Ticker('QQQ').history(period='60d',interval='5m',auto_adjust=False,prepost=False,raise_errors=True,timeout=30)
    replay_days=[]
    report=run(frame,replay_days)
    Path(__file__).with_name("qqq_replay.json").write_text(json.dumps({"mode":"NORMALIZED_QQQ_HISTORICAL_REPLAY","updated":report["updated"],"units":"percentage points vs session open, rounded; no raw quotes","days":replay_days},separators=(",",":"))+"\n")
    path=Path(__file__).with_name('qqq_noise_result.json'); path.write_text(json.dumps(report,indent=2)+'\n')
    from versions import archive
    archive(sessions(frame),simulate_day,report)
    summary='## QQQ Noise Band – ETF directional proxy, NOT options P&L\n\n'+ '\n'.join(f'- {k}: {v}' for k,v in report.items() if k not in ('trade_log','assumptions'))
    print(summary)
    if os.getenv('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a') as f:f.write(summary+'\n')

if __name__=='__main__':main()
