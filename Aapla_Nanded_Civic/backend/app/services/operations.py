"""State transitions run under the grievance lock and commit with the triggering action."""
from datetime import datetime,timedelta,timezone
from graphlib import TopologicalSorter,CycleError
from fastapi import HTTPException
import re
from app import config
from app.models.grievance import Receipt
from app.services import action_engine as events, photo_checks

LEVELS=["Duty officer","Supervisor","Senior officer"]
WATER="Water Supply Department"
ROADS="Public Works Department"
LIGHT="Electricity Distribution Department"

def utc(t):
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)

def clock(g):
    return events.now()+timedelta(seconds=(g.operations or {}).get("offset",0))

def processing(db,user,stage,engine):
    provider="district classifier"
    if engine not in {"local_classifier","policy_skipped","intake_paused"}:
        provider+=" + "+config.LLM_PROVIDER+" model request (redacted report and eligible precedents)"
    db.add(Receipt(owner=user.id,purpose=stage+" / "+provider))

def task(tasks,title,department,requires,due):
    index=len(tasks)+1
    if not set(requires)<={t["id"] for t in tasks}:
        raise HTTPException(422,"Unknown dependency")
    tasks.append(dict(id=index,title=title,department=department,requires=requires,deadline=utc(due).isoformat(),
                      status="Ready",history=[],visited=[department]))
    refresh(tasks)

def refresh(tasks):
    try:list(TopologicalSorter({t["id"]:t["requires"] for t in tasks}).static_order())
    except CycleError:raise HTTPException(409,"Circular dependency")
    done={t["id"] for t in tasks if t["status"]=="Done"}
    for t in tasks:
        if t["status"] in ("Ready","Waiting"):
            t["status"]="Ready" if set(t["requires"])<=done else "Waiting"

def initialize(db,g,image,advice,user):
    processing(db,user,"Filing",advice["intake_engine"])
    tasks=[]
    report=g.description.lower()
    if advice.get("linked_tasks") and not g.is_sensitive and g.citizen_name!="Identity protected":
        for item in advice["linked_tasks"]:
            task(tasks,item["title"],item["department"],item["requires"],events.now()+timedelta(hours=item["hours"]))
    elif not g.is_sensitive and g.citizen_name!="Identity protected" and not advice["injection_flagged"] and re.search("pipe|water leak",report) and re.search("road|street ?light",report):
        task(tasks,"Repair pipe",WATER,[],g.sla_deadline)
        if re.search("street ?light",report):task(tasks,"Inspect streetlight",LIGHT,[],g.sla_deadline)
        if "road" in report:task(tasks,"Restore road",ROADS,[1],g.sla_deadline)
    g.operations=dict(tasks=tasks,before=photo_checks.describe(image,g),events=[],level=0)
    sync_reply(g)

def require_done(g):
    if any(t["status"]!="Done" for t in (g.operations or {}).get("tasks",[])):
        raise HTTPException(409,"Complete every linked task before verification.")

def modify(t,action,destination,admin,now):
    old=t["department"]
    if t["status"]=="Done":raise HTTPException(409,"Task already finished")
    if t["status"]=="Senior review":
        if not admin or action!="takeover":raise HTTPException(409,"Senior officer must take responsibility")
        t.update(status="Ready",senior=True,visited=[old])
    elif action=="transfer" and destination and destination!=old and not t.get("senior"):
        if destination in t["visited"]:
            t["status"]="Senior review"
            action="Loop stopped. Senior officer alerted"
        else:
            t["department"]=destination
            t["visited"].append(destination)
    elif action=="finish" and t["status"]=="Ready":
        t["status"]="Done"
    else:raise HTTPException(409,"Task is blocked or transition is invalid")
    t["history"].append(dict(at=now.isoformat(),origin=old,target=destination or old,action=action))

def notify(db,g,kind,key,senior):
    from app.models import User,CaseNotification
    from app.services.access import location_allowed
    from sqlalchemy import select
    action=events.emit(db,g,kind,dedupe=key)
    stmt=select(User).where(User.is_active.is_(True),User.role==("admin" if senior else "officer"))
    if not senior:stmt=stmt.where(User.department_name==g.department.name)
    for staff in db.scalars(stmt):
        if location_allowed(staff,g) and not db.scalar(select(CaseNotification.id).where(
                CaseNotification.action_id==action.id,CaseNotification.recipient_id==staff.id)):
            db.add(CaseNotification(id=events.uid(),action_id=action.id,recipient_id=staff.id))

def advance(db,g,reason,at):
    state=g.operations or {}
    if g.status=="Citizen Resolved":return
    old=state.get("level",0)
    previous=utc(g.sla_deadline).isoformat() if g.sla_deadline else None
    key="due:"+str(previous) if reason=="Deadline missed" else "dispute:"+str(events.cycle(g))
    history=state.get("events",[])
    if any(e["key"]==key for e in history):return
    level=min(old+1,2)
    details=((events.timeline(g) or [{}])[0].get("policy_details") or {})
    hours=details.get("escalation_hours") or [24,12]
    if old<2 or reason!="Deadline missed":
        g.sla_deadline=at+timedelta(hours=hours[min(level-1,len(hours)-1)])
    row=dict(key=key,reason=reason,at=at.isoformat(),previous=previous,owner=LEVELS[level],
             deadline=utc(g.sla_deadline).isoformat(),intervention=old==2)
    g.operations={**state,"level":level,"events":history+[row],"intervention":old==2}
    notify(db,g,"INTERVENTION" if old==2 else "SENIOR_REVIEW" if level==2 else "SUPERVISOR_REVIEW",key,level==2)

def awaiting(g):
    g.operations={**(g.operations or {}),"reply_due":(clock(g)+timedelta(hours=24)).isoformat(),"reminded":False,"urgent":False}

def sync_reply(g):
    details=((events.timeline(g) or [{}])[0].get("policy_details") or {})
    if g.status=="Officer Verified" or details.get("missing") or (details.get("evidence")=="before_after" and not g.before_photo):
        awaiting(g)
    elif (g.operations or {}).get("reply_due"):
        g.operations={**g.operations,"reply_due":None,"reminded":False,"urgent":False}

def tick(db,g,at):
    state=g.operations or {}
    if g.status=="Citizen Resolved":return
    if state.get("reply_due") and not state.get("reminded") and at>=datetime.fromisoformat(state["reply_due"]):
        if g.priority in ("High","Critical"):
            notify(db,g,"URGENT_REMINDER",state["reply_due"],state.get("level",0)==2)
        else:events.emit(db,g,"REPLY_REMINDER",dedupe=state["reply_due"])
        g.operations={**state,"reminded":True,"urgent":g.priority in ("High","Critical")}
    if g.sla_deadline and utc(g.sla_deadline)<=at:
        advance(db,g,"Deadline missed",at)

