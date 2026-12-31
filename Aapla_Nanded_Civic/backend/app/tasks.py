"""Celery worker and scheduler entrypoint; queue contains no citizen payloads."""
import os
from celery import Celery
from app.config import PREVIEW, REDIS_URL
from app.services.sla_jobs import refresh_sla
from app.services.action_engine import dispatch_pending
from app.services.maintenance import cleanup
from app.services import store
from datetime import datetime,timezone
if PREVIEW:
    raise RuntimeError('Use the local SLA script in preview mode.')
broker = os.getenv('CELERY_BROKER_URL') or REDIS_URL
if not broker:
    raise RuntimeError('Configure CELERY_BROKER_URL')
celery = Celery('aapla_nanded', broker=broker)
celery.conf.update(task_serializer='json', accept_content=['json'], task_ignore_result=True,
    task_acks_late=True, worker_prefetch_multiplier=1, task_soft_time_limit=240, task_time_limit=300,
    broker_connection_retry_on_startup=True, beat_schedule={'sla-refresh':{'task':'aapla.refresh_sla','schedule':300.0,'options':{'expires':290}},'action-outbox':{'task':'aapla.dispatch_actions','schedule':30.0,'options':{'expires':25}},'maintenance':{'task':'aapla.maintenance','schedule':3600.0}})
@celery.task(name='aapla.refresh_sla', autoretry_for=(__import__('sqlalchemy').exc.OperationalError,), retry_backoff=True, retry_jitter=True, max_retries=3)
def refresh():
    result=refresh_sla();store.put("ops:last:sla",datetime.now(timezone.utc).isoformat(),1800);return result

@celery.task(name="aapla.dispatch_actions",autoretry_for=(__import__("sqlalchemy").exc.OperationalError,),retry_backoff=True,retry_jitter=True,max_retries=3)
def dispatch_actions():
    result=dispatch_pending();store.put("ops:last:delivery",datetime.now(timezone.utc).isoformat(),300);return result

@celery.task(name="aapla.maintenance")
def maintenance():
    result=cleanup();store.put("ops:last:maintenance",datetime.now(timezone.utc).isoformat(),7200);return result
