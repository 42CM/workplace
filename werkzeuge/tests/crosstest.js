// Kontakte, Projekte, Board und Heute gegen die Datenbank: Zufällige Änderungen (anlegen, umbenennen, umhängen, zusammenführen, löschen, zurücknehmen),
// danach muss jede Ansicht dasselbe sagen wie die Datenbank: Kunden, Beteiligte, Status, Aufgaben, Pakete, Termine und die Zahlen dazu.
// node crosstest.js <url> <arbeitsordner> <ergebnisordner> [startwert] [änderungen]      gleicher Startwert, gleiche Reihenfolge
const {chromium}=require("playwright"),fs=require("fs");const [URL_,,,SEED="1",N="60"]=process.argv.slice(2);
let s=+SEED;const rnd=()=>{s=(s*1103515245+12345)%2147483648;return s/2147483648},pick=L=>L[Math.floor(rnd()*L.length)];
(async()=>{const b=await chromium.launch(),p=await b.newPage({viewport:{width:1500,height:950},locale:"de-DE",timezoneId:"Europe/Berlin"});const errs=[];p.on("pageerror",e=>errs.push(e.message));
await p.goto(URL_);await p.waitForFunction(()=>{try{return !!S&&!!S.app}catch(_){return false}},null,{timeout:60000});await p.evaluate(()=>{dlgCloseNow();document.querySelector("#wiz").classList.remove("on")});
const post=async(u,d)=>{const r=await fetch(URL_+u,{method:"POST",headers:{"X-Cockpit":"1","Content-Type":"application/json"},body:JSON.stringify(d||{})});const j=await r.json().catch(()=>({}));return {st:r.status,...j}};
const rows=async t=>(await post("/api/v3/kern/rows",{typ:t})).rows,day=n=>new Date(Date.now()+n*864e5).toLocaleDateString("sv-SE");
const drag=new Set(),known=new Set();let bad=0,hist=[],refused={};
const say=(k,d)=>{const key=k+"|"+JSON.stringify(d);if(known.has(key))return;known.add(key);bad++;console.log("FEHLER "+k+" · "+JSON.stringify(d).slice(0,600)+"\n    nach: "+hist.slice(-3).join(" → "))};
const eq=(k,a,b,x)=>{const A=[...a].sort(),B=[...b].sort();if(JSON.stringify(A)!==JSON.stringify(B))say(k,{wo:x,nurLinks:A.filter(v=>!B.includes(v)),nurRechts:B.filter(v=>!A.includes(v)),n:[A.length,B.length]})};
async function check(){const [P,A,Pe,O,T]=[await rows("projekt"),await rows("aufgabe"),await rows("person"),await rows("organisation"),await rows("termin")];
 const V=await p.evaluate(async()=>{await load(true);const L=await API("/api/v2/wp/list",{}),k=await API("/api/v3/kontakte",{}),c=await API("/api/v3/contracts",{});go("board");ACT.bView("datum");await new Promise(r=>setTimeout(r,150));const hd=+((document.querySelector("#head").innerText.match(/(\d+) von anderen/)||[0,0])[1]),ho=allTasks().filter(t=>dayGroup(t)==="hold").length;return {head:hd,hold:ho,me:["Alex Beispiel"],all:allTasks().map(t=>({id:t.tid||t.id,pkg:t.pkg||"",text:t.text,project:taskProj(t),kunde:taskKunde(t),who:t.who||"",wait:!!t.wait,col:t.col,due:t.due||"",kb:t.wait?"":kbCol(t)})),today:todayItems().filter(x=>x.tid||x.pkg).map(x=>x.tid||x.pkg),kunden:S.kunden.map(k=>({n:k.name,p:k.proj.map(x=>({n:x.name,t:x.todos,s:x.status})),pe:k.people.map(x=>x.name)})),list:L.projects.map(x=>({n:x.name,k:x.kunde,o:x.open,s:x.status,next:x.next&&x.next.title})),people:k.people.map(x=>({n:x.name,o:x.org,p:x.projekte.map(y=>y.name||y),s:x.status})),orgs:k.orgs.map(x=>({n:x.name,pe:x.personen,pr:x.projekte})),ctr:c.projects.map(x=>({n:x.project,k:x.client,s:x.status})),up:Object.values(S.calev||{}).flat().concat(S.todays||[]).map(e=>[e.title,e.project||""])}});
 const open=A.filter(x=>!x.geloescht&&["offen","in Arbeit","wartet"].includes(x.status)),byName=Object.fromEntries(P.map(x=>[x.name,x]));
 const OWN=(O.find(o=>o.art==="intern")||{}).name;
 eq("Projekte: Datenbank/Liste",P.map(x=>x.name+"/"+x.kunde),V.list.map(x=>x.n+"/"+x.k));
 eq("Projekte: Datenbank/Kunden",P.filter(x=>OWN!==x.kunde&&x.phase!=="Abgeschlossen").map(x=>x.name+"/"+x.kunde),V.kunden.flatMap(k=>k.p.map(x=>x.n+"/"+k.n)));
 eq("Kontakte: Personen",Pe.map(x=>x.name+"/"+x.organisation+"/"+x.status),V.people.map(x=>x.n+"/"+x.o+"/"+x.s));
 eq("Kontakte: Organisationen",O.map(x=>x.name),V.orgs.map(x=>x.n));
 for(const o of V.orgs){const n=P.filter(x=>x.kunde===o.n).length,m=Pe.filter(x=>x.organisation===o.n||x.weitere.some(w=>w.startsWith(o.n))).length;if(n!==o.pr)say("Organisation: Zahl Projekte",{o:o.n,db:n,seite:o.pr});if(m!==o.pe)say("Organisation: Zahl Personen",{o:o.n,db:m,seite:o.pe})}
 for(const x of V.ctr)if(byName[x.n]&&x.k!==byName[x.n].kunde)say("Controlling: Kunde",[x,byName[x.n].kunde]);
 const live=new Set(P.map(x=>x.name)),pn=new Set(Pe.map(x=>x.name));
 for(const t of V.all){if(t.project&&!live.has(t.project))say("Board nennt fehlendes Projekt",t);if(t.project&&byName[t.project]&&byName[t.project].kunde!==t.kunde)say("Board: Kunde der Aufgabe",[t,byName[t.project].kunde]);if(t.who&&!t.who.split(/, ?/).every(n=>pn.has(n)))say("Board nennt fehlende Person",t)}
 const dup=V.all.map(t=>t.id).filter((x,i,L)=>L.indexOf(x)!==i);if(dup.length)say("Aufgabe doppelt im Board",dup);
 for(const x of P){const v=await post("/api/v3/plan",{op:"view",project:x.name}),w=await post("/api/v2/wp/view",{name:x.name,project:x.name});if(!v.ok||!w.ok){say("Projekt lässt sich nicht öffnen",[x.name,v.error,w.error]);continue}
  const L=V.list.find(y=>y.n===x.name)||{},label=v.project.status,ruht=label==="Pausiert"||label==="Abgeschlossen",db=open.filter(t=>t.projekt===x.name).map(t=>t.id),plan=["open","active","waiting"].flatMap(c=>v.board.tasks[c]).map(t=>t.id);
  eq("Aufgaben: Datenbank/Projekt-Board",open.filter(t=>t.projekt===x.name&&!t.macht.length).map(t=>t.id),plan,x.name);if(!ruht){eq("Aufgaben: Datenbank/Board",db,V.all.filter(t=>t.project===x.name&&!t.pkg).map(t=>t.id),x.name)}
  eq("Beteiligte: Datenbank/Projekt",x.beteiligte,v.people.filter(q=>!q.ends_on||q.ends_on>=day(0)).map(q=>q.name),x.name);
  eq("Beteiligte: Datenbank/Kontakte",x.beteiligte,V.people.filter(q=>q.p.includes(x.name)).map(q=>q.n),x.name);
  eq("Beteiligte: Datenbank/Überblick",x.beteiligte,(w.people||[]).filter(q=>q.src!=="kunde"||x.beteiligte.includes(q.name)).map(q=>q.name).filter(n=>x.beteiligte.includes(n)),x.name);
  if(new Set([label,L.s,w.status,(V.ctr.find(y=>y.n===x.name)||{s:label}).s,(V.kunden.flatMap(k=>k.p).find(y=>y.n===x.name)||{s:label}).s]).size>1)say("Status verschieden",{p:x.name,plan:label,liste:L.s,ueberblick:w.status,ctr:(V.ctr.find(y=>y.n===x.name)||{}).s,kunden:(V.kunden.flatMap(k=>k.p).find(y=>y.n===x.name)||{}).s});
  if(new Set([x.kunde,v.project.kunde,w.kunde]).size>1)say("Kunde verschieden",[x.name,x.kunde,v.project.kunde,w.kunde]);
  const wo=open.filter(t=>t.projekt===x.name&&!t.macht.length).length,al=open.filter(t=>t.projekt===x.name).length,ku=(V.kunden.flatMap(k=>k.p).find(y=>y.n===x.name)||{}).t;if(ku!==undefined&&L.o!==ku)say("Zahl offen: Alle Projekte/Kunden",[x.name,L.o,ku]);if(L.o!==wo)say("Zahl offen: Liste/Datenbank",[x.name,L.o,wo,al]);
  const pk=v.packages.filter(a=>["open","active","waiting"].includes(a.status)),want=pk.filter(a=>!open.some(t=>v.board.tasks.open.concat(v.board.tasks.active,v.board.tasks.waiting).some(q=>q.id===t.id&&q.package===a.name)));if(!ruht)eq("Pakete ohne Aufgabe: Projekt/Board",want.map(a=>a.name),V.all.filter(t=>t.project===x.name&&t.pkg).map(t=>t.text),x.name);
  for(const a of pk)if(a.responsible&&!pn.has(a.responsible))say("Paket nennt fehlende Person",a.name)}
 const proj=n=>byName[n]&&!["Pausiert"].includes((V.list.find(y=>y.n===n)||{}).s);
 const late=new Set(open.filter(t=>t.geplant>day(0)||t.bekommt.length&&t.projekt).map(t=>t.id));eq("Heute: Fälliges aus dem Board",V.all.filter(t=>!t.wait&&t.col!=="hold"&&t.due&&t.due<=day(0)&&!late.has(t.id)).map(t=>t.id),V.today.filter(id=>{const t=V.all.find(y=>y.id===id);return !late.has(id)&&(!t||(t.due&&t.due<=day(0)))}));
 const fr=open.filter(t=>t.status!=="wartet"&&!t.macht.length&&t.frist&&t.frist<=day(0)&&!late.has(t.id)&&(!t.projekt||proj(t.projekt)&&(V.list.find(y=>y.n===t.projekt)||{}).s!=="Abgeschlossen")).map(t=>t.id);eq("Heute: Fälliges aus der Datenbank",fr,V.today.filter(id=>/^A-/.test(id)&&!late.has(id)&&(V.all.find(y=>y.id===id)||{}).due));
 for(const t of T.filter(t=>t.projekt&&t.beginn.slice(0,10)>=day(0)&&t.beginn.slice(0,10)<=day(5)))if(V.up.some(e=>e[0]===t.titel&&e[1]!==t.projekt))say("Kalender nennt anderes Projekt",[t.titel,t.projekt,V.up.filter(e=>e[0]===t.titel)]);
 for(const t of open){const v=V.all.find(q=>q.id===t.id);if(!v)continue;const w=t.status==="wartet"||t.macht.length>0;if((v.wait||v.col==="hold")!==w)say("Wartet: Datenbank/Board",[t.id,t.status,t.macht,v]);if(t.macht.length&&t.status==="offen"&&!drag.has(t.id))say("Andere Person, aber offen",[t.id,t.macht]);if((t.macht.concat(t.bekommt)).some(n=>V.me.includes(n)))say("Ich warte auf mich",[t.id])}
 if(V.head!==V.hold)say("Zahl erwartet: Kopf/Liste",[V.head,V.hold]);
 if(errs.length)say("JS-Fehler",errs.splice(0))}
const undo=async()=>{const st=await post("/api/v3/kern/status"),L=(st.protokoll||[]).filter(x=>x.geht&&!x.zurueck).slice(0,6),x=pick(L);if(!x)return;hist.push("RÜCK "+x.text);const r=await post("/api/v3/kern/do",{op:"undo",typ:x.typ,nr:x.nr});return r};
const NAMES=["Ida","Tom","Lea","Max","Eva","Ben"],SUR=["Beispielmann","Musterow","Probst","Exempel","Testner"];let c=0;
const kdo=(typ,data,id)=>post("/api/v3/kern/do",{op:"save",typ,id,data});
const OPS={
 async newPerson(){const o=pick(await rows("organisation"));const n=pick(NAMES)+" "+pick(SUR)+(++c);hist.push("neu "+n);return kdo("person",{name:n,organisation:o.name,funktion:"Rolle"+c})},
 async renPerson(){const x=pick(await rows("person"));const n=pick(NAMES)+" "+pick(SUR)+(++c);hist.push(`Person ${x.name}→${n}`);return kdo("person",{name:n},x.id)},
 async movePerson(){const x=pick(await rows("person")),o=pick(await rows("organisation"));hist.push(`${x.name} zu ${o.name}`);return kdo("person",{organisation:o.name},x.id)},
 async exPerson(){const x=pick(await rows("person"));hist.push(`${x.name} Status`);return kdo("person",{status:x.status==="aktiv"?"ehemalig":"aktiv"},x.id)},
 async delPerson(){const x=pick(await rows("person"));hist.push(`lösche Person ${x.name}`);return post("/api/v3/kern/do",{op:"delete",typ:"person",id:x.id})},
 async merge(){const L=await rows("person"),a=pick(L),b=pick(L);if(a===b)return;hist.push(`führe ${a.name} in ${b.name}`);return post("/api/v3/person/merge",{weg:a.name,bleibt:b.name})},
 async renOrg(){const x=pick(await rows("organisation"));const n="Stadt Neu"+(++c);hist.push(`Org ${x.name}→${n}`);return kdo("organisation",{name:n},x.id)},
 async newOrg(){const n="Gemeinde Frisch"+(++c);hist.push("neu "+n);return kdo("organisation",{name:n,art:"kunde"})},
 async renProj(){const x=pick(await rows("projekt"));const n="Vorhaben"+(++c);hist.push(`Projekt ${x.name}→${n}`);return kdo("projekt",{name:n},x.id)},
 async projKunde(){const x=pick(await rows("projekt")),o=pick(await rows("organisation"));hist.push(`Projekt ${x.name} zu ${o.name}`);return kdo("projekt",{kunde:o.name},x.id)},
 async newProj(){const o=pick(await rows("organisation"));const n="Neuprojekt"+(++c);hist.push("neu "+n+" bei "+o.name);return post("/api/v2/wp/act",{op:"project_new",kunde:o.name,name:n,ziel:"Ziel"})},
 async status(){const x=pick(await rows("projekt")),z=pick(["Idee","Gespräch","Angebot","Beauftragt","In Arbeit","Pausiert","Abgeschlossen"]);hist.push(`Status ${x.name} ${z}`);return post("/api/v3/plan",{op:"status",project:x.name,status:z})},
 async team(){const x=pick(await rows("projekt")),y=pick(await rows("person"));const on=!x.beteiligte.includes(y.name);hist.push(`${y.name} ${on?"an":"von"} ${x.name}`);return post("/api/v2/wp/act",{op:on?"person_add":"person_remove",kunde:x.kunde,name:y.name,funktion:"",project:x.name})},
 async task(){const x=pick(await rows("projekt")),d=pick(["",day(-1),day(0),day(3),day(20)]);hist.push("Aufgabe in "+x.name);const who=rnd()<.4?pick(await rows("person")).name:"";return post("/api/v3/plan",{op:"task_add",project:x.name,text:"Schritt "+(++c),due:d,person:who})},
 async pkg(){const x=pick(await rows("projekt"));const who=rnd()<.5?pick(await rows("person")).id:undefined;hist.push("Paket in "+x.name);return post("/api/v3/plan",{op:"save",project:x.name,table:"work_package",data:{name:"Paket "+(++c),ends_on:pick([null,day(0),day(9)]),...(who?{responsible_id:who}:{})}})},
 async taskInPkg(){const x=pick(await rows("projekt")),v=await post("/api/v3/plan",{op:"view",project:x.name}),a=v.packages&&pick(v.packages);if(!a)return;hist.push("Aufgabe im Paket "+a.name);return post("/api/v3/plan",{op:"task_new",project:x.name,text:"Teil "+(++c),package:a.id,due:pick(["",day(0)])})},
 async delPkg(){const x=pick(await rows("projekt")),v=await post("/api/v3/plan",{op:"view",project:x.name}),a=v.packages&&pick(v.packages);if(!a)return;hist.push("lösche Paket "+a.name);return post("/api/v3/plan",{op:"remove",project:x.name,table:"work_package",id:a.id})},
 async taskMove(){const t=pick(await rows("aufgabe")),x=pick(await rows("projekt"));hist.push(`Aufgabe ${t.id} zu ${x.name}`);return kdo("aufgabe",{projekt:x.name},t.id)},
 async taskWho(){const t=pick(await rows("aufgabe")),y=pick(await rows("person"));hist.push(`Aufgabe ${t.id} macht ${y.name}`);return kdo("aufgabe",{macht:rnd()<.3?"":y.name},t.id)},
 async taskDue(){const t=pick(await rows("aufgabe"));hist.push(`Frist ${t.id}`);return kdo("aufgabe",{frist:pick(["",day(0),day(2)])},t.id)},
 async taskDone(){const x=pick(await rows("projekt")),v=await post("/api/v3/plan",{op:"view",project:x.name}),L=v.board?[...v.board.tasks.open,...v.board.tasks.waiting,...v.board.tasks.done]:[],t=pick(L);if(!t)return;const col=pick(["open","active","waiting","done"]);hist.push(`${t.id} nach ${col}`);drag.add(t.id);return post("/api/v3/plan",{op:"board",project:x.name,kind:"tasks",id:t.id,column:col,before:""})},
 async taskDel(){const t=pick(await rows("aufgabe"));hist.push("lösche "+t.id);return post("/api/v3/kern/do",{op:"delete",typ:"aufgabe",id:t.id})},
 async termin(){const x=pick(await rows("projekt")),y=pick(await rows("person"));hist.push("Termin "+x.name);const n=pick([1,2,3]);return kdo("termin",{titel:"Treffen "+(++c),beginn:day(n)+"T10:00",ende:day(n)+"T11:00",projekt:x.name,teilnehmende:y.name})},
 async delProj(){if(rnd()<.6)return;const x=pick(await rows("projekt"));hist.push("lösche Projekt "+x.name);return post("/api/v2/wp/act",{op:"project_delete",project:x.name})},
 undo,undo2:undo,undo3:undo};
await check();const base=bad;console.log("Ausgangslage",base,"Funde");const t0=Date.now();const cnt={};
for(let i=0;i<+N;i++){const k=pick(Object.keys(OPS));let r;try{r=await OPS[k]()}catch(e){console.log("ABBRUCH "+k+" "+e.message);continue}if(r){cnt[k]=(cnt[k]||0)+(r.st===200?1:0);if(r.st!==200){const m=(r.error||r.st)+"";hist[hist.length-1]+=" (abgelehnt)";const g=k+": "+m.replace(/„[^“]*“/g,"„…“").replace(/\d+/g,"#");if(!refused[g]){refused[g]=1}else refused[g]++;if(r.st>=500)say("Serverfehler",[k,m])}}
 if(i%3===2){await check();console.log("ok     "+(i+1)+" Änderungen geprüft")}}
await check();console.log("Fertig",bad,"Funde",Math.round((Date.now()-t0)/1000)+"s",JSON.stringify(cnt));for(const [k,n] of Object.entries(refused))console.log("  abgelehnt",n,k.slice(0,220));await b.close();process.exit(bad?1:0)})().catch(e=>{console.log("ABBRUCH",e);process.exit(2)});
