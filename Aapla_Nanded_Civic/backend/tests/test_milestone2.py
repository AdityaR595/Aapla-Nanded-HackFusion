from tests.test_lifecycle import who, TestClient, app
from app.services import store, otp


def test_atomic_consent_and_role_boundaries(monkeypatch):
    store._mem.clear()
    codes=[]
    monkeypatch.setattr(otp, '_send', lambda p,c: codes.append(c))
    with TestClient(app) as c:
        a='/api/v1/auth'; g='/api/v1/grievances'
        reg={'username':'m2cit','full_name':'Test Citizen','phone':'9876543211','password':'long-password-2'}
        assert c.post(a+'/register',json=reg).status_code==422
        r=c.post(a+'/register',json={**reg,'consent_version':'1'}).json()
        v=c.post(a+'/login/verify',json={'challenge_id':r['challenge_id'],'otp':codes[-1]})
        assert v.status_code==200
        h={'Authorization':'Bearer '+v.json()['access_token']}
        export='/api/v1/privacy/export'
        assert len(c.get(export,headers=h).json()['consents'])==1
        body={'title':'Leak','original_text':'water pipeline leaking','department':'Water Supply Department'}
        assert c.post(g,headers=h,json=body).status_code==422
        assert len(c.get(export,headers=h).json()['consents'])==1
        r=c.post(g,headers=h,json={**body,'consent_version':'1'})
        assert r.status_code==201, r.text
        ref=r.json()['id']
        assert len(c.get(export,headers=h).json()['consents'])==2
        _, admin=who('m2admin','admin','+919876543212')
        _, off=who('m2off','officer','+919876543213','Water Supply Department')
        wid,_=who('m2worker','worker','+919876543214','Streetlights & Electrical')
        assert c.post(g+'/'+ref+'/assign',headers=off,json={'worker_id':wid,'instructions':'Fix leak'}).status_code==404
        assert c.post(g+'/'+ref+'/citizen-confirm',headers=admin,json={'resolved':True}).status_code==403
        assert c.post(g+'/'+ref+'/start',headers=admin).status_code==403
        assert c.post(g+'/'+ref+'/override',headers=off,json={'department':'Water Supply Department','priority':'invalid'}).status_code==422
        data=c.get('/api/v1/ai/analytics',headers=off).json()
        assert all(x['fullName']=='Water Supply Department' for x in data['by_department'])
