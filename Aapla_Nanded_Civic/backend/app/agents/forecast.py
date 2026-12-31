"""Data-driven conditional survival forecast with right censoring.
The dataset is synthetic; forecasts estimate historical cohort behavior, not verified outcomes.
"""
from datetime import date, datetime, timezone
from collections import defaultdict
from sqlalchemy import select, func
from app.config import DEV
from app.models import HistoricalCase, CategoryPolicy
from app.services.civic_data import key,knowledge_source

MODEL="kaplan-meier-conditional-v1"
def unavailable(reason, sample=0):
    return dict(prediction_available=False,model=MODEL,reason=reason,completed_sample=0,
                sample_size=sample,breach_probability=None,escalation_recommended=False,
                source="SYNTHETIC_DEMO")
def survival(observations,t):
    if not observations:return None
    # No extrapolation after the last recorded observation.
    if t>max(x[0] for x in observations):return None
    s=1.0; at_risk=len(observations)
    groups=defaultdict(lambda:[0,0])
    for duration,event in observations:groups[duration][0 if event else 1]+=1
    for duration,(events,censored) in sorted(groups.items()):
        if duration>t: break
        if at_risk<=0:break
        s*=1-events/at_risk
        at_risk-=events+censored
    return s
def estimate(observations, age_days, deadline_days):
    if age_days<0 or deadline_days<0:return unavailable("invalid_time")
    total=len(observations); completed=sum(event for _,event in observations)
    at_risk=sum(d>=age_days for d,_ in observations)
    if total<10 or completed<5 or at_risk<5:return unavailable("insufficient_cohort_support",total)
    if age_days>=deadline_days:
        return dict(prediction_available=False,model=MODEL,reason="deadline_reached",sample_size=total,
                    completed_sample=completed,breach_probability=None,escalation_recommended=False,source="SYNTHETIC_DEMO")
    start=survival(observations,age_days); end=survival(observations,deadline_days)
    if start is None or end is None or start<=1e-10:return unavailable("insufficient_followup",total)
    p=min(1,max(0,end/start))
    return dict(prediction_available=True,model=MODEL,source="SYNTHETIC_DEMO",
        sample_size=total,completed_sample=completed,censored_sample=total-completed,at_risk=at_risk,
        age_days=round(age_days,2),deadline_days=round(deadline_days,2),
        breach_probability=round(p,3),escalation_recommended=p>=.60,
        reason="Historical cohort conditional on still being open; not a verified forecast.")
def cohort(db,category):
    return db.scalars(select(HistoricalCase).join(CategoryPolicy).where(
        HistoricalCase.category_id==category,HistoricalCase.sensitive.is_(False),
        HistoricalCase.identity_hiding.is_(False),CategoryPolicy.sensitive.is_(False),
        CategoryPolicy.identity_hiding.is_(False))).all()
def observation_cutoff(db):
    a,b=db.execute(select(func.max(HistoricalCase.submission_date),func.max(HistoricalCase.resolution_date))).one()
    return max((d for d in (a,b) if d),default=None)
def observations(rows,cutoff):
    if cutoff is None:return []
    return [((min(r.resolution_date or cutoff,cutoff)-r.submission_date).days,
             bool(r.resolution_date and r.resolution_date<=cutoff))
            for r in rows if r.submission_date<=cutoff and (r.resolution_date is None or r.resolution_date>=r.submission_date)]
def predict(db,category,taluka,age_days,deadline_days):
    source=knowledge_source(db)
    if not source or not category:return {**unavailable("approved_history_unavailable"),"source":"UNAVAILABLE"}
    rows=cohort(db,category)
    cutoff=observation_cutoff(db)
    if not cutoff:return unavailable("history_unavailable")
    local=[r for r in rows if taluka and key(r.taluka)==key(taluka)]
    local_result=estimate(observations(local,cutoff),age_days,deadline_days)
    scope="category_and_taluka"
    if not local_result["prediction_available"]:
        local_result=estimate(observations(rows,cutoff),age_days,deadline_days);scope="district_category"
    local_result.update(source=source,cohort_scope=scope,observation_cutoff=str(cutoff),
        historical_area_reports_90d=sum(0<=(cutoff-r.submission_date).days<=90 for r in local),
        recurrence_signal="historical same-category report count; not verified repeat incidents")
    return local_result


def synthetic_backtest():
    """At submission, predict on pre-cutoff as-observed data. Report Brier and coverage.
    Outcomes after cutoff never enter the training cohort; censored outcomes before
    deadline are excluded from scoring, not treated as successful closure.
    """
    if not DEV:return {"available":False,"reason":"Independent approved temporal evaluation required"}
    from app.agents.dataset import HIST,CATS,yes
    import math
    rows=[r for r in HIST if not yes(r["sensitive"]) and not yes(r["identity_hiding"])
        and not yes(CATS[r["category_id"]]["sensitive"]) and not yes(CATS[r["category_id"]]["identity_hiding"])]
    if not rows:return {"available":False}
    days=sorted(date.fromisoformat(r["submission_date"]) for r in rows)
    cutoff=days[int(.7*len(days))]
    observed=max(date.fromisoformat(d) for r in rows for d in (r["submission_date"],r["resolution_date"]) if d)
    training=defaultdict(list)
    for r in rows:
        start=date.fromisoformat(r["submission_date"]);end=date.fromisoformat(r["resolution_date"]) if r["resolution_date"] else None
        if start<=cutoff:
            training[r["category_id"]].append(((min(end or cutoff,cutoff)-start).days,bool(end and end<=cutoff)))
    squared=[];eligible=0
    for r in rows:
        start=date.fromisoformat(r["submission_date"]);end=date.fromisoformat(r["resolution_date"]) if r["resolution_date"] else None
        if start<=cutoff:continue
        sla=int(r["sla_days"])
        if end is None and (observed-start).days<sla:continue
        eligible+=1
        est=estimate(training[r["category_id"]],0,sla)
        if not est["prediction_available"]:continue
        actual=int(end is None or (end-start).days>sla)
        squared.append((est["breach_probability"]-actual)**2)
    return {"available":bool(squared),"test_eligible":eligible,"test_scored":len(squared),
            "coverage":round(len(squared)/eligible,4) if eligible else None,
            "brier_score":round(sum(squared)/len(squared),4) if squared else None,
            "training_observed_through":str(cutoff),"source":"synthetic temporal evaluation; not field-validated"}
