from copy import deepcopy
from datetime import datetime,timedelta
from typing import Literal
from fastapi import APIRouter,Depends,HTTPException
from pydantic import BaseModel,Field
from sqlalchemy import select,func
from app.config import PREVIEW
from app.database import get_db
from app.models import Grievance,Department,AiAuditLog,CaseAction,ActionDelivery,User
from app.models.grievance import AgentSwitch,Receipt
from app.services.security import require_roles
from app.services.access import case_scope,location_allowed
from app.services import agent_guard as guard,operations as ops,action_engine as events
from app.services.photo_checks import meters
from app.routes.grievances import _find_grievance,_can_see

router=APIRouter(prefix="/api/v1/extensions")
staff=require_roles("admin","officer")
admin=require_roles("admin")

class AreaQuery(BaseModel):
    query:str=Field(min_length=2,max_length=120)

@router.post("/areas")
def area_search(data:AreaQuery,local_only:bool=False,user=Depends(require_roles("admin","officer","worker","citizen"))):
    from app.services.area_search import places
    items=places(data.query,local_only=local_only)
    response={"items":items}
    if not items and data.query.casefold().strip().endswith(("jalna","जालना")):
        # OSM city extent only. Never save the city centre as an incident pin.
        response["viewport"]={"lat":19.918833,"lng":75.8708599}
    return response

@router.get("/security")
def security(user=Depends(admin),db=Depends(get_db)):
    switches={s.name:s.enabled for s in db.scalars(select(AgentSwitch))}
    query=select(AiAuditLog).where(AiAuditLog.grievance_code=="BLOCKED")
    return dict(agents=[dict(name=k,right=v,enabled=switches.get(k,True),locked=k in guard.LOCKED)
                for k,v in guard.RIGHTS.items()],
        total=db.scalar(select(func.count()).select_from(query.subquery())),
        blocks=[dict(agent=r.agent,reason=r.decision,at=r.created_at) for r in
                db.scalars(query.order_by(AiAuditLog.id.desc()).limit(100))])

@router.post("/security/{name}")
def control(name:str,enabled:bool,user=Depends(admin),db=Depends(get_db)):
    if name not in guard.RIGHTS or name in guard.LOCKED:raise HTTPException(403,"Mandatory or unknown control")
    db.merge(AgentSwitch(name=name,enabled=enabled))
    db.add(AiAuditLog(log_code=guard.uuid4().hex,grievance_code="CONTROL",agent=name,actor="ADMIN",
        decision="Enabled" if enabled else "Paused",human_approval="Administrator"))
    db.commit()
    return {"enabled":enabled}

@router.get("/privacy")
def privacy(user=Depends(require_roles("citizen")),db=Depends(get_db)):
    rows=[]
    for g in db.scalars(select(Grievance).where(Grievance.citizen_id==user.id).order_by(Grievance.id.desc())):
        state=g.operations or {}
        tasks=state.get("tasks",[])
        deliveries=db.execute(select(ActionDelivery.channel,ActionDelivery.state,func.count()).join(
            CaseAction,CaseAction.id==ActionDelivery.action_id).where(CaseAction.grievance_id==g.id)
            .group_by(ActionDelivery.channel,ActionDelivery.state))
        trail=events.timeline(g)
        first=(trail or [{}])[0]
        former={e["previous"]["department"] for e in trail if (e.get("previous") or {}).get("department")}
        former.update(state.get("former",[]))
        rows.append(dict(ref=g.source_id,prior=sorted(former),policy=(first.get("policy_details") or {}).get("version",1),
            memory=len(first.get("semantic_evidence") or []),forecast=bool((first.get("sla_forecast") or {}).get("prediction_available")),department=g.department.name,status=g.status,
            teams=sorted({d for t in tasks for d in t["visited"]}),worker=bool(g.assigned_worker_id),
            protected=g.citizen_name=="Identity protected" or g.is_sensitive,
            location=g.latitude is not None,aggregate=not g.is_sensitive and g.status!="Citizen Resolved" and g.latitude is not None,
            photos=int(bool(g.before_photo))+int(bool(g.after_photo))+len(state.get("archive",[])),
            answers=len(g.policy_answers or {}),queue=ops.LEVELS[state.get("level",0)],history=state.get("events",[]),
            messages=[dict(channel=c,state=s,count=n) for c,s,n in deliveries]))
    return dict(profile=dict(name=user.full_name,email=user.email,phone=user.phone,ward=user.ward),
        preview=PREVIEW,cases=rows,receipts=[dict(at=r.at,purpose=r.purpose) for r in
            db.scalars(select(Receipt).where(Receipt.owner==user.id).order_by(Receipt.id.desc()).limit(100))])

def patterns(cases):
    # Group by locality and issue; a later episode requires a confirmed intervening repair.
    groups={}
    for g in sorted(cases,key=lambda x:ops.utc(x.created_at)):
        if g.is_sensitive or not g.ward or g.latitude is None or g.longitude is None:continue
        key=(g.ward,g.category)
        point=(g.latitude,g.longitude)
        clusters=groups.setdefault(key,[])
        group=next((r for r in clusters if meters(r["point"],point)<=150),None)
        if not group:
            group=dict(point=point,records=[],ids=set(),repairs=[],episodes=1,start=ops.utc(g.created_at))
            clusters.append(group)
        at=ops.utc(g.created_at)
        incident=g.incident_id or g.source_id
        if incident not in group["ids"] and at-group["start"]>timedelta(hours=72) and any(
                group["start"]<=t<at for t in group["repairs"]):
            group["episodes"]+=1
            group["start"]=at
        group["ids"].add(incident)
        repaired=None
        if g.status=="Citizen Resolved":
            repaired=next((e.get("timestamp") for e in reversed(events.timeline(g)) if e.get("stage")=="Citizen Resolved"),None)
            if repaired:group["repairs"].append(ops.utc(datetime.fromisoformat(repaired)))
        group["records"].append(dict(ref=g.source_id,location=g.ward,date=at.date(),repair=repaired))
    return [dict(area=area,category=category,episodes=r["episodes"],records=r["records"])
        for (area,category),clusters in groups.items() for r in clusters if len(r["records"])>1]

def linked_task_view(grievance, task, authorized):
    private={"worker_id","worker_name","instructions","worker_remarks","after_photo"}
    result={k:v for k,v in task.items() if k not in ({"after_photo"} if authorized else private)}
    if authorized and task.get("after_photo"):
        result["afterPhoto"]=f"/grievances/{grievance.id}/evidence/linked-{task['id']}"
    return result


@router.get("/board")
def board(user=Depends(staff),db=Depends(get_db)):
    from app.agents.language import women_harassment_hint
    rows=[]
    visible=[]
    for g in db.scalars(case_scope(select(Grievance).order_by(Grievance.id.desc()),user)):
        state=g.operations or {}
        tasks=state.get("tasks",[])
        private=g.is_sensitive or women_harassment_hint(g.description) or women_harassment_hint(g.title)
        lead=_can_see(user,g)
        if lead and not private and g.citizen_name!="Identity protected":visible.append(g)
        if not lead and (private or g.citizen_name=="Identity protected" or not any(t["department"]==user.department_name for t in tasks)):continue
        if g.status=="Citizen Resolved":continue
        reopened=next((e for e in reversed(events.timeline(g)) if e.get("stage")=="Reopened"),{}) if g.status=="Reopened" else {}
        from app.policies.safety import redact_pii
        shared = not (private or g.citizen_name=="Identity protected")
        rows.append(dict(report=redact_pii(g.description) if shared else None,title=redact_pii(g.title) if shared else None,
            ward=g.ward if shared else None,lat=g.latitude if shared else None,lng=g.longitude if shared else None,reopenedAt=reopened.get("timestamp"),reopenNote=redact_pii(g.citizen_feedback or "") if reopened and lead and not private else "",
            address=g.address if (tasks or reopened) and not private and g.citizen_name!="Identity protected" else None,
            id=g.id,ref=g.source_id,lead=lead,category=g.category,department=g.department.name,
            priority=g.priority,language=g.language,
            status=g.status,tasks=[linked_task_view(g,t,lead or t["department"]==user.department_name) for t in tasks],created=ops.utc(g.created_at),now=ops.clock(g),
            deadline=ops.utc(g.sla_deadline) if g.sla_deadline else None,queue=ops.LEVELS[state.get("level",0)],
            history=state.get("events",[]),intervention=state.get("intervention"),urgent=state.get("urgent"),
            reminded=state.get("reminded"),reply=state.get("reply_due"),version=state.get("version",0)))
    rows.sort(key=lambda c:not (c["intervention"] or c["urgent"] or any(t["status"]=="Senior review" for t in c["tasks"])))
    return dict(cases=rows,patterns=patterns(visible),simulate=PREVIEW and user.role=="admin",
        team=user.department_name,admin=user.role=="admin",departments=list(db.scalars(select(Department.name).order_by(Department.name))))

class Change(BaseModel):
    action:Literal["add","finish","transfer","takeover","simulate","assign"]
    worker_id:int|None=None
    instructions:str=Field("",max_length=2000)
    version:int
    task:int=0
    department:str=""
    requires:list[int]=Field(default_factory=list,max_length=50)
    title:Literal["Inspect site","Repair pipe","Restore road","Inspect streetlight","Clear debris","Verify safety"]="Inspect site"
    hours:int=Field(default=24,ge=1,le=8760)

@router.post("/board/{ref}")
def update(ref:str,data:Change,user=Depends(staff),db=Depends(get_db)):
    g=_find_grievance(db,ref)
    admin=user.role=="admin"
    if not location_allowed(user,g) or g.status=="Citizen Resolved":raise HTTPException(403,"Unavailable")
    state=deepcopy(g.operations or {})
    tasks=state.setdefault("tasks",[])
    if data.version!=state.get("version",0):raise HTTPException(409,"Refresh to see the latest changes.")
    if data.action in ("add","transfer"):
        if g.status=="Officer Verified" or not db.scalar(select(Department.id).where(Department.name==data.department)):
            raise HTTPException(409,"Check department or case status.")
        if (g.is_sensitive or g.citizen_name=="Identity protected") and data.department!=g.department.name:
            raise HTTPException(403,"Protected case. Lead department only.")
    if data.action=="simulate":
        if not PREVIEW or not admin:raise HTTPException(403,"Preview administrator only")
        state["offset"]=state.get("offset",0)+data.hours*3600
    elif data.action=="add":
        if not _can_see(user,g):raise HTTPException(403,"Lead department only")
        ops.task(tasks,data.title,data.department,data.requires,ops.clock(g)+timedelta(hours=data.hours))
    else:
        t=next((t for t in tasks if t["id"]==data.task),None)
        if not admin and g.citizen_name=="Identity protected" and not _can_see(user,g):raise HTTPException(403,"Protected case")
        if not t or not admin and (t["department"]!=user.department_name or t.get("senior") or g.is_sensitive and not _can_see(user,g)):
            raise HTTPException(403,"Task owner only")
        if data.action=="assign":
            from app.policies.safety import redact_pii
            if g.is_sensitive or g.citizen_name=="Identity protected" or t["status"]!="Ready" or t.get("worker_id") or not data.instructions.strip():
                raise HTTPException(409,"This task needs to be ready, unassigned and have instructions.")
            worker=db.get(User,data.worker_id) if data.worker_id else None
            if not worker or worker.role!="worker" or not worker.is_active or worker.department_name!=t["department"] or not location_allowed(worker,g):
                raise HTTPException(404,"Field worker not found.")
            t.update(worker_id=worker.id,worker_name=worker.full_name,instructions=redact_pii(data.instructions.strip()),work_status="Assigned")
        else:
            if t.get("worker_id") and (data.action=="transfer" or data.action=="finish" and (t.get("work_status")!="Work Completed" or not t.get("after_photo"))):
                raise HTTPException(409,"Wait for the assigned worker to complete the task.")
            ops.modify(t,data.action,data.department,admin,ops.clock(g))
        ops.refresh(tasks)
        if t["status"]=="Senior review":
            ops.notify(db,g,"LOOP_STOPPED",f"{t['id']}:{data.version}",True)
    g.operations={**state,"version":data.version+1}
    if data.action=="simulate":ops.tick(db,g,ops.clock(g))
    db.commit()
    return {"saved":True}


@router.get("/linked-work")
def linked_work(user=Depends(require_roles("worker")),db=Depends(get_db)):
    from app.policies.safety import redact_pii
    items=[]
    stmt=case_scope(select(Grievance).where(Grievance.is_sensitive.is_(False),
        Grievance.status!="Citizen Resolved",Grievance.citizen_name!="Identity protected"),user)
    from app.agents.language import women_harassment_hint
    for grievance in db.scalars(stmt):
        if women_harassment_hint(grievance.description):continue
        for task in (grievance.operations or {}).get("tasks",[]):
            if task.get("worker_id")==user.id and task["department"]==user.department_name:
                items.append(dict(ref=grievance.source_id,task=task["id"],title=task["title"],
                    ward=grievance.ward,department=task['department'],category=grievance.category,
                    priority=grievance.priority,deadline=task['deadline'],
                    report=redact_pii(grievance.description),address=grievance.address,
                    lat=grievance.latitude,lng=grievance.longitude,instructions=task["instructions"],
                    afterPhoto=f"/grievances/{grievance.id}/evidence/linked-{task['id']}" if task.get("after_photo") else None,
                    status="Done" if task["status"]=="Done" else "In Progress" if task["work_status"]=="Work Completed" and not task.get("after_photo") else task["work_status"]))
    return {"items":items}


class LinkedWorkChange(BaseModel):
    action:Literal["start","complete"]
    remarks:str=Field("",max_length=2000)
    after_photo:str|None=Field(None,max_length=4_000_030)


@router.post("/linked-work/{ref}/{task_id}")
def update_linked_work(ref:str,task_id:int,data:LinkedWorkChange,user=Depends(require_roles("worker")),db=Depends(get_db)):
    from app.policies.safety import redact_pii
    grievance=_find_grievance(db,ref)
    state=deepcopy(grievance.operations or {})
    task=next((t for t in state.get("tasks",[]) if t["id"]==task_id),None)
    if (not task or task.get("worker_id")!=user.id or task["department"]!=user.department_name
            or grievance.is_sensitive or grievance.citizen_name=="Identity protected"
            or not location_allowed(user,grievance)):
        raise HTTPException(404,"Work order not found.")
    expected="Assigned" if data.action=="start" else "In Progress"
    legacy_completion = data.action=="complete" and task.get("work_status")=="Work Completed" and not task.get("after_photo")
    if grievance.status=="Citizen Resolved" or task["status"]!="Ready" or (task.get("work_status")!=expected and not legacy_completion):
        raise HTTPException(409,"This work order cannot be updated.")
    if data.action=="complete":
        if not data.remarks.strip():
            raise HTTPException(422,"Enter completion remarks.")
        if not data.after_photo:
            raise HTTPException(422,"Upload a completion photo.")
        from app.services import attachments
        task.update(work_status="Work Completed",worker_remarks=redact_pii(data.remarks.strip()),
                    after_photo=attachments.save(data.after_photo))
    else:
        task["work_status"]="In Progress"
    state["version"]=state.get("version",0)+1
    grievance.operations=state
    db.commit()
    return {"saved":True}
