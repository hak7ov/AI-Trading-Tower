"""One fixed chronological split. Never tune on the final third."""
from pathlib import Path
import json, os, hashlib
import numpy as np

def stats(rows):
    x=[t['return_pct'] for t in rows if t]
    eq=peak=1.; dd=0
    for v in x:
        eq*=1+v/100; peak=max(peak,eq); dd=max(dd,100*(1-eq/peak))
    return dict(n=len(x),wins=sum(v>0 for v in x),net=round(100*(eq-1),3),dd=round(dd,3),
                worst=min(x,default=None),mean=round(sum(x)/len(x),4) if x else None)

def archive(data,simulate,report):
    root=Path(__file__).parent
    cut=(len(data)-20)*2//3
    assert cut>=5
    def test(cfg,start,end):
        rows=[]
        for i in range(start,end):
            date,a=data[i]; detail={}
            simulate(date,a,[v for _,v in data[i-20:i]],detail,**cfg)
            assert detail and detail['date']==date
            tr=detail['trade']
            if tr:
                assert tr['entry_t']<tr['exit_t']<=375
                assert detail['checks'][-1]['signal'] and detail['checks'][-1]['t']==tr['entry_t']
            rows.append(dict(date=date,trade=tr,checks=detail['checks']))
        return rows
    def metrics(days):return stats([d['trade'] for d in days])
    versions=[]
    def add(parent,title,**patch):
        cfg=dict(versions[parent-1]['rules']) if parent else {}
        cfg.update(patch)
        rows=test(cfg,20,20+cut); m=metrics(rows)
        versions.append(dict(id=len(versions)+1,parent=parent,title=title,rules=cfg,train=m,days=rows))
    def best():
        valid=[v for v in versions if v['train']['n']>=max(3,versions[0]['train']['n']*.6)]
        return max(valid,key=lambda v:v['train']['net']-v['train']['dd'])['id'] if valid else 1
    add(0,'Noise Band · Basis')
    add(1,'Zweiter 5-Minuten-Schluss bestätigt den Ausbruch',confirm=True)
    add(best(),'Letzter Einstieg um 12 Uhr ET',early=True)
    add(best(),'Trailing ab 0,5 ATR statt 4 ATR',trail=.5)
    add(1,'Neustart ab V1 · Volumen über dem Median der letzten 20 Sitzungen zur selben Uhrzeit',volume=True)
    pick=best()
    for v in versions:
        hold=test(v['rules'],20+cut,len(data)); v['hold']=metrics(hold)
        v['days']+=hold; v['all']=metrics(v['days'])
        trades=[d['trade'] for d in v['days'] if d['trade']]
        v['groups']={k:stats([t for t in trades if pred(t)]) for k,pred in [
            ('morning',lambda t:t['entry_t']<=150),('late',lambda t:t['entry_t']>150),
            ('call',lambda t:t['side']=='CALL_SIGNAL'),('put',lambda t:t['side']=='PUT_SIGNAL')]}
        v['trail_exits']=sum(t['exit']=='TRAIL' for t in trades)
    assert versions[0]['all']['net']==report['net_return_pct']
    assert [d['trade']['return_pct'] for d in versions[0]['days'] if d['trade']]==[t['return_pct'] for t in report['trade_log']]
    digest=hashlib.sha256(b''.join(d.encode()+a.astype('<f8').tobytes() for d,a in data)).hexdigest()
    run=os.getenv('GITHUB_RUN_ID','local')+'-'+os.getenv('GITHUB_RUN_ATTEMPT','1')
    out=root/'archive'/run;out.mkdir(parents=True,exist_ok=True)
    for v in versions:
        (out/f"V{v['id']}.json").write_text(json.dumps(v,ensure_ascii=False,allow_nan=False))
    result=dict(run=run,source=os.getenv('GITHUB_SHA'),data_hash=digest,updated=report['updated'],first=data[20][0],split=data[20+cut][0],last=data[-1][0],train_days=cut,test_days=len(data)-20-cut,pick=pick,versions=[{k:x for k,x in v.items() if k!='days'} for v in versions],cost_bps_per_side=1,selection='train net minus closed drawdown, min 3 trades and 60% of V1 count, tie earliest; exploratory ETF proxy')
    text=json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)
    (out/'summary.json').write_text(text);(root/'versions.json').write_text(text)
    (out/'replay.json').write_bytes((root/'qqq_replay.json').read_bytes())
    print(text)
