from datetime import datetime,timezone,timedelta
from sqlalchemy import delete
from app.database import get_session_factory
from app.models import CivicSession,DemoTraceShare
def cleanup():
    now=datetime.now(timezone.utc)
    with get_session_factory().begin() as db:
        sessions=db.execute(delete(CivicSession).where(CivicSession.expires_at<now-timedelta(days=1))).rowcount
        shares=db.execute(delete(DemoTraceShare).where(DemoTraceShare.expires_at<now)).rowcount
    return {"expired_sessions":sessions,"expired_demo_shares":shares}
