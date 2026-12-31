import React, { useState } from 'react';
import { post } from '../../services/api';

export function Questions({ fields, values, onChange }) {
  return fields.map(field => {
    const id = field.field_id;
    const [min,max] = field.constraint.split('..');
    const options = field.type === 'boolean' ? ['Yes','No'] : field.constraint.split('|');
    const value = values[id];
    const style = 'block mt-1 w-full rounded-lg border border-slate-300 p-2 text-sm';
    function update(raw) {
      const next = {...values};
      if (raw === '') delete next[id];
      else if (field.type === 'boolean') next[id] = raw === 'Yes';
      else if (field.type === 'integer') next[id] = Number(raw);
      else next[id] = raw;
      onChange(next);
    }
    return <label key={id} className="block py-2 text-xs font-semibold">{field.prompt}
      {['boolean','enum'].includes(field.type)
        ? <select className={style} value={typeof value === 'boolean' ? (value ? 'Yes' : 'No') : value ?? ''} onChange={e => update(e.target.value)}>
            <option value="">Answer later</option>{options.map(o => <option key={o}>{o}</option>)}
          </select>
        : <input className={style} type={field.type === 'integer' ? 'number' : 'text'} min={min} max={max}
            placeholder={field.constraint || 'Answer later'} value={value ?? ''} onChange={e => update(e.target.value)} />}
    </label>;
  });
}

export function FollowUp({ grievance, refresh }) {
  const [values,setValues] = useState({});
  const [message,setMessage] = useState('');
  const details = grievance.timeline[0]?.policy_details;
  if (!details || grievance.status === 'Citizen Resolved') return null;
  async function save() {
    try {
      await post('/policies/answers/'+grievance.id,values);
      setValues({});
      setMessage('Details saved.');
      refresh();
    } catch(e) { setMessage(e.message); }
  }
  return <section className="rounded-lg border bg-slate-50 p-3 text-xs">
    <p>V{details.version} · {details.owner?.replace(' (Demo)', '')} · Due {new Date(grievance.slaDeadline).toLocaleDateString()}</p>
    {details.evidence === 'before_after' && !grievance.beforePhoto && !(grievance.status==='Officer Verified'&&grievance.timeline.some(t=>t.manual_after_review)) && <label className="my-3 block">
      Supply an original photo taken before repair
      <input type="file" className="mt-1 block" accept="image/jpeg,image/png" onChange={event => {
        const file = event.target.files[0];
        if (!file) return;
        if (file.size > 2900000) {setMessage('Choose a JPEG or PNG under 2.9 MB.'); return;}
        const reader = new FileReader();
        reader.onload = async () => {
          try {
            await post('/policies/before/'+grievance.id, {image:reader.result});
            refresh();
            setMessage('Photo saved.');
          } catch(e) {setMessage(e.message);}
        };
        reader.readAsDataURL(file);
      }}/>
    </label>}
    {details.missing.length > 0 && <>
      <Questions fields={details.missing} values={values} onChange={setValues}/>
      <button type="button" className="rounded bg-teal-800 px-3 py-2 text-white" onClick={save}>Save details</button>
    </>}
    <p role="status">{message}</p>
  </section>;
}
