from datetime import datetime,timedelta,timezone
from sqlalchemy import select
import re
from app.models import Grievance, Department
from app.agents.duplicate_agent import haversine_meters
from app.agents.semantic import embedding, cosine
from app.agents.language import normalize
from app.services.civic_data import key,knowledge_enabled
from app.config import DEV

MODEL="civic-lsa64-geo-time-v2"
def lexical_support(a,b):
    a=set(re.findall(r"[a-z0-9]{3,}",normalize(a)))-{"the","and","for","near","has","this","our","was","with","not"}
    b=set(re.findall(r"[a-z0-9]{3,}",normalize(b)))-{"the","and","for","near","has","this","our","was","with","not"}
    return len(a&b)/max(1,len(a|b))

def find_candidate(db,description, category, department, ward, lat,lng, now=None,exclude_id=None):
    if not knowledge_enabled(db) or not category or not ward or lat is None or lng is None:return None
    if not (-90<=lat<=90 and -180<=lng<=180):return None
    now=now or datetime.now(timezone.utc)
    q=embedding(description)
    if q is None:return None
    # Spatial bounding box first; exact distance verified after DB filter.
    stmt=select(Grievance).join(Department).where(
        Department.name==department,Grievance.category==category,Grievance.is_sensitive.is_(False),
        Grievance.status.in_(["Submitted","Reviewed","Assigned","In Progress","Reopened"]),
        Grievance.created_at>=now-timedelta(hours=72),Grievance.created_at<=now,
        Grievance.latitude.between(lat-.002,lat+.002),Grievance.longitude.between(lng-.003,lng+.003))
    if exclude_id is not None:stmt=stmt.where(Grievance.id!=exclude_id)
    rows=db.scalars(stmt.order_by(Grievance.created_at.desc(),Grievance.id.desc()).limit(500)).all()
    candidates=[]
    for g in rows:
        if not g.ward or key(g.ward)!=key(ward) or not g.incident_id:continue
        meters=haversine_meters(lat,lng,g.latitude,g.longitude)
        if meters>150:continue
        overlap=lexical_support(description,g.description)
        semantic=cosine(q,embedding(g.description))
        # Combined requirement avoids same-category but textually unrelated reports.
        if semantic<.78 or overlap<.20:continue
        root=db.scalar(select(Grievance).where(Grievance.incident_id==g.incident_id,
            Grievance.is_sensitive.is_(False)).order_by(Grievance.created_at,Grievance.id).limit(1))
        if not root or root.latitude is None or root.longitude is None or root.status=="Citizen Resolved":continue
        root_time=root.created_at if root.created_at.tzinfo else root.created_at.replace(tzinfo=timezone.utc)
        if now-root_time>timedelta(hours=72) or root_time>now:continue
        if haversine_meters(lat,lng,root.latitude,root.longitude)>150:continue
        if cosine(q,embedding(root.description))<.78 or lexical_support(description,root.description)<.20:continue
        candidates.append((semantic,overlap,-meters,g))
    if not candidates:return None
    sim,overlap,neg_distance,g=max(candidates,key=lambda item:(item[0],item[1],item[2],-item[3].id))
    return {"candidate":g,"similarity":round(sim,3),"lexical_support":round(overlap,3),
            "distance_meters":round(-neg_distance),"model":MODEL,"window_hours":72}


def recurrence_signal(db,description,category,department,ward,lat,lng,now=None):
    """Possible recurrence based on distinct resolved incident clusters in 90 days."""
    empty={"possible_recurrence":False,"prior_resolved_incidents":0,"window_days":90,
           "method":"semantic_geo_recurring_resolved_incidents","verified":False}
    if not knowledge_enabled(db) or not category or not ward or lat is None or lng is None:return empty
    q=embedding(description)
    if q is None:return empty
    now=now or datetime.now(timezone.utc)
    rows=db.scalars(select(Grievance).join(Department).where(
        Department.name==department,Grievance.category==category,Grievance.is_sensitive.is_(False),
        Grievance.status=="Citizen Resolved",Grievance.created_at>=now-timedelta(days=90),
        Grievance.created_at<=now,Grievance.latitude.between(lat-.002,lat+.002),
        Grievance.longitude.between(lng-.003,lng+.003)).order_by(Grievance.id.desc()).limit(500)).all()
    ids={g.incident_id or g.source_id for g in rows if g.ward and key(g.ward)==key(ward)
        and haversine_meters(lat,lng,g.latitude,g.longitude)<=150 and cosine(q,embedding(g.description))>=.78
        and lexical_support(description,g.description)>=.20}
    ids.discard(None)
    return {**empty,"possible_recurrence":len(ids)>=2,"prior_resolved_incidents":len(ids)}
