from tests.test_lifecycle import who, TestClient, app
from app.services import store, area_search
from app.services.linked_issues import detect


def test_area_search_and_issue_detection():
    assert area_search.places("SGGS College")[0]["address"].endswith("Nanded")
    assert area_search.places("Vishnupuri")[0]["lat"] > 19
    for report in ("There is no water and electricity in my house",
                   "no electricity and water", "पाणी आणि वीज नाही", "पानी और बिजली नहीं है"):
        assert set(detect(report)) == {"C004","power"}
    assert not detect("No water and electricity is working")


def test_one_reference_two_teams():
    store._mem.clear()
    with TestClient(app) as client:
        _,cit=who("joint-cit","citizen","+919800009991")
        _,water=who("joint-water","officer","+919800009992","Water Supply Department")
        _,power=who("joint-power","officer","+919800009993","Electricity Distribution Department")
        text="There is no water and electricity in my house"
        draft=client.post("/api/v1/ai/intake",headers=cit,json={"text":text,"ward":"Nanded"}).json()
        assert len(draft["linked_tasks"])==2
        payload=dict(title=draft["title"],original_text=text,ward="Nanded",consent_version="1")
        filed=client.post("/api/v1/grievances",headers=cit,json=payload).json()
        assert set(filed["linkedDepartments"])=={t["department"] for t in draft["linked_tasks"]}
        url="/api/v1/extensions/board"
        for headers in (power,water):
            board=client.get(url,headers=headers).json()
            case=next(c for c in board["cases"] if c["ref"]==filed["id"])
            task=next(t for t in case["tasks"] if t["department"]==board["team"])
            data=dict(action="finish",version=case["version"],task=task["id"])
            if headers==power:
                assert client.post(url+"/"+str(case["id"]),headers=water,json=data).status_code==403
            assert client.post(url+"/"+str(case["id"]),headers=headers,json=data).status_code==200

