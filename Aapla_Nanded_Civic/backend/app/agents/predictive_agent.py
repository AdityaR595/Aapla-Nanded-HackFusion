from datetime import datetime, timezone


def compute_sla_risk_score(
    priority: str,
    status: str,
    sla_deadline: datetime | None,
    linked_count: int = 1,
    active_worker_load: int = 1,
) -> dict:
    if status == "Citizen Resolved":
        return {"risk_score": 0, "risk_level": "Low", "escalation_required": False, "factors": ["Resolved"]}

    priority_base = {"Critical": 58, "High": 42, "Medium": 24, "Low": 12}.get(priority, 25)
    stage_bonus = {
        "Reopened": 28,
        "Submitted": 18,
        "Reviewed": 14,
        "Assigned": 10,
        "In Progress": 6,
        "Work Completed": 4,
        "Officer Verified": 2,
    }.get(status, 10)

    cluster_bonus = min((linked_count - 1) * 7, 18)
    workload_bonus = min(active_worker_load * 3, 12)
    deadline_bonus = 0
    factors = [f"Priority={priority} (+{priority_base})", f"Stage={status} (+{stage_bonus})"]

    if sla_deadline is not None:
        now = datetime.now(timezone.utc)
        dl = sla_deadline if sla_deadline.tzinfo else sla_deadline.replace(tzinfo=timezone.utc)
        hours_left = (dl - now).total_seconds() / 3600.0
        if hours_left <= 0:
            deadline_bonus = 25
            factors.append("SLA breached (+25)")
        elif hours_left < 12:
            deadline_bonus = 18
            factors.append(f"{round(hours_left, 1)}h left (+18)")
        elif hours_left < 24:
            deadline_bonus = 10
            factors.append(f"{round(hours_left, 1)}h left (+10)")

    if cluster_bonus:
        factors.append(f"{linked_count} linked citizen reports (+{cluster_bonus})")

    score = min(99, max(5, priority_base + stage_bonus + cluster_bonus + workload_bonus + deadline_bonus))
    level = "Critical" if score >= 80 else ("High" if score >= 60 else ("Medium" if score >= 35 else "Low"))
    return {
        "risk_score": score,
        "risk_level": level,
        "escalation_required": score >= 80,
        "factors": factors,
    }
