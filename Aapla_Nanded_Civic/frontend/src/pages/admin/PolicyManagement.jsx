import React, { useEffect, useState } from 'react';
import { apiRequest, post } from '../../services/api';

const control = 'rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm';
const button = 'rounded-lg bg-teal-800 px-4 py-2 font-semibold text-white disabled:opacity-50';

function policy(snapshot, id, place) {
  const master = snapshot?.categories[id];
  if (!master) return {};
  const local = snapshot.rules[id]?.[place];
  const p = { ...master, ...local };
  const department = snapshot.departments[p.department_id];
  const required = p.required.map(key => {
    const field = snapshot.fields[key];
    return [field.prompt, field.type, field.constraint].filter(Boolean).join(' · ');
  });
  return {
    Category: p.subcategory,
    Rule: local ? 'Taluka override' : 'District default',
    Department: department.name,
    Owner: local ? department.name + ' - Duty Officer' : p.default_assignee?.replace(' (Demo)', ''),
    Deadline: p.sla_days + ' days from submission',
    Priority: p.default_priority,
    'Human review': p.sensitive || p.identity_hiding || !p.auto_resolution_allowed || p.require_review || p.default_priority === 'CRITICAL' ? 'Required' : 'Subject to case checks',
    'Identity protection': p.sensitive || p.identity_hiding ? 'Required' : 'Subject to case checks',
    'Required questions': required.join('\n') || 'None',
    Evidence: p.evidence_mode.replaceAll('_', ' '),
    'Supervisor / senior officer': p.escalation_hours.join('h / ') + 'h',
    'Mock webhook': department.webhook,
    'Policy note': p.policy_note,
  };
}

export default function PolicyManagement() {
  const [data, setData] = useState(null);
  const [preview, setPreview] = useState(null);
  const [files, setFiles] = useState([]);
  const [example, setExample] = useState('');
  const [before, setBefore] = useState(1);
  const [after, setAfter] = useState(1);
  const [place, setPlace] = useState('Nanded');
  const [category, setCategory] = useState('C001');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function reload() {
    const result = await apiRequest('/policies');
    setData(result);
    setAfter(result.snapshots.length);
    setBefore(Math.max(1, result.snapshots.length - 1));
    setPreview(null);
    setError('');
    setFiles([]);
    setExample('');
  }
  useEffect(() => { reload().catch(e => setError(e.message)); }, []);
  if (!data) return <p>{error || 'Loading policies…'}</p>;
  const active = data.snapshots.length;
  const versions = [...data.snapshots, ...(preview ? [preview.snapshot] : [])];
  const left = versions[before - 1];
  const right = versions[after - 1];
  const a = policy(left, category, place);
  const b = policy(right, category, place);
  const categories = Object.assign({}, ...versions.map(s => s.categories));
  const changes = preview && after === active + 1 ? preview.changes : data.history.find(h => h.version === after)?.changes || [];

  function clearPreview() {
    setPreview(null);
    setAfter(active);
    setBefore(Math.max(1, active - 1));
    setError('');
  }
  async function run(activate) {
    setBusy(true);
    setError('');
    try {
      if (activate) {
        await post('/policies/activate', { ...preview.request, digest: preview.digest });
        await reload();
      } else {
        const request = { version: active + 1 };
        if (example) request.invalid_example = example;
        if (files.length) {
          if (files.length !== 4 || new Set(files.map(f => f.name)).size !== 4) throw Error('Choose the four distinct configuration files.');
          request.files = Object.fromEntries(await Promise.all(files.map(async file => [file.name, await file.text()])));
        }
        const result = await post('/policies/preview', request);
        setBefore(active);
        setAfter(active + 1);
        setPreview({ ...result, request });
      }
    } catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }
  function versionPicker(label, value, update) {
    return <label className="grid gap-1">{label}
      <select className={control} value={value} onChange={e => update(Number(e.target.value))}>
        {versions.map(s => <option value={s.version} key={s.version}>V{s.version}{s.version > active ? ' · Preview' : ''}</option>)}
      </select>
    </label>;
  }
  return <section className="space-y-5 rounded-xl border bg-white p-5 text-sm text-slate-800">
    <header className="flex flex-wrap justify-between gap-3">
      <div><h2 className="text-xl font-bold">Policy management</h2>
        <p className="mt-1 text-slate-600">Active V{active} · {Object.keys(data.snapshots.at(-1).categories).length} categories · {Object.keys(data.snapshots.at(-1).departments).length} departments</p>
      </div>
      <button className={control} disabled={busy} onClick={() => reload().catch(e => setError(e.message))}>Refresh</button>
    </header>
    {active < 4 && <fieldset key={active} disabled={busy} className="space-y-3 rounded-lg bg-slate-50 p-4">
      <legend className="font-semibold">Prepare V{active + 1}</legend>
      <p>Use the included update or select department_directory.csv, grievance_category_master.csv, fields.csv and local_rules.csv together.</p>
      <input type="file" multiple accept=".csv" disabled={!!example} onChange={e => {clearPreview(); setFiles([...e.target.files]);}} />
      {active === 2 && <select aria-label="Validation example" className={control} value={example} disabled={files.length > 0}
        onChange={e => {clearPreview(); setExample(e.target.value);}}>
        <option value="">Valid V3</option>
        {['duplicate_id','unknown_department','unknown_field','unsafe_closure'].map(k => <option key={k} value={k}>Test {k.replaceAll('_',' ')}</option>)}
      </select>}
      <div className="flex flex-wrap gap-3">
        <button className={button} onClick={() => run(false)}>Validate and preview V{active+1}</button>
        {preview && after === active+1 && before === active && <button className={button} onClick={() => run(true)}>Activate V{active+1} and update open cases</button>}
      </div>
    </fieldset>}
    {error && <p role="alert" className="rounded-lg bg-rose-50 p-3 text-rose-800">{error}</p>}
    <h3 className="font-bold">Compare policies</h3>
    <div className="grid gap-3 md:grid-cols-4">
      {versionPicker('Before',before,setBefore)}{versionPicker('After',after,setAfter)}
      <label className="grid gap-1">Taluka<select className={control} value={place} onChange={e => setPlace(e.target.value)}>
        {Object.values(right.departments)[0].zones.map(t => <option key={t}>{t}</option>)}
      </select></label>
      <label className="grid min-w-0 gap-1">Category<select className={control+' min-w-0'} value={category} onChange={e => setCategory(e.target.value)}>
        {Object.entries(categories).map(([id,p]) => <option key={id} value={id}>{id} · {p.subcategory}</option>)}
      </select></label>
    </div>
    <div className="overflow-x-auto"><table className="w-full text-left">
      <thead className="bg-slate-900 text-white"><tr>{['Policy detail','Before · V'+before,'After · V'+after].map(h => <th key={h} className="p-3">{h}</th>)}</tr></thead>
      <tbody>{!a.Category && !b.Category && <tr><td colSpan={3} className="p-3">This category is absent from both versions.</td></tr>}{Object.keys({...a,...b}).map(k => <tr key={k} className="border-b align-top">
        <th className="p-3">{k}</th><td className="whitespace-pre-line p-3">{a[k] || 'Absent'}</td>
        <td className={'whitespace-pre-line p-3 '+(a[k]!==b[k]?'bg-teal-50 font-semibold text-teal-900':'')}>{b[k] || 'Absent'}</td>
      </tr>)}</tbody>
    </table></div>
    <h3 className="font-bold">{after > active ? 'Projected open cases' : 'Open cases at activation'} · V{after} ({changes.length})</h3>
    <div className="max-h-80 overflow-auto">{changes.map(c => <article key={c.reference} className="border-t py-3">
      <strong className="break-all">{c.reference}</strong>
      {c.reason ? <p>{c.reason}</p> : <>
        <p>{c.before.department} → {c.department}</p><p>Deadline {c.before.deadline} → {c.deadline}</p>
        <p>{c.owner?.replace(' (Demo)', '')}</p><p>Follow-up questions · {c.missing.join(' · ') || 'None'}</p>
      </>}
    </article>)}</div>
    <h3 className="font-bold">Activation history</h3>
    <p>V1 · Original district policy</p>
    {data.history.map(h => <p key={h.version}>V{h.version} · {h.activated} · {h.actor} · {h.changes.length} open cases reviewed</p>)}
  </section>;
}
