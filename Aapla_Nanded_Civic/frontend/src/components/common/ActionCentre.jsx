import {Photo} from './EvidenceImage';
import {useEffect,useState} from 'react';
import {apiRequest,post} from '../../services/api';
import {useAuth} from '../../context/AuthContext';

const label=s=>s?.replaceAll('_',' ') || '';
const date=s=>s?new Date(s.endsWith('Z')||/[+-]\d\d:\d\d$/.test(s)?s:s+'Z').toLocaleString():'';
const box='bg-white rounded-xl border border-slate-200 p-5 space-y-3';
const btn='px-3 py-2 rounded-lg border border-slate-300 text-xs font-semibold hover:bg-slate-50 disabled:opacity-50';
function useFeed(path){
  const [data,setData]=useState(null), [error,setError]=useState('');
  async function refresh(){try{setData(await apiRequest(path));setError('');}catch(e){setError(e.message);}}
  useEffect(()=>{let active=true; const poll=async()=>{try{const r=await apiRequest(path);if(active){setData(r);setError('');}}catch(e){if(active)setError(e.message);}};poll();const i=setInterval(poll,15000);return()=>{active=false;clearInterval(i);};},[path]);
  return {data,error,refresh};
}
export function CaseInbox(){
  const {data,error,refresh}=useFeed('/actions/inbox');
  const [issue,setIssue]=useState('');
  const {user}=useAuth();
  const [prefs,setPrefs]=useState(null),[code,setCode]=useState(''),[proof,setProof]=useState(false);
  async function loadPrefs(){try{setPrefs(await apiRequest('/actions/preferences'))}catch(e){setIssue(e.message)}}
  useEffect(()=>{if(user?.role==='citizen')loadPrefs()},[user?.id]);
  async function savePrefs(next){try{setPrefs(await post('/actions/preferences',{email:next.email,whatsapp:next.whatsapp}));setIssue('')}catch(e){setIssue(e.message)}}

  return <section className={box}><div className="flex justify-between"><h3 className="font-bold">Case updates</h3><button className={btn} onClick={refresh}>Refresh</button></div>
    {(error||issue)&&<p role="alert" className="text-rose-700 text-sm">{error||issue}</p>}
    {prefs&&<div className="border rounded-lg p-3 text-sm space-y-2"><strong>Optional external updates</strong><p className="text-xs text-slate-500">Only generic alerts for non-sensitive cases. The portal inbox remains available.</p>
      <label className="flex gap-2"><input type="checkbox" checked={prefs.whatsapp} disabled={!prefs.whatsapp_available&&!prefs.whatsapp} onChange={e=>savePrefs({...prefs,whatsapp:e.target.checked})}/> WhatsApp (verified mobile)</label>
      <label className="flex gap-2"><input type="checkbox" checked={prefs.email} disabled={(!prefs.email_available||!prefs.email_verified)&&!prefs.email} onChange={e=>savePrefs({...prefs,email:e.target.checked})}/> Email (verified address)</label>
      {prefs.email_available&&!prefs.email_verified&&<><button className={btn} onClick={async()=>{try{await post('/actions/preferences/email/start',{});setProof(true);setIssue('')}catch(e){setIssue(e.message)}}}>Send email verification code</button>{proof&&<div className="flex gap-2"><input aria-label="Verification code" className="border rounded p-1" value={code} maxLength={6} onChange={e=>setCode(e.target.value)}/><button className={btn} onClick={async()=>{try{await post('/actions/preferences/email/verify',{code});setProof(false);setCode('');loadPrefs()}catch(e){setIssue(e.message)}}}>Verify</button></div>}</>}
    </div>}
    {!data?<p>Loading updates…</p>:!data.length?<p className="text-sm text-slate-500">No updates yet.</p>:data.map(n=><article key={n.id} className="border-t py-3 flex flex-wrap justify-between gap-2"><div><strong className="text-xs">{n.reference} · {label(n.kind)}</strong><p className="text-sm">{n.message}</p><small className="text-slate-500">{date(n.created_at)}</small></div>{!n.read_at&&<button className={btn} onClick={async()=>{try{await post('/actions/inbox/'+n.id+'/read',{});setIssue('');refresh();}catch(e){setIssue(e.message);}}}>Mark read</button>}</article>)}
  </section>;
}
export default function ActionCentre(){
  const {user}=useAuth();
  const {data,error,refresh}=useFeed('/actions/dashboard');
  const [busy,setBusy]=useState(false),[message,setMessage]=useState(''),[traces,setTraces]=useState(null);
  async function act(path){setBusy(true);try{const r=await post(path,{});setMessage(r.outbox?'Processed '+r.outbox.processed+' delivery jobs; '+r.outbox.simulated+' simulated.':'Escalation '+r.state+'.');await refresh();}catch(e){setMessage(e.message);}finally{setBusy(false);}}
  return <section className="space-y-4"><CaseInbox/>
    <div className={box}><div className="flex flex-wrap justify-between gap-2"><h2 className="font-bold">Action centre</h2><div className="flex gap-2"><button className={btn} onClick={refresh}>Refresh actions</button>{user?.role==='admin'&&data?.simulation_enabled&&<button className={btn} disabled={busy} onClick={()=>act('/actions/process')}>Process pending actions</button>}</div></div><p className="text-sm text-slate-600">Escalations and delivery receipts are recorded by the backend. {data?.simulation_enabled ? 'Email, WhatsApp and webhooks are simulated in preview; no external messages.' : 'Configured, consented channels use signed delivery relays. Accepted is not confirmed delivery.'}</p>{error&&<p role="alert">{error}</p>}{message&&<p role="status">{message}</p>}</div>
    {user?.role==='admin'&&<div className={box}><h3 className="font-bold">Workflow observations</h3><button className={btn} onClick={async()=>{try{setTraces((await apiRequest('/ai/workflow-traces')).traces)}catch(e){setMessage(e.message)}}}>Load restricted Langfuse links</button>{traces&&(!traces.length?<p>None exported.</p>:traces.filter(t=>/^https:\/\//.test(t.url)).map((t,i)=><p key={i}><a className="underline" href={t.url} target="_blank" rel="noreferrer">{label(t.status)} · Open trace</a></p>))}</div>}
    {data&&<><div className={box}><h3 className="font-bold">SLA & priority escalations</h3>{!data.escalations.length?<p>No escalations.</p>:data.escalations.map(e=><div key={e.id} className="border-t py-2 flex flex-wrap justify-between gap-2"><div><strong className="text-xs">{e.reference} · {label(e.reason)}</strong><p className="text-sm">{e.message}</p><small>{e.state} · {date(e.created_at)}</small></div>{e.state==='open'&&<button className={btn} disabled={busy} onClick={()=>act('/actions/escalations/'+e.id+'/ack')}>Acknowledge</button>}</div>)}</div>
    <div className={box}><h3 className="font-bold">Action ledger</h3>{!data.events.length?<p>No actions recorded.</p>:data.events.map(e=><div key={e.id} className="border-t py-2"><strong className="text-xs">{e.reference} · {label(e.kind)} · {e.actor}</strong><p className="text-sm">{e.message}</p><small>{e.status} · {date(e.created_at)}</small></div>)}</div>
    <div className={box}><h3 className="font-bold">Delivery queue</h3>{!data.deliveries.length?<p>No deliveries.</p>:data.deliveries.map(d=><div key={d.id} className="border-t py-2 text-sm"><strong>{d.reference} · {d.channel}</strong> · {label(d.kind)} · <span className="font-semibold">{d.state}</span> · {d.attempts} attempt(s)</div>)}</div></>}
  </section>;
}
export function RoutineVerification({reference,onDone}){
  const [photo,setPhoto]=useState(''),[note,setNote]=useState(''),[attested,setAttested]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState('');
  return <form className={box} onSubmit={async e=>{e.preventDefault();setBusy(true);try{const result=await post('/grievances/'+encodeURIComponent(reference)+'/inspect-proof',{after_photo:photo,note,attested});if(!window.confirm(result.checks.join('\n')+'\n\nReview the original report. Proceed only if you independently verified the repair.'))return;await post('/grievances/'+encodeURIComponent(reference)+'/routine-verify',{after_photo:photo,note,attested});await onDone();}catch(e){setError(e.message);}finally{setBusy(false);}}}>
    <h3 className="font-bold text-sm">Verify an already-resolved routine issue</h3><p className="text-xs text-slate-600">Only for eligible routine cases where real work is already complete. Citizen confirmation is still required.</p>
    <label className="block text-xs">Completion photo<input className="block mt-1" type="file" accept="image/jpeg,image/png" required onChange={e=>{setPhoto('');const file=e.target.files[0];if(!file)return;if(file.size>2900000){setError('Choose an image smaller than 2.9 MB.');return;}const r=new FileReader();r.onload=()=>{setPhoto(r.result);setError('');};r.onerror=()=>setError('Unable to read image.');r.readAsDataURL(file);}}/></label>
    {photo&&<Photo src={photo} alt="After" className="h-28 object-contain rounded-lg"/>}
    <label className="block text-xs">Verification note<textarea className="w-full border rounded p-2" required minLength={12} value={note} onChange={e=>setNote(e.target.value)}/></label>
    <label className="flex gap-2 text-xs"><input type="checkbox" required checked={attested} onChange={e=>setAttested(e.target.checked)}/>I verified the actual resolution and evidence.</label>
    <button className={btn} disabled={busy||!photo||!attested||note.trim().length<12}>Request citizen confirmation</button>{error&&<p role="alert" className="text-rose-700">{error}</p>}
  </form>;
}
