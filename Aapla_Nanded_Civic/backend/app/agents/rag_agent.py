"""Generate advisory guidance from verified fields in retrieved case records."""

def grounded_guidance(cases, preferred_ids, needs_review):
    if not cases:
        return None
    # The model can rank retrieved citations. It cannot add sources or supply case facts.
    by_id = {case["id"]: case for case in cases}
    ordered = dict.fromkeys([*(cid for cid in preferred_ids if cid in by_id), *by_id])
    fields = ("id", "department", "ward", "submission_date", "resolution_date", "days_to_resolution",
              "resolution", "resolution_actor", "evidence_source")
    citations = [{field: by_id[cid][field] for field in fields} for cid in ordered]
    observations = []
    for case in citations:
        reference = f'[{case["id"]}]'
        scope = "A simulated resolution" if case["resolution_actor"] == "AI_SYSTEM_DEMO" else "The recorded resolution"
        outcome = f'{scope} took {case["days_to_resolution"]} day(s).'
        if case["resolution"]:
            outcome += f' The case record says "{case["resolution"]}"'
        observations.append(f"{outcome} {reference}")
    next_step = ("Ask an officer to review the report and confirm its routing." if needs_review else
                 "Ask the routed department to compare the current report with the cited outcomes during its assessment.")
    return {"observations": observations, "next_step": next_step,
            "citations": citations, "source": citations[0]["evidence_source"]}
