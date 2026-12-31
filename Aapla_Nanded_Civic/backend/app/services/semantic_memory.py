"""Persisted local embeddings; PostgreSQL pgvector exact cosine, portable fallback.
Eligibility is checked in SQL again at retrieval, including the category master.
"""
from sqlalchemy import select, delete, text
from app.models import HistoricalCase, HistoricalEmbedding, CategoryPolicy, DatasetManifest, CivicDepartment
from app.agents.semantic import embedding, cosine, MODEL_VERSION
from app.policies.safety import redact_pii
from app.services.civic_data import knowledge_source, knowledge_enabled

def eligible():
    return (HistoricalCase.resolution_date.is_not(None), HistoricalCase.sensitive.is_(False),
            HistoricalCase.identity_hiding.is_(False), CategoryPolicy.sensitive.is_(False),CategoryPolicy.identity_hiding.is_(False))

def sync_memory_index(db):
    if not knowledge_enabled(db):return 0
    manifest=db.get(DatasetManifest,1)
    if not manifest:return 0
    if db.get_bind().dialect.name=="postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(7052)"))
    rows=db.scalars(select(HistoricalCase).join(CategoryPolicy).where(*eligible())).all()
    existing={r.grievance_id:r for r in db.scalars(select(HistoricalEmbedding))}
    valid={r.grievance_id for r in rows}
    for gid,item in existing.items():
        if gid not in valid or item.model_version!=MODEL_VERSION or item.fingerprint!=manifest.fingerprint:
            db.delete(item)
    db.flush()
    count=0
    for row in rows:
        item=existing.get(row.grievance_id)
        if item and item.model_version==MODEL_VERSION and item.fingerprint==manifest.fingerprint:continue
        vec=embedding(redact_pii(row.complaint_text))
        if vec is not None:
            db.add(HistoricalEmbedding(grievance_id=row.grievance_id,model_version=MODEL_VERSION,fingerprint=manifest.fingerprint,embedding=vec));count+=1
    return count

def retrieve(db,query,category,limit=3,query_vector=None):
    if not knowledge_enabled(db) or not category:return []
    q=query_vector if query_vector is not None else embedding(redact_pii(query))
    if q is None:return []
    manifest=db.get(DatasetManifest,1)
    if not manifest:return []
    limit=min(max(int(limit),1),10)
    method="latent_semantic_cosine"
    if db.get_bind().dialect.name=="postgresql" and db.scalar(text("SELECT EXISTS (SELECT 1 FROM pg_extension WHERE extname='vector')")):
        # Exact cosine on 800-row approved evaluation dataset; no client values interpolated.
        import json
        result=db.execute(text("""
           SELECT h.grievance_id, 1-(CAST(CAST(v.embedding AS text) AS vector(64)) <=> CAST(:query AS vector(64))) AS score
           FROM demo_case_embeddings v JOIN demo_historical_cases h ON h.grievance_id=v.grievance_id
           JOIN demo_category_policies p ON p.category_id=h.category_id
           WHERE h.category_id=:category AND NOT h.sensitive AND NOT h.identity_hiding AND NOT p.sensitive AND NOT p.identity_hiding
             AND h.resolution_date IS NOT NULL AND v.model_version=:version AND v.fingerprint=:fp
           ORDER BY score DESC,h.grievance_id LIMIT :lim
        """),dict(query=json.dumps(q),category=category,version=MODEL_VERSION,fp=manifest.fingerprint,lim=limit)).all()
        scored=[(max(0,min(1,float(score))),db.get(HistoricalCase,gid)) for gid,score in result]
        method="pgvector_cosine"
    else:
        rows=db.execute(select(HistoricalCase,HistoricalEmbedding).join(CategoryPolicy,HistoricalCase.category_id==CategoryPolicy.category_id)
          .join(HistoricalEmbedding,HistoricalEmbedding.grievance_id==HistoricalCase.grievance_id)
          .where(HistoricalCase.category_id==category,*eligible(),HistoricalEmbedding.model_version==MODEL_VERSION,
                 HistoricalEmbedding.fingerprint==manifest.fingerprint)).all()
        scored=sorted([(cosine(q,v.embedding),r) for r,v in rows],key=lambda pair:(-pair[0],pair[1].grievance_id))[:limit]
    return [dict(id=r.grievance_id,title=redact_pii(r.complaint_text),status=r.status,
        department=db.get(CivicDepartment,r.department_id).department_name,ward=r.locality,similarity=round(score,3),
        submission_date=r.submission_date.isoformat(), resolution_date=r.resolution_date.isoformat(),
        days_to_resolution=(r.resolution_date - r.submission_date).days,
        resolution=redact_pii(r.resolution_text)[:400] if knowledge_source(db) == "SYNTHETIC_DEMO" else None,
        resolution_actor=r.resolution_actor, evidence_source=knowledge_source(db),retrieval_method=method,model=MODEL_VERSION,
        advisory_only=True) for score,r in scored if score>=.20]
