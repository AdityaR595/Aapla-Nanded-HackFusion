import { useState } from "react";
import { apiRequest } from "../../services/api";

export default function AgentPlayground() {
  const [text, setText] = useState("");
  const [taluka, setTaluka] = useState("Nanded");
  const [run, setRun] = useState(null);
  const [id, setId] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [share,setShare]=useState(null);
  const [metrics,setMetrics]=useState(null);
  async function call(path, body) {
    setBusy(true);
    setError("");
    try {
      const result = await apiRequest("/workflows" + path, body ? { method: "POST", body } : {});
      setShare(null);
      setRun(result);
      setId(result.id);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  const state = run?.state;
  const waiting = state?.status === "awaiting_confirmation";
  const advance = (mode) => call("/" + run.id + "/" + mode, {version: run.version, confirm: waiting});
  return <section className="panel stack">
    <h2>Agent Playground · 5.3</h2>
    <button className="outline" onClick={async()=>{try{setMetrics(await apiRequest("/ai/intelligence/status"));}catch(e){setError(e.message);}}}>Inspect intelligence models</button>
    {metrics&&<div className="tile text-xs"><strong>{metrics.indexed_safe_completed_cases} eligible indexed precedent vectors</strong><p>{metrics.memory_model} · {metrics.forecast_model}</p>{metrics.classification?.available&&<p>{metrics.classification.train} train / {metrics.classification.calibration} calibration / {metrics.classification.test} test examples. Synthetic test accuracy: {(metrics.classification.accuracy*100).toFixed(1)}%. Template overlap possible; not real-world validation.</p>}{metrics.forecast_backtest?.available&&<p>Temporal SLA backtest: Brier {metrics.forecast_backtest.brier_score.toFixed(3)} · {metrics.forecast_backtest.test_scored}/{metrics.forecast_backtest.test_eligible} eligible forecasts scored. Synthetic evaluation only.</p>}</div>}
    <p>Synthetic tests only. This panel records audit events and leaves citizen cases unchanged.</p>
    <label>Test complaint<textarea rows={3} value={text} maxLength={4000} onChange={e => setText(e.target.value)} /></label>
    <div className="row">
      <label>Taluka<input value={taluka} maxLength={100} onChange={e => setTaluka(e.target.value)} /></label>
      <button className="btn" disabled={busy || text.trim().length < 3 || !taluka.trim()}
        onClick={() => call("", {text, taluka})}>Start workflow</button>
    </div>
    <div className="row">
      <label className="flex-1">Workflow ID<input value={id} onChange={e => setId(e.target.value)} /></label>
      <button className="outline" disabled={busy || !id} onClick={() => call("/" + encodeURIComponent(id))}>Load checkpoint</button>
    </div>
    {error && <p role="alert" className="danger">{error}</p>}
    {state && <>
      <p role="status"><strong>{state.status.replaceAll("_", " ")}</strong> · {state.category_id || "Unclassified"} · {state.taluka || "Unknown area"} · checkpoint {run.version}</p>
      {state.next && <div className="row">
        <button className="btn" disabled={busy} onClick={() => advance("run")}>{waiting ? "Confirm and run" : "Resume workflow"}</button>
        <button className="outline" disabled={busy} onClick={() => advance("step")}>{waiting ? "Confirm and step" : "Run next stage"}</button>
      </div>}
      {state.langfuse_trace_url && /^https:\/\//.test(state.langfuse_trace_url) && <a href={state.langfuse_trace_url} target="_blank" rel="noreferrer">Open Langfuse trace (project access may be required)</a>}
      {!state.next && <div className="row"><button className="outline" onClick={async()=>{try{const result=await apiRequest('/actions/demo-traces/'+run.id+'/share',{method:'POST',body:{}});const base=import.meta.env.VITE_API_BASE_URL||(import.meta.env.DEV?'http://127.0.0.1:8000/api/v1':'/api/v1');setShare({local:base.replace(/\/$/,'')+result.path,live:result.langfuse_trace_url});}catch(e){setError(e.message);}}}>Create redacted demo trace link</button>{share&&<a href={share.local} target="_blank" rel="noreferrer">Open demo trace (24h)</a>}{share?.live && /^https:\/\//.test(share.live)&&<a href={share.live} target="_blank" rel="noreferrer">Open public Langfuse trace</a>}</div>}
      {state.policy?.reason_codes?.length > 0 && <p className="danger">{state.policy.reason_codes.join(" · ").replaceAll("_", " ")}</p>}
      {state.analysis && <details><summary>Inspect branch results</summary><pre className="whitespace-pre-wrap break-words">{JSON.stringify(state.analysis,null,2)}</pre></details>}
      <ol className="grid md:grid-cols-2 gap-3">
        {state.trace.map((item,i) => <li key={i} className="tile">
          <strong>{item.agent}</strong><p>{item.reasoning}</p>
          <small>{item.model} · {item.confidence ?? "No score"} · {item.timestamp.slice(11,19)} UTC</small>
        </li>)}
      </ol>
    </>}
  </section>;
}
