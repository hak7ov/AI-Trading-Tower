"""Fixed levels, session sweeps and one-minute reversals. Paper only."""
import os,json,time
from pathlib import Path
import numpy as np
import pandas as pd
import qqq_noise_backtest as base
NY='America/New_York'
def execute(a,j,d,sl,goal,step,fee,offset=0):
    entry=float(a[j,0]);risk=d*(entry-sl)
    if risk<=0 or d*(goal-entry)<=0:return None
    limit=j+60//step
    assert limit<=len(a)
    out=a[limit-1,3];reason='TIME';end=limit
    for i in range(j,limit):
        o,h,l,c=a[i,:4]
        if d*(o-sl)<=0:out=o;reason='SL'
        elif d*(o-goal)>=0:out=goal;reason='TP'
        elif (l<=sl if d==1 else h>=sl):out=sl;reason='SL'
        elif (h>=goal if d==1 else l<=goal):out=goal;reason='TP'
        else:continue
        end=i+1;break
    net=d*(out-entry)-fee(entry,out)
    norm=lambda p:round(100*(float(p)/a[0,0]-1),5)
    return dict(entry_t=j*step+offset,exit_t=end*step+offset,entry_y=norm(entry),exit_y=norm(out),stop=norm(sl),target=norm(goal),side='CALL_SIGNAL' if d==1 else 'PUT_SIGNAL',exit=reason,minutes=(end-j)*step,return_pct=round(100*net/entry,6),R=round(float(net/risk),4),planned_R=round(abs(goal-entry)/risk,3))
def qqq(frame):
    days=base.sessions(frame);rows=[];old=[]
    for i,(date,a) in enumerate(days[20:],20):
        r={};t=base.simulate_day(date,a,[b for _,b in days[i-20:i]],r)
        if t:
            old.append(t['return_pct'])
            j=r['trade']['entry_t']//5;d=1 if t['side']=='CALL_SIGNAL' else -1
            sl=float(a[j-3:j,2].min() if d==1 else a[j-3:j,1].max())
            r['trade']=execute(a,j,d,sl,a[j,0]+2*(a[j,0]-sl),5,lambda x,y:(x+y)*base.SLIP)
        rows.append(r)
    return rows,round(100*(np.prod([1+x/100 for x in old])-1),4)
def nq(date,a,levels):
    # 09:00–12:00 ET. High and low of each completed reference session.
    op=a[0,0];norm=lambda p:round(100*(p/op-1),5)
    day=dict(date=date,levels={k:norm(v) for k,v in levels.items()},points=[[0,0]]+[[i+1,norm(x)] for i,x in enumerate(a[:,3])],trade=None,checks=[])
    used=set();pending=None
    for i in range(120):
        o,h,l,c=a[i,:4];hits=[]
        for k,p in levels.items():
            if k in used:continue
            if (h>p if k.endswith('H') else l<p):
                used.add(k)
                if (c<p if k.endswith('H') else c>p):hits.append(k)
        if hits:
            if len({k[-1] for k in hits})!=1:pending=None;continue
            key=hits[0];d=-1 if key.endswith('H') else 1
            pending=(i,d,key);day['checks'].append(dict(t=i+1,label='Sweep · '+key))
        if pending is None:continue
        s,d,key=pending
        if i-s>15:pending=None;continue
        if i<s+2:continue
        if not (l>a[i-2,1] and c>o if d==1 else h<a[i-2,2] and c<o):continue
        j=i+1;entry=a[j,0];sl=a[s:j,2].min() if d==1 else a[s:j,1].max()
        if d*(entry-sl)<=0:pending=None;continue
        # Both tests share exactly the same signal, swing and execution.
        targets={k:p for k,p in levels.items() if k not in used and d*(p-entry)>0 and (k.endswith('H') if d==1 else k.endswith('L'))}
        name=min(targets,key=lambda k:abs(targets[k]-entry)) if targets else None
        fee=lambda x,y:.75 # 0.25 points per side plus 0.25 round trip assumed fees
        day['trade']=execute(a,j,d,sl,entry+2*(entry-sl),1,fee)
        day['liquidity']=execute(a,j,d,sl,targets[name],1,fee) if name else None
        day['pool']=name
        day['checks'].append(dict(t=j,label='FVG · '+('Long' if d==1 else 'Short')))
        break
    return day
def futures(yf):
    now=pd.Timestamp.now(tz=NY);parts=[];errors=[]
    for n in range(4):
        end=now-pd.Timedelta(days=7*n);start=end-pd.Timedelta(days=7)
        try:
            f=yf.Ticker('NQ=F').history(start=int(start.timestamp()),end=int(end.timestamp()),interval='1m',prepost=True,auto_adjust=False,raise_errors=True,timeout=25)
            if not f.empty:parts.append(f.tz_convert(NY))
        except Exception as e: errors.append(type(e).__name__)
        time.sleep(.5)
    if not parts:return [],dict(errors=errors)
    f=pd.concat(parts).sort_index();f=f[~f.index.duplicated(keep='last')][['Open','High','Low','Close']].dropna()
    rows=[];skipped={};partial={}
    for dt in pd.date_range(now.normalize()-pd.Timedelta(days=27),now.normalize(),freq='D'):
        if dt.weekday()>4 or dt+pd.Timedelta(hours=12)>now:continue
        date=str(dt.date());ref=dt-pd.Timedelta(days=1)
        def window(start,end):
            return f.reindex(pd.date_range(start,end,freq='min',inclusive='left')).to_numpy()
        asia=window(ref+pd.Timedelta(hours=20),dt);lon=window(dt+pd.Timedelta(hours=2),dt+pd.Timedelta(hours=5));a=window(dt+pd.Timedelta(hours=9),dt+pd.Timedelta(hours=12))
        counts=[int(np.isfinite(b).all(axis=1).sum()) for b in (asia,lon,a)]
        if counts[0]<239 or counts[1:]!=[180,180]:skipped[date]=counts;continue
        if counts[0]==239:
            idx=int(np.where(~np.isfinite(asia).all(axis=1))[0][0])
            partial[date]=str((ref+pd.Timedelta(hours=20,minutes=idx)).time())
            asia=asia[np.isfinite(asia).all(axis=1)]
        levels={'Asia H':asia[:,1].max(),'Asia L':asia[:,2].min(),'London H':lon[:,1].max(),'London L':lon[:,2].min()}
        rows.append(nq(date,a,levels))
    return rows,dict(errors=errors,skipped=skipped,asia_missing=partial,minutes=len(f))
def metrics(rows):
    t=[r['trade'] for r in rows if r['trade']];eq=peak=1.;dd=0
    for x in t:
        assert 0<x['minutes']<=60 and x['exit'] in ('TIME','TP','SL')
        eq*=1+x['return_pct']/100;peak=max(peak,eq);dd=max(dd,1-eq/peak)
    return dict(days=len(rows),n=len(t),wins=sum(bool(x['R']>0) for x in t),r=round(sum(x['R'] for x in t),3),net=round((eq-1)*100,4),dd=round(dd*100,4),avg_min=round(sum(x['minutes'] for x in t)/len(t),1) if t else None,**{k:sum(x['exit']==k for x in t) for k in ['TP','SL','TIME']})
def test():
    a=np.tile([100.,101.,99.,100.],(180,1));fee=lambda x,y:0
    assert execute(a,1,1,99,101,1,fee)['exit']=='SL'
    assert execute(a,1,-1,102,98,1,fee)['minutes']==60
    a[0]=[100,101,96,100];a[1]=[100,104,99,103];a[2]=[103,105,102,104];a[3]=[104,106,103,105]
    r=nq('test',a,{'Asia L':97,'London H':106})
    assert r['trade']['entry_t']==3 and r['liquidity']['exit']=='TP' and r['trade']['exit']=='TIME'
    b=200-a[:,[0,2,1,3]];r=nq('test',b,{'Asia H':103,'London L':94})
    assert r['liquidity']['exit']=='TP' and r['trade']['side']=='PUT_SIGNAL'
if __name__=='__main__':
    test()
    import yfinance as yf
    frame=yf.Ticker('QQQ').history(period='60d',interval='5m',auto_adjust=False,prepost=False,raise_errors=True,timeout=30)
    q,old=qqq(frame);f,quality=futures(yf)
    run=os.environ['GITHUB_RUN_ID']+'-'+os.environ['GITHUB_RUN_ATTEMPT']
    root=Path(__file__).parent;folder=root/'archive'/run;folder.mkdir(parents=True,exist_ok=True)
    data={'V6':q,'S1':[{k:v for k,v in x.items() if k!='liquidity'} for x in f],'S2':[{**x,'trade':x.get('liquidity')} for x in f]}
    report=dict(run=run,source=os.environ['GITHUB_SHA'],previous_qqq_pct=old,quality=quality,results={})
    for key,rows in data.items():
        report['results'][key]=metrics(rows)
        (folder/(key+'.json')).write_text(json.dumps(rows,allow_nan=False,separators=(',',':')))
    out=json.dumps(report,indent=2,allow_nan=False);print(out)
    (folder/'summary.json').write_text(out);(root/'targets.json').write_text(out)
