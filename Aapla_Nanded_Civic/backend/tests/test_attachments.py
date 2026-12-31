import base64
import io
from PIL import Image
from fastapi.testclient import TestClient
from app.main import app
from app.services import attachments, store
from app.database import get_session_factory
from app.models import Grievance
from tests.test_lifecycle import who

def test_private_evidence(tmp_path, monkeypatch):
    monkeypatch.setattr(attachments,'ROOT',tmp_path)
    monkeypatch.setattr(attachments,'MODE','local')
    store._mem.clear()
    buf=io.BytesIO(); Image.new('RGB',(10,10),'red').save(buf,format='PNG')
    photo='data:image/png;base64,'+base64.b64encode(buf.getvalue()).decode()
    with TestClient(app) as c:
        _, owner=who('evidence-owner','citizen','+919811000001')
        _, other=who('evidence-other','citizen','+919811000002')
        body={'title':'Road issue','original_text':'Road has a pothole','consent_version':'1','before_photo':photo}
        r=c.post('/api/v1/grievances',headers=owner,json=body); assert r.status_code==201,r.text
        g=r.json(); path='/api/v1'+g['beforePhoto']
        with get_session_factory()() as db:
            assert attachments.KEY.fullmatch(db.get(Grievance,g['db_id']).before_photo)
        assert c.get(path).status_code==401
        assert c.get(path,headers=other).status_code==403
        r=c.get(path,headers=owner); assert r.status_code==200 and r.content.startswith(b'\xff\xd8')
        assert 'no-store' in r.headers['cache-control']
        body['before_photo']='data:image/png;base64,AAAA'
        assert c.post('/api/v1/grievances',headers=owner,json=body).status_code==422
        assert len(list(tmp_path.rglob('*.jpg')))==1
