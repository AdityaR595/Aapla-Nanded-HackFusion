"""LangGraph analysis. DB access is serialized outside parallel nodes.
Only structured, bounded data enters the graph. All branch results are advisory.
"""
from typing import TypedDict
from datetime import timedelta, datetime, timezone
from sqlalchemy import select, func
from langgraph.graph import StateGraph, START, END
from app.models import Grievance
from app.services.civic_data import resolve_policy, historical_precedents


class Analysis(TypedDict, total=False):
    gate: dict
    references: list
    forecast: dict
    nearby: int
    memory: dict
    incident: dict
    predictive: dict
    jurisdiction: dict
    decision: dict
    recommendation: str
    restricted: bool


def supervisor(s):
    return {"restricted": s["gate"]["requires_human_review"]}


def memory(s):
    return {"memory": {"method": "versioned_semantic_cosine", "cases": s["references"]}}


def incident(s):
    return {"incident": {"recent_same_area_category": s["nearby"], "merged": False}}


def predictive(s):
    return {"predictive": s["forecast"]}


def jurisdiction(s):
    p = s["gate"]["policy"] or {}
    return {"jurisdiction": {"department_id": p.get("department_id") if s["gate"]["jurisdiction_match"] else None,
                            "priority": p.get("default_priority"), "sla_days": p.get("sla_days")}}


def governance(s):
    review = s["restricted"] or not s["jurisdiction"]["department_id"]
    return {"decision": {"review": review, "close": False, "reject": False}}


def action(s):
    return {"recommendation": "human_review" if s["decision"]["review"] else "routing_advice"}


def compile_graph():
    graph = StateGraph(Analysis)
    for node in (supervisor, memory, incident, predictive, jurisdiction, governance, action):
        graph.add_node(node.__name__ + "_agent", node)
    graph.add_edge(START, "supervisor_agent")
    branches = ["memory_agent", "incident_agent", "predictive_agent", "jurisdiction_agent"]
    graph.add_conditional_edges("supervisor_agent",
        lambda s: ["jurisdiction_agent"] if s["restricted"] else branches, branches)
    for branch in branches:
        graph.add_edge(branch, "governance_agent")
    graph.add_edge("governance_agent", "action_agent")
    graph.add_edge("action_agent", END)
    return graph.compile()


GRAPH = compile_graph()


def analyse(db, state, query=None):
    gate = state.get("policy")
    if gate is None:
        gate = resolve_policy(db, state["category_id"], state["taluka"], state["confidence"],
                              state["sensitive"], state["injection"])
    inputs = {"gate": gate}
    from app.services.agent_guard import allowed, clean
    rows = []
    policy = gate["policy"]
    # Missing locality prevents automatic routing, but allows advisory history.
    # Every other review reason blocks retrieval and precedent generation.
    if policy and allowed(db,"Memory","retrieve",gate) and set(gate["reason_codes"]) <= {"UNKNOWN_OR_OUTSIDE_JURISDICTION"}:
        rows = historical_precedents(
            db, query or policy["subcategory"], policy["category_id"], query_vector=state.get("_query_vector"),
        )
    rows=[r for r in rows if clean(db,r)]
    references = [{key: row[key] for key in ("id", "similarity", "retrieval_method")} for row in rows]
    if not gate["requires_human_review"]:
        inputs["references"] = references
        from app.agents.forecast import predict
        inputs["forecast"] = predict(db, policy["category_id"], state["taluka"], 0,
                                     state.get("sla_hours", policy["sla_hours"]) / 24) if allowed(db,"Forecast","estimate",gate) else {}
        inputs["nearby"] = db.scalar(select(func.count()).select_from(Grievance).where(
            Grievance.category == policy["subcategory"], Grievance.ward == state["taluka"],
            Grievance.is_sensitive.is_(False), Grievance.status != "Citizen Resolved",
            Grievance.created_at >= datetime.now(timezone.utc) - timedelta(hours=72),
        )) if allowed(db,"GIS","compare",gate) else 0
    result = GRAPH.invoke(inputs, config={"recursion_limit": 10, "max_concurrency": 4})
    output = {k: result[k] for k in ("memory", "incident", "predictive", "jurisdiction", "decision", "recommendation") if k in result}
    if rows:
        output["memory"] = {"method": "versioned_semantic_cosine", "cases": references}
    output["references"] = rows
    return output
