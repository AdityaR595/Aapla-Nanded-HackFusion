"""Langfuse observes committed, metadata-only agent stages; no raw prompts, identities or locations."""
import logging,os
from functools import lru_cache
from app.config import DEV

STAGES={"Supervisor","Intake","Intake summary","Safety & Policy","Case Memory","Incident Intelligence","Predictive Intelligence","Jurisdiction & Priority","Governance & Verification","Action"}
MODELS={"deterministic-v1","civic-tfidf-logreg-temperature-v2","langgraph-intelligence-v2","sarvam-105b","local_classifier","policy_skipped","llm_unavailable_fallback"}
STATUSES={"human_review","advisory_complete","retryable"}
@lru_cache
def client():
    from langfuse import Langfuse
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.sampling import ALWAYS_ON
    return Langfuse(public_key=os.environ["LANGFUSE_PUBLIC_KEY"],secret_key=os.environ["LANGFUSE_SECRET_KEY"],
                    base_url=os.environ["LANGFUSE_BASE_URL"],tracer_provider=TracerProvider(sampler=ALWAYS_ON),timeout=3)

def permitted(state,public=False):
    demo=state.get("confirmation")!="citizen_submission"
    if public:return DEV and demo and os.getenv("EXPORT_DEMO_TRACES")=="true" and os.getenv("PUBLIC_DEMO_TRACES")=="true"
    return (DEV and demo and os.getenv("EXPORT_DEMO_TRACES")=="true") or (not DEV and not demo and os.getenv("EXPORT_PRIVATE_TRACES")=="true")

def export(state,public=False):
    if not permitted(state,public) or state.get("status") not in STATUSES:return None
    url=os.getenv("LANGFUSE_BASE_URL","")
    if not url.startswith("https://") and not (DEV and url.startswith("http://localhost")):return None
    try:
        with client().start_as_current_observation(name="synthetic-grievance" if DEV else "civic-workflow",as_type="chain") as root:
            if public:root.set_trace_as_public()
            for item in state.get("trace",[])[:20]:
                if item.get("agent") not in STAGES:continue
                with root.start_as_current_observation(name=item["agent"],as_type="agent",
                        metadata={"model":item["model"] if item.get("model") in MODELS else "configured_model"}):
                    pass
            root.update(output={"result":state["status"]})
            trace_id=root.trace_id
        client().flush()
        return client().get_trace_url(trace_id=trace_id)
    except Exception:
        logging.getLogger(__name__).warning("Metadata-only trace export unavailable")
        return None
