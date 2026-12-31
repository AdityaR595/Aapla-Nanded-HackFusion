import EvidenceImage from './EvidenceImage';
import {useUiText} from '../../i18n/language';
import {useEffect,useState} from 'react';
import {apiRequest,post} from '../../services/api';
import {useAuth} from '../../context/AuthContext';
import {indiaTime} from '../../services/indiaTime';

export default function CaseQueues({onOpen,onMapCases,selectedRef,mapOnly=false,verifyOnly=false,embedded=false,leadOnly=false}) {
  const {directory}=useAuth();
  const translate=useUiText();
  const [rows,setRows]=useState([]);
  const [error,setError]=useState('');
  const [revision,refresh]=useState(0);
  const [busy,setBusy]=useState(false);
  useEffect(()=>{
    let active=true,timer;
    async function load(){
      try{
        const data=await apiRequest('/extensions/board');
        if(active){
          setError('');
          onMapCases?.(data.cases.filter(c=>!c.lead)
            .map(c=>({...c,id:c.ref})));
        }
        if(active)setRows(data.cases.filter(c=>c.status==='Reopened'||(!data.admin&&c.tasks.some(t=>t.department===data.team)))
          .map(c=>({...c,own:data.admin?[]:c.tasks.filter(t=>t.department===data.team)})));
      }catch(e){if(active)setError(e.message)}
      finally{if(active)timer=setTimeout(load,10000)}
    }
    load();
    return ()=>{active=false;clearTimeout(timer)};
  },[revision]);
  async function update(c,t,action,details={}){
    setBusy(true);setError('');
    try{await post('/extensions/board/'+c.id,{action,version:c.version,task:t.id,...details})}
    catch(e){setError(e.message)}
    finally{refresh(n=>n+1);setBusy(false)}
  }
  const eligibleRows=rows.filter(c=>(!leadOnly||c.lead)&&(!embedded||c.ref===selectedRef));
  const visibleRows=verifyOnly?eligibleRows.map(c=>({...c,own:c.own.filter(t=>t.work_status==='Work Completed'&&t.status==='Ready'&&t.afterPhoto)})).filter(c=>c.own.length):eligibleRows;
  if(mapOnly||!visibleRows.length&&!error)return null;
  return <section className="mb-5 space-y-3">
    {error&&<p role="alert">{error}</p>}
    {visibleRows.map(c=><article key={c.id} className={embedded?"text-sm space-y-2":"rounded-xl border p-4 bg-white text-sm space-y-2"}>
      {!embedded&&<>
      <div className="flex flex-wrap items-center gap-2">
        {c.status==='Reopened'?<strong className="text-amber-800">Reopened case</strong>:<strong>Linked work</strong>}
        <span className="font-mono text-xs break-all">{c.ref}</span>
        {c.lead&&onOpen&&<button type="button" className="underline text-teal-800" onClick={()=>onOpen(c.ref)}>Open case</button>}
      </div>
      {!c.lead&&c.title&&<details open={selectedRef===c.ref||undefined}>
        <summary className="cursor-pointer font-semibold">Open case</summary>
        <h3 className="font-semibold">{c.title}</h3>
        <p className="whitespace-pre-wrap">{c.report}</p>
        {c.address&&<p>{c.address}</p>}
        {Number.isFinite(c.lat)&&Number.isFinite(c.lng)&&<p>{c.lat}, {c.lng}</p>}
      </details>}
      <p>{c.category} · {c.department}{c.address?' · '+c.address:''}</p>
      {c.status==='Reopened'&&<p>{c.reopenedAt&&indiaTime(c.reopenedAt)} {c.reopenNote}</p>}
      </>}
      {c.own.map(t=><div className="flex flex-wrap gap-3 items-center" key={t.id}>
        <strong>{translate(t.title)}</strong><span>{t.status}</span><span>{indiaTime(t.deadline)}</span>
        {t.worker_name&&<p>{t.worker_name} · {t.work_status}{t.worker_remarks&&' · '+t.worker_remarks}</p>}
        {t.afterPhoto&&<div className="w-full rounded-xl border border-cyan-200 bg-cyan-50 p-4">
          <h4 className="font-semibold">After Repair (Worker Proof)</h4>
          <EvidenceImage src={t.afterPhoto} alt="After" className="h-36 w-full max-w-sm rounded-lg object-cover"/>
        </div>}
        {!c.lead&&t.status==='Ready'&&!t.senior&&!t.worker_id&&<form className="w-full space-y-3 rounded-xl border bg-slate-50 p-4" onSubmit={e=>{
          e.preventDefault();
          const values=new FormData(e.currentTarget);
          update(c,t,'assign',{worker_id:Number(values.get('worker')),instructions:values.get('instructions')});
        }}>
          <h4 className="font-bold">Issue Field Work Order</h4>
          <p><strong>Work site</strong> · {c.address||c.ward}{Number.isFinite(c.lat)&&Number.isFinite(c.lng)&&<> · {c.lat}, {c.lng}</>}</p>
          <label className="block">Assign Field Worker
          <select required name="worker" aria-label="Assign Field Worker" defaultValue="" className="block w-full rounded border p-2">
            <option value="">Assign Field Worker</option>
            {directory.filter(w=>w.role==='worker'&&w.department===t.department&&w.isActive!==false).map(w=>
              <option key={w.id} value={w.id}>{w.name}</option>)}
          </select></label>
          <label className="block">Field Instructions<textarea required maxLength={2000} name="instructions" aria-label="Field Instructions" defaultValue={translate(t.title)+' · '+(c.address||c.ward||'')} className="block w-full rounded border p-2"/></label>
          <button disabled={busy} className="rounded bg-teal-800 px-3 py-2 text-white">Approve Routing &amp; Dispatch Work Order</button>
        </form>}
        {t.status==='Ready'&&!t.senior&&(!t.worker_id||(t.work_status==='Work Completed'&&t.afterPhoto))&&<button type="button" disabled={busy} className="rounded-lg bg-teal-800 px-3 py-2 text-xs text-white" onClick={()=>update(c,t,'finish')}>{t.afterPhoto?'Verify & Complete Task':'Mark task complete'}</button>}
      </div>)}
    </article>)}
  </section>
}
