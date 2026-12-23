(async()=>{
const base='https://raw.githubusercontent.com/hak7ov/AI-Trading-Tower/main/tower/';
async function read(path){const res=await fetch(base+path);if(!res.ok)throw Error(path);return res.json()}
const data=await read('versions.json?time='+Date.now()),path='archive/'+data.run+'/';
const raw=await read(path+'replay.json');
const root=$('trials'),table=node('table','bt-table'),header=node('tr','');
for(const title of ['Replay','Trades','Treffer','Entwicklung','Prüfung','Gesamt','Max. Rückgang'])header.append(node('th','',title));
table.append(header);let seq=0;
async function choose(v){
 const n=++seq;$('trial-note').textContent='Lade V'+v.id+' …';
 const log=await read(path+'V'+v.id+'.json');if(n!==seq)return;
 const days=raw.days.map((d,i)=>{const a=log.days[i];if(d.date!==a.date)throw Error('Datum');return {...d,...a}});
 window.activeTrial=v;labels.get('Noise Band').querySelector('b').textContent='Noise Band';
 setReplayData({...raw,updated:data.run+'-'+v.id,days});
 syncTrial();$('fixed-rule').textContent='';document.querySelectorAll('#fixed button').forEach(b=>b.setAttribute('aria-pressed','false'));
 $('trial-note').textContent='V'+v.id+' · '+v.title+(v.parent?' · Basis V'+v.parent:'')+' · '+v.trail_exits+' Trailing-Exits';
 $('trial-label').textContent='V'+v.id+' · QQQ';
 table.querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',String(b.textContent==='V'+v.id)));
 $('segments').textContent=Object.entries(v.groups).map(([k,a])=>({morning:'Bis 12 Uhr',late:'Nach 12 Uhr',call:'CALL',put:'PUT'}[k])+' · '+a.wins+'/'+a.n+' gewonnen · '+signed(a.net)).join('   |   ');
}
for(const v of data.versions){
 const row=node('tr',''),cell=node('td',''),b=node('button','rp-button','V'+v.id);b.onclick=()=>choose(v).catch(()=>$('trial-note').textContent='Archiv konnte nicht geladen werden.');cell.append(b);row.append(cell);
 for(const x of [v.all.n,v.all.wins,signed(v.train.net),signed(v.hold.net),signed(v.all.net),v.all.dd.toFixed(2)+' %'])row.append(node('td','',String(x)));
 table.append(row)
}
root.replaceChildren(table);
$('periods').textContent=data.first+' – '+data.last+' · '+data.train_days+' Entwicklungstage · '+data.test_days+' Prüftage ab '+data.split+' · Auswahl V'+data.pick+' nach Rendite abzüglich Rückgang in der Entwicklung.';
$('archive').href='https://github.com/hak7ov/AI-Trading-Tower/tree/main/tower/'+path;
await choose(data.versions[0]);
async function fixed(){
 const report=await read('targets.json?time='+Date.now()),folder='archive/'+report.run+'/';
 $('fixed-archive').href='https://github.com/hak7ov/AI-Trading-Tower/tree/main/tower/'+folder;
 const t=node('table','bt-table'),h=node('tr','');
 for(const k of ['Replay','Markt','Tage','Trades','Gewonnen','Ziel / SL / Zeit','Ø Min.','Summe R'])h.append(node('th','',k));
 t.append(h);$('target-table').replaceChildren(t);
 const rules={V6:'QQQ · Noise Band mit 2R',S1:'NQ · Session-Sweep und FVG mit 2R',S2:'NQ · Session-Sweep und FVG bis zum nächsten Liquiditätsziel'};
 async function pick(id){
  const n=++seq,days=await read(folder+id+'.json');if(n!==seq||!days.length)return;
  const a=report.results[id],title=rules[id];
  window.activeTrial={id,title,all:a,rules:{}};
  const key=report.run+'-'+id;
  if(replay.updated!==key){replay.day=null;setReplayData({mode:'NORMALIZED_QQQ_HISTORICAL_REPLAY',updated:key,days})}
  syncTrial();$('trial-label').textContent=id+' · '+(isNQ()?'NQ':'QQQ');
  $('fixed-rule').textContent=title+' · '+days[0].date+' – '+days.at(-1).date+' · '+a.net.toFixed(2)+' % Basiswert · max. Rückgang nach geschlossenen Trades '+a.dd.toFixed(2)+' %';
  $('trial-note').textContent='V1–V5 · Ältere QQQ-Tests mit Trailing-Stop';$('segments').textContent='';
  document.querySelectorAll('#fixed button,#trials button').forEach(b=>b.setAttribute('aria-pressed',String(b.textContent===id)));
  for(const [name,el] of labels){if(name==='Noise Band')el.querySelector('b').textContent=isNQ()?'Sweep · '+id:'Noise Band';}
 }
 for(const [id,a] of Object.entries(report.results)){
  const tr=node('tr',''),td=node('td',''),b=node('button','rp-button',id);b.disabled=!a.days;
  b.onclick=()=>pick(id).catch(()=>$('fixed-rule').textContent='Archiv nicht erreichbar');td.append(b);tr.append(td);
  for(const x of [id==='V6'?'QQQ':'NQ',a.days,a.n,a.wins,[a.TP,a.SL,a.TIME].join(' / '),a.avg_min??'–',a.n?a.r.toFixed(2):'–'])tr.append(node('td','',String(x)));
  t.append(tr)
 }
 $('fixed-note').textContent='V6 · Noise Band 2R  /  S1 · Sweep 2R  /  S2 · Liquiditätsziel. '+Object.keys(report.quality.skipped||{}).length+' NQ-Tage ausgeschlossen. An '+Object.keys(report.quality.asia_missing||{}).length+' verwendeten Tagen fehlt eine Asienminute.';
 if(seq===1)await pick('V6')
}
await fixed().catch(()=>$('fixed-note').textContent='Feste Ziele aktuell nicht verfügbar.');

})().catch(e=>{console.warn(e);$('trial-note').textContent='Versionsarchiv gerade nicht erreichbar. Basis-Replay nutzen.';loadReplay()});
