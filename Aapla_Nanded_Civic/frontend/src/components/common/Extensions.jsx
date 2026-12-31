import {useUiText} from '../../i18n/language';
import React,{useState,useEffect} from 'react'
import {apiRequest,post} from '../../services/api'

const card='bg-white border border-slate-200 rounded-xl p-5 space-y-3 text-sm text-slate-700 break-words'
const btn='rounded-lg px-3 py-2 bg-teal-700 text-white text-xs font-semibold hover:bg-teal-800 disabled:opacity-50'
const field='p-2 border border-slate-300 rounded-lg bg-white max-w-full'
const warning='rounded-lg border border-amber-300 bg-amber-50 p-3 text-amber-900'
const date=x=>x?new Date(/Z$|[+-]\d\d:\d\d$/.test(x)?x:x+'Z').toLocaleString('en-IN'):'Pending'
const base='/extensions/'
export function History({items=[]}){
 return items.map(h=><p className="border-l-2 border-teal-600 pl-3 text-xs" key={h.key}>{date(h.at)} · {h.reason} → <b>{h.owner}</b> · Previous deadline {date(h.previous)} · {h.intervention?'Human intervention required':'Next deadline '+date(h.deadline)}</p>)
}
export function Extensions({page}){
 const text=useUiText();
 const [data,set]=useState(null),[error,fail]=useState(''),[busy,lock]=useState(false)
 const [filter,search]=useState('')
 async function load(){try{set(await apiRequest(base+page))}catch(e){fail(e.message)}}
 useEffect(()=>{load();const id=setInterval(load,30000);return()=>clearInterval(id)},[page])
 async function send(path,body){lock(true);fail('');try{await post(base+path,body)}catch(e){fail(e.message)}finally{await load();lock(false)}}
 const update=(c,action,extra={})=>send('board/'+c.id,{version:c.version,action,...extra})
 return <section className="space-y-4 mb-5">
 <div className={card}><div className="flex justify-between items-center gap-2"><h2 className="font-bold text-lg text-slate-900">{text({board:'Department workload',privacy:'My privacy centre',security:'AI permissions & blocked actions'}[page])}</h2>
 <button className={btn} onClick={()=>{fail('');load()}}>Refresh</button></div>
 {error&&<p role="alert" className={warning}>{error}</p>}
 {!data&&!error&&<p>Loading…</p>}
 {data&&page==='board'&&<><p>{data.cases.length} open · {data.cases.filter(c=>c.history.length).length} escalated · {data.cases.filter(c=>c.intervention||c.urgent||c.tasks.some(t=>t.status==='Senior review')).length} need attention</p>
 <input className={field+' w-full'} value={filter} onChange={e=>search(e.target.value)} placeholder="Filter by reference, team, category or escalation level"/></>}
 </div>
 {data&&page==='security'&&<>
 <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">{data.agents.map(a=><div className={card} key={a.name}><b>{a.name}</b><p>Allowed to {a.right} only</p>
 <button disabled={busy||a.locked} className={btn} onClick={()=>send('security/'+a.name+'?enabled='+!a.enabled,{})}>{a.locked?'Mandatory safeguard':a.enabled?'Pause agent':'Resume agent'}</button></div>)}</div>
 <div className={card}><h3 className="font-bold">{data.total} blocked actions · latest 100</h3><p>Only time, agent, attempted action and reason appear here. Drafts and filings are checked separately.</p>
 {data.blocks.map((b,i)=><div key={i} className="border-t pt-2"><b>{b.agent}</b> · {b.reason} <small>{date(b.at)}</small></div>)}</div></>}
 {data&&page==='board'&&<>
 <details className={card}><summary className="font-semibold cursor-pointer">Recurring problems · {data.patterns.length} nearby groups</summary>
 <p>Same category and locality within 150 m of the first report. A new episode requires a separate incident after a confirmed repair and more than 72 hours from the episode start.</p>
 {data.patterns.map((p,i)=><article key={i} className="border-t py-3 space-y-2"><b>{p.area} · {p.category} · {p.episodes} episode(s)</b>
 <p>{p.episodes>1?'Possible recurring fault. Review repair quality and inspect '+(/pipe|water|road/i.test(p.category)?'underground pipes, drainage and road foundation':'local infrastructure and maintenance history')+'. Nearby reports may have different causes.':'Multiple reports alone do not show that the problem returned.'}</p>
 {p.records.map(r=><p className="text-xs" key={r.ref}>{r.ref} · {r.location} · {r.date} · {r.repair?'Resolved '+date(r.repair):'No confirmed repair date'}</p>)}</article>)}</details>
 {data.cases.filter(c=>[c.ref,c.department,c.category,c.queue,...c.tasks.map(t=>t.department)].join(' ').toLowerCase().includes(filter.toLowerCase())).map(c=><article className={card} key={c.id}>
 <div className="flex flex-wrap justify-between gap-2"><h3 className="font-semibold">{c.category} · {c.status}</h3><strong className="text-teal-700">{text(c.queue)}</strong></div>
 <p className="text-xs">{c.ref} · Filed {date(c.created)}</p>
 <p>Lead <b>{c.department}</b> · Due {date(c.deadline)}</p>
 {(c.intervention||c.urgent)&&<p className={warning}>Human intervention required{c.urgent?' · Urgent case awaiting a reply':''}</p>}
 {c.reply&&<p>{c.reminded?'Reminder sent. Silence keeps this case open.':'Reply reminder due '+date(c.reply)}</p>}
 <History items={c.history}/>
 {c.tasks.map(t=><div key={t.id} className="rounded-lg border p-3 space-y-2">
 <p><b>#{t.id} {text(t.title)}</b> · {t.status} {t.requires.length>0&&' · Depends on '+t.requires.map(i=>'#'+i).join(', ')}</p>
 <p>{text(t.department)} · {t.senior||t.status==='Senior review'?'Senior officer':'Duty officer'} · Due {date(t.deadline)}</p>
 {t.history.map((h,i)=><p className="text-xs" key={i}>{date(h.at)} · {h.origin} → {h.target} · {h.action}</p>)}
 {t.status==='Senior review'?<div className={warning}>Transfer loop stopped. Senior officer owns the review. {data.admin&&<button className={btn} onClick={()=>update(c,'takeover',{task:t.id})}>Accept responsibility</button>}</div>:
 t.status!=='Done'&&(data.admin||data.team===t.department&&!t.senior)&&<div className="flex flex-wrap gap-2">
 <button className={btn} disabled={busy||t.status!=='Ready'} onClick={()=>update(c,'finish',{task:t.id})}>Mark complete</button>
 {!t.senior&&<select className={field} value="" onChange={e=>update(c,'transfer',{task:t.id,department:e.target.value})}><option value="" disabled>Transfer to…</option>{data.departments.filter(d=>d!==t.department).map(d=><option key={d}>{d}</option>)}</select>}</div>}</div>)}
 {c.lead&&c.status!=='Officer Verified'&&<details><summary className="cursor-pointer font-semibold text-teal-700">Add linked task</summary><form className="flex flex-wrap items-center gap-2 mt-3" onSubmit={e=>{e.preventDefault();const v=new FormData(e.currentTarget);update(c,'add',{title:v.get('title'),department:v.get('department'),hours:+v.get('hours'),requires:v.getAll('needs').map(Number)})}}>
 <select className={field} name="title">{['Inspect site','Repair pipe','Restore road','Inspect streetlight','Clear debris','Verify safety'].map(x=><option key={x} value={x}>{text(x)}</option>)}</select>
 <select className={field} name="department" defaultValue={c.department}>{data.departments.map(x=><option key={x}>{x}</option>)}</select>
 <label>Hours <input required className={field+' w-20'} type="number" min="1" max="8760" defaultValue="24" name="hours"/></label>
 {c.tasks.map(t=><label key={t.id}><input name="needs" type="checkbox" value={t.id}/> Wait for #{t.id}</label>)}
 <button disabled={busy} className={btn}>Add task</button></form></details>}
 {data.simulate&&<div className="flex flex-wrap items-center gap-2 border-t pt-3 text-xs">Preview clock · {date(c.now)} {[1,24,72].map(hours=><button disabled={busy} className={btn} key={hours} onClick={()=>update(c,'simulate',{hours})}>+{hours} h</button>)}</div>}
 </article>)}</>}
 {data&&page==='privacy'&&<>
 <div className={card}><h3 className="font-bold">Account and visibility</h3><p>{Object.values(data.profile).filter(Boolean).join(' · ')}</p>
 <p>{data.cases.filter(c=>c.protected).length} of {data.cases.length} reports have identity masking. Details inside your description and photographs can still identify you. Public tracking shows status, priority and deadline to anyone with your reference.</p>
 <p>Policy checks set routing and deadlines. Local analysis can compare nearby reports, retrieve synthetic examples and estimate delays. Officers review evidence before you decide. Blocked-action counts exclude your identity.</p>
 </div>
 {data.cases.map(c=><details className={card} key={c.ref}><summary className="cursor-pointer font-semibold">{c.ref} · {c.protected?'Identity masked':'Name on case'} · {c.status}</summary>
 <p>Previous lead teams · {c.prior.join(", ")||"None recorded"}</p><p>Routing and follow-up · {c.department} · {c.queue}{c.worker?' · Assigned field worker':''}</p>
 <p>Linked task teams · {c.teams.join(', ')||'None'}</p>
 <p>Policy version {c.policy} · {c.memory} historical references · {c.forecast?"Delay estimate available":"No active delay estimate"}</p><p>{c.answers} policy answers · {c.photos} private images including earlier submissions · {c.location?'Location saved':'No pin'}</p>
 <p>{c.aggregate?'Eligible for grouped public map counts when the area threshold is met.':'Excluded from public map counts.'} Photo comparisons use visual fingerprints and available time and location signals.</p>
 <History items={c.history}/>
 <p>Notification and routing deliveries</p>{c.messages.length?c.messages.map((m,i)=><p key={i}>{m.channel} · {m.state} × {m.count}</p>):<p>No delivery recorded.</p>}</details>)}
 <details className={card}><summary className="cursor-pointer font-semibold">Recent processing activity · latest 100</summary>{data.receipts.map((r,i)=><p key={i}>{date(r.at)} · {r.purpose}</p>)}</details>
 </>}
 </section>
}
export function EvidenceReview({item}){
 if(!item.evidenceChecks?.length)return null
 return <div className={warning}><b>Human review · {item.category}</b><ul className="list-disc pl-5 my-2">{item.evidenceChecks.map((x,i)=><li key={i}>{x}</li>)}</ul>Compare the reported issue with both views. Request more evidence if uncertain. A visual match or metadata alone cannot establish fraud or repair.</div>
}
