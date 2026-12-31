from types import SimpleNamespace
from fastapi import HTTPException
import pytest
from app.routes.grievances import check_evidence
from app.services.area_search import places


def test_after_only_requires_manual_review_and_proof():
    g = SimpleNamespace(operations={},before_photo=None,
        timeline_json='[{"policy_details":{"evidence":"before_after"}}]')
    with pytest.raises(HTTPException):
        check_evidence(g,"after","worker report")
    with pytest.raises(HTTPException):
        check_evidence(g,None,"inspected",manual=True)
    check_evidence(g,"after","inspected",manual=True)
    g.before_photo="before"
    check_evidence(g,"after","")
    with pytest.raises(HTTPException):
        check_evidence(g,None,"inspected")


@pytest.mark.parametrize("name",["Vishnu Puri", "Vishnupuri, Nanded", "विष्णुपुरी", "SGGS College",
    "Ward 10 — Taroda Naka", "Nanded", "Kinwat", "Ardhapur", "Shivaji Nagar", "CIDCO"])
def test_local_place_pin(name):
    points=places(name,local_only=True)
    assert len(points)==1
    assert 18<points[0]["lat"]<20.5 and 76<points[0]["lng"]<79

