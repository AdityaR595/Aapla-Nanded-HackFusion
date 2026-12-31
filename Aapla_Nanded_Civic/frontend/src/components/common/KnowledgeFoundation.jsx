import { useEffect, useState } from "react";
import { apiRequest, post } from "../../services/api";

const reasonLabels = {
  UNKNOWN_CATEGORY: "No validated category",
  LOW_OR_UNKNOWN_CONFIDENCE: "Low or unknown confidence",
  PROTECTED_OR_UNCLASSIFIED: "Protected or unclassified case",
  PROMPT_INJECTION_FLAG: "Suspicious input",
  UNKNOWN_OR_OUTSIDE_JURISDICTION: "Missing or unmatched jurisdiction",
  CRITICAL_PRIORITY: "Critical priority",
  AUTO_RESOLUTION_DISABLED: "Master policy prohibits auto-resolution",
};

export default function KnowledgeFoundation() {
  const [data, setData] = useState(null);
  const [category, setCategory] = useState("");
  const [taluka, setTaluka] = useState("");
  const [confidence, setConfidence] = useState("0.95");
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    let active = true;
    Promise.all([apiRequest("/knowledge/summary"), apiRequest("/knowledge/categories"),
      apiRequest("/knowledge/departments")]).then(([summary, cats, depts]) => {
        if (!active) return;
        setData({ summary, categories: cats.categories,
          talukas: [...new Set(depts.departments.flatMap(d => d.talukas))].sort() });
      }).catch(e => active && setError(e.message));
    return () => { active = false; };
  }, []);
  async function evaluate(e) {
    e.preventDefault(); setBusy(true); setError(""); setResult(null);
    try {
      setResult(await post("/knowledge/policy/evaluate", {
        category_id: category || null, taluka: taluka || null,
        confidence: confidence === "" ? null : Number(confidence),
      }));
    } catch (e) { setError(e.message); } finally { setBusy(false); }
  }
  return (
    <details className="panel stack" open>
      <summary>Data intelligence · Synthetic cases</summary>
      {error && <p role="alert" className="danger">{error}</p>}
      {!data && !error && <p role="status">Loading validated reference data…</p>}
      {data && <>
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
          {[["Categories", data.summary.categories], ["Departments", data.summary.departments],
            ["Historical cases", data.summary.historical_cases], ["Talukas", data.summary.talukas]].map(([name, value]) =>
            <div key={name} className="tile"><small>{name}</small><strong className="block text-2xl">{value}</strong></div>)}
        </div>
        <p className="text-sm">Historical records are separate from live complaints. {data.summary.protected_cases} protected cases are excluded from the history browsing API.</p>
        <h3>Test the category policy</h3>
        <form className="stack" onSubmit={evaluate}>
          <div className="grid md:grid-cols-3 gap-3">
            <label>Category<select value={category} onChange={e => { setCategory(e.target.value); setResult(null); }}>
              <option value="">Unknown category</option>
              {data.categories.map(c => <option value={c.category_id} key={c.category_id}>{c.category_id} · {c.subcategory}</option>)}
            </select></label>
            <label>Taluka<select value={taluka} onChange={e => { setTaluka(e.target.value); setResult(null); }}>
              <option value="">Unknown jurisdiction</option>
              {data.talukas.map(t => <option key={t}>{t}</option>)}
            </select></label>
            <label>Test confidence (0–1)<input type="number" min="0" max="1" step="0.01" value={confidence}
              onChange={e => { setConfidence(e.target.value); setResult(null); }}/></label>
          </div>
          <button className="btn" disabled={busy}>{busy ? "Checking…" : "Evaluate policy"}</button>
        </form>
        {result && <div className="tile stack" role="status">
          <strong className={result.requires_human_review ? "danger" : "good"}>
            {result.requires_human_review ? "Human review required" : "Routine candidate · verification still required"}
          </strong>
          {result.policy && <p>{result.policy.department} · {result.policy.sla_days} day SLA · {result.policy.default_priority}
            {result.policy.identity_hiding ? " · Identity hiding required" : ""}</p>}
          {result.reason_codes.length > 0 && <ul className="list-disc pl-5">{result.reason_codes.map(r => <li key={r}>{reasonLabels[r] || r}</li>)}</ul>}
          <small>Advisory result only. Automatic closure and rejection are not authorized. No webhook was called.</small>
        </div>}
        <small>Snapshot: {data.summary.fingerprint.slice(0, 12)}… · Illustrative, not official government data.</small>
      </>}
    </details>
  );
}
