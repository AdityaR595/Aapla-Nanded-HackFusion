"""One fail-closed district case visibility policy for lists and individual records."""
from app.services import identity
from app.models import Grievance,Department
def scoped(u):
    return identity.enabled() and u.role in ("admin","officer","worker")
def case_scope(stmt,u):
    if scoped(u):
        if u.role!="admin":
            stmt=stmt.where(Grievance.ward==u.jurisdiction) if u.jurisdiction else stmt.where(False)
        if not u.can_review_sensitive or u.role=="worker":
            stmt=stmt.where(Grievance.is_sensitive.is_(False))
    return stmt
def location_allowed(u,g):
    if not scoped(u):return True
    if u.role!="admin" and (not u.jurisdiction or g.ward!=u.jurisdiction):return False
    return not g.is_sensitive or (u.can_review_sensitive and u.role!="worker")
