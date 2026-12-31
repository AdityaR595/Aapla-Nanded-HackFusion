import React from 'react';

export default function CasePrecedents({ guidance }) {
  if (!guidance?.citations?.length) return null;
  const synthetic = guidance.source === 'SYNTHETIC_DEMO';

  return (
    <section aria-label="Historical precedents" className="space-y-2 rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-700">
      <h3 className="font-semibold">Historical precedents {synthetic ? '(synthetic)' : ''}</h3>
      <ul className="list-disc space-y-1 pl-4">
        {guidance.observations.map(observation => <li key={observation}>{observation}</li>)}
      </ul>
      <p>{guidance.next_step}</p>
      <details>
        <summary className="cursor-pointer font-medium text-teal-800">View cited cases</summary>
        <ul className="mt-2 space-y-2">
          {guidance.citations.map(citation => (
            <li key={citation.id} className="rounded border border-slate-200 bg-white p-2">
              <strong className="font-mono">{citation.id}</strong>
              <p>{citation.ward} · Filed {citation.submission_date} · Resolved {citation.resolution_date}</p>
              <p>{citation.department}</p>
              {citation.resolution_actor === 'AI_SYSTEM_DEMO' && <p>Simulated resolution</p>}
            </li>
          ))}
        </ul>
      </details>
    </section>
  );
}
