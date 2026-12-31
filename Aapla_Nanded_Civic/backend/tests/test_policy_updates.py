"""Regression coverage for supplied live updates, separate from operational cases."""
import pytest
from app.services.live_policy import ROOT, effective, pending, validate


@pytest.mark.parametrize("example, reason", [
    ("duplicate_id", "duplicate category"),
    ("unknown_department", "department"),
    ("unknown_field", "required field"),
    ("unsafe_closure", "unsafe closure"),
])
def test_invalid_master_reports_row(example, reason):
    with pytest.raises(ValueError, match=f"row [0-9]+: .*{reason}"):
        validate(3, ROOT / "V3", ROOT / "invalid_V3" / (example + ".csv"))


def test_locality_and_revalidation():
    v2, v3, v4 = [validate(v, ROOT / f"V{v}") for v in (2, 3, 4)]
    rule = effective(v2, "C001", "Nanded")
    assert rule["department"] == "Road Inspection Cell" and rule["sla_days"] == 4
    assert not pending(rule, {"landmark":"Library"})
    local = effective(v3, "C001", "Ardhapur")
    assert local["local"] and local["sla_days"] == 1
    assert not pending(local, {"landmark":"Library", "access_blocked":False})
    answers = {"affected_sites":200, "access_blocked":False, "days_seen":3}
    assert not pending(effective(v3,"C002","Nanded"), answers)
    assert [f["field_id"] for f in pending(effective(v4,"C002","Nanded"), answers)] == ["affected_sites"]
