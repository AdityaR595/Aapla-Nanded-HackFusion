import {useEffect,useState} from 'react';
import {apiRequest,post} from '../../services/api';

export default function LinkedWork(){
  const [items,setItems]=useState([]);
  const [error,setError]=useState('');
  const [revision,refresh]=useState(0);
  const [busy,setBusy]=useState(false);
  useEffect(()=>{
    let active=true;
    async function load(){
      try{
        const data=await apiRequest('/extensions/linked-work');
        if(active)setItems(data.items);
      }catch(e){if(active)setError(e.message)}
    }
    load();
    const timer=setInterval(load,10000);
    return ()=>{active=false;clearInterval(timer)};
  },[revision]);
  async function update(item,action,remarks=''){
    setBusy(true);setError('');
    try{await post('/extensions/linked-work/'+item.ref+'/'+item.task,{action,remarks})}
    catch(e){setError(e.message)}
    finally{refresh(n=>n+1);setBusy(false)}
  }
  return <section className="mt-6 space-y-3">
    {error&&<p role="alert">{error}</p>}
    {items.map(item=><article key={item.ref+'/'+item.task} className="rounded-xl border bg-white p-4 text-sm space-y-2">
      <h3 className="font-semibold">{item.title} · {item.status}</h3>
      <p className="break-all text-xs">{item.ref}</p>
      <p className="whitespace-pre-wrap">{item.report}</p>
      <p>{item.address} {Number.isFinite(item.lat)&&Number.isFinite(item.lng)&&<>· {item.lat}, {item.lng}</>}</p>
      <p className="whitespace-pre-wrap">{item.instructions}</p>
      {item.status==='Assigned'&&<button type="button" disabled={busy} onClick={()=>update(item,'start')} className="rounded bg-teal-800 px-3 py-2 text-white">Accept &amp; Start Work</button>}
      {item.status==='In Progress'&&<form className="space-y-2" onSubmit={e=>{
        e.preventDefault();
        update(item,'complete',new FormData(e.currentTarget).get('remarks'));
      }}>
        <textarea className="block w-full rounded border p-2" name="remarks" aria-label="Completion Remarks" required maxLength={2000}/>
        <button disabled={busy} className="rounded bg-teal-800 px-3 py-2 text-white">Submit for Officer Verification</button>
      </form>}
    </article>)}
  </section>;
}
