from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from sqlalchemy import select, func
from app.database import get_session_factory
from app.models import Department, Grievance, AiAuditLog
from app.services.store import hit, put, take
from app.services.sla_jobs import refresh_sla

def test_local_counter_and_single_use():
    with ThreadPoolExecutor(max_workers=8) as pool:
        assert sorted(pool.map(lambda _: hit('test-concurrent',60), range(100))) == list(range(1,101))
        put('test-once','value',60)
        assert sum(pool.map(lambda _: take('test-once'),range(20))) == 1

def test_sla_repeatable():
    with get_session_factory()() as db:
        dept = db.scalar(select(Department))
        if dept is None:
            dept=Department(name='Test SLA',sla_hours=24); db.add(dept); db.flush()
        db.add(Grievance(source_id='TEST-SLA-M4',title='Test',description='Synthetic',department_id=dept.id,sla_deadline=datetime.now(timezone.utc)-timedelta(hours=1),status='Submitted'))
        db.commit()
    refresh_sla(); refresh_sla()
    with get_session_factory()() as db:
        g=db.scalar(select(Grievance).where(Grievance.source_id=='TEST-SLA-M4'))
        assert g.sla_risk_score>=80 and g.status=='Submitted'
        assert db.scalar(select(func.count()).select_from(AiAuditLog).where(AiAuditLog.grievance_code==g.source_id,AiAuditLog.agent=='SLA Monitor'))==1
