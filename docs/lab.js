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
 window.activeTrial=v;
 setReplayData({...raw,updated:data.run+'-'+v.id,days});
 $('tradecount').textContent=v.all.n;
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
})().catch(e=>{console.warn(e);$('trial-note').textContent='Versionsarchiv gerade nicht erreichbar. Basis-Replay nutzen.';loadReplay()});
