"""Fail closed before deploying with a missing, simulated or unapproved capability."""
import argparse, hashlib, json, re
from pathlib import Path
from urllib.parse import urlparse
from configure import ROOT,read
def check(core=False):
    errors=[]
    if not (ROOT/".env").is_file() or not (ROOT/"backend/.env").is_file():return ["Run deployment/configure.py first."]
    r=read(ROOT/".env");b=read(ROOT/"backend/.env");g=lambda k:b.get(k,"").strip()
    def need(ok,label):
        if not ok:errors.append(label)
    def fields(names):
        for k in names.split():need(bool(g(k)),k+" is required")
    for k in ("POSTGRES_PASSWORD","POSTGRES_APP_PASSWORD","REDIS_PASSWORD"):need(bool(re.fullmatch("[0-9a-f]{64}",r.get(k,""))),k+" must be generated (64 hex chars)")
    domain=r.get("PUBLIC_DOMAIN","")
    need(bool(re.fullmatch(r"[a-zA-Z0-9.-]+\.[a-zA-Z]{2,63}",domain)) and ".." not in domain,"PUBLIC_DOMAIN needs a real DNS hostname")
    need(bool(r.get("ACME_EMAIL")),"ACME_EMAIL required")
    need(g("DATABASE_URL")==f"postgresql+psycopg://nanded_app:{r.get('POSTGRES_APP_PASSWORD')}@db:5432/nanded","DATABASE_URL must match generated application DB credentials")
    for k,i in (("REDIS_URL",0),("CELERY_BROKER_URL",1)):need(g(k)==f"redis://:{r.get('REDIS_PASSWORD')}@redis:6379/{i}",k+" must match generated broker credentials")
    need(len(g("JWT_SECRET_KEY"))>=64,"JWT_SECRET_KEY requires 64+ random characters")
    need(g("CORS_ORIGINS")=="https://"+domain,"CORS_ORIGINS must match the TLS domain")
    need(g("APP_ENV")=="production" and g("AUTH_PROVIDER")=="supabase","Production requires Supabase")
    for k in ("LOCAL_PREVIEW","OTP_TEST_MODE","EXPORT_DEMO_TRACES","PUBLIC_DEMO_TRACES","LANGCHAIN_TRACING_V2","LANGSMITH_TRACING"):need(g(k).lower()!="true",k+" cannot be enabled in production")
    need(not g("GRIEVANCE_DATA_DIR"),"Synthetic dataset disabled in production")
    fields("SUPABASE_URL SUPABASE_PUBLISHABLE_KEY AUTH_PROVIDER_REGION_APPROVAL_REFERENCE SMS_PROVIDER_APPROVAL_REFERENCE TRIAGE_DEPARTMENT")
    need(g("SUPABASE_URL").startswith("https://"),"SUPABASE_URL must use HTTPS")
    need(g("SUPABASE_PUBLISHABLE_KEY").startswith("sb_publishable_"),"Use the Supabase publishable key, not secret/service role")
    need(g("SMS_DELIVERY") in ("msg91","supabase_native"),"Select a real SMS provider")
    if g("SMS_DELIVERY")=="msg91":fields("MSG91_AUTH_KEY MSG91_TEMPLATE_ID SUPABASE_SMS_HOOK_SECRET")
    try:
        d=json.loads(g("APPROVED_DEPARTMENTS_JSON"));j=json.loads(g("APPROVED_JURISDICTIONS_JSON"))
        need(isinstance(d,dict) and bool(d) and all(isinstance(k,str) and isinstance(v,int) and not isinstance(v,bool) and v>0 for k,v in d.items()) and g("TRIAGE_DEPARTMENT") in d,"Approved department mapping and triage department required")
        need(isinstance(j,list) and bool(j) and all(isinstance(v,str) and v.strip() for v in j),"Approved jurisdiction labels required")
    except (ValueError,TypeError):errors.append("Invalid approved departments/jurisdictions JSON")
    if g("ATTACHMENT_STORAGE")=="volume":need(g("ATTACHMENT_LOCAL_DIR")=="/evidence" and g("ATTACHMENT_VOLUME_ENCRYPTION_CONFIRMED")=="true","Confirm approved encrypted host volume before evidence storage")
    elif g("ATTACHMENT_STORAGE")=="s3":
        fields("ATTACHMENT_S3_ENDPOINT ATTACHMENT_S3_BUCKET ATTACHMENT_S3_REGION AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY")
        need(g("ATTACHMENT_S3_ENDPOINT").startswith("https://"),"Evidence endpoint must use HTTPS")
    else:errors.append("Select approved evidence storage (volume or s3)")
    if not core:
        fields("APPROVED_DATA_DIR APPROVED_DATA_SHA256 APPROVED_DATA_REFERENCE APPROVED_MODEL_EVALUATION_REFERENCE APPROVED_DIRECTORY_FILE MAP_PROVIDER_APPROVAL_REFERENCE")
        need(g("APPROVED_MODEL_VALIDATED")=="true","Complete district model evaluation before automated routing")
        host=ROOT/r.get("APPROVED_DATA_HOST_DIR","deployment/approved-data")
        need(g("APPROVED_DATA_DIR")=="/approved-knowledge","Approved snapshot must mount at /approved-knowledge")
        files={k:k for k in ("department_directory.csv","grievance_category_master.csv")};files["mock_grievance_history.csv"]="approved_grievance_history.csv"
        try:
            hashes={v:hashlib.sha256((host/v).read_bytes()).hexdigest() for k,v in files.items()}
            need(hashlib.sha256(json.dumps(hashes,sort_keys=True).encode()).hexdigest()==g("APPROVED_DATA_SHA256"),"Approved knowledge fingerprint does not match")
            directory=Path(g("APPROVED_DIRECTORY_FILE")).relative_to("/approved-knowledge")
            data=json.loads((host/directory).read_text())
            need(bool(data.get("approval_reference") and data.get("verified_on")) and isinstance(data.get("entries"),list),"Approved directory review metadata missing")
        except (OSError,ValueError,TypeError):errors.append("Install approved knowledge CSVs and directory JSON under approved-data")
        need(g("LLM_PROVIDER") in ("local","sarvam","openai_compatible"),"Configure validated LLM (local or approved hosted)")
        need(g("ASR_PROVIDER") in ("local","sarvam"),"Configure local or approved Sarvam speech recognition")
        if "sarvam" in (g("LLM_PROVIDER"),g("ASR_PROVIDER")):fields("SARVAM_API_KEY")
        if g("ASR_PROVIDER")=="sarvam":need(g("ALLOW_HOSTED_VOICE")=="true","Hosted voice requires approval")
        if g("LLM_PROVIDER") in ("sarvam","openai_compatible"):need(g("ALLOW_HOSTED_LLM")=="true","Hosted LLM requires approval")
        if g("ASR_PROVIDER")=="local":fields("LOCAL_ASR_URL")
        if g("LLM_PROVIDER") in ("local","openai_compatible"):fields("LLM_BASE_URL LLM_MODEL")
        fields("LANGFUSE_PUBLIC_KEY LANGFUSE_SECRET_KEY LANGFUSE_BASE_URL")
        need(g("EXPORT_PRIVATE_TRACES")=="true" and g("LANGFUSE_BASE_URL").startswith("https://"),"Private approved HTTPS trace service required")
        need(len(g("NOTIFICATION_RELAY_SECRET"))>=32,"Notification relay signing secret required")
        hosts=g("NOTIFICATION_APPROVED_HOSTS").split(",")
        for k in ("NOTIFICATION_EMAIL_URL","NOTIFICATION_WHATSAPP_URL","NOTIFICATION_WEBHOOK_URL"):
            url=urlparse(g(k));need(url.scheme=="https" and url.hostname in [x.strip() for x in hosts] and not url.username and not url.password,k+" requires approved HTTPS relay")
        mapurl=urlparse(g("MAP_TILE_TEMPLATE"));local=any((ROOT/"tiles").rglob("*.png"))
        need(local or (mapurl.scheme=="https" and mapurl.hostname==g("MAP_TILE_APPROVED_HOST") and mapurl.hostname!="tile.openstreetmap.org" and all(g("MAP_TILE_TEMPLATE").count("{"+k+"}")==1 for k in ("z","x","y"))),"Approved district map tile source required")
    return errors
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--core",action="store_true",help="Explicit reduced capability installation; not full production acceptance.");args=p.parse_args()
    errors=check(args.core)
    if errors:
        print("Deployment blocked:\n - "+"\n - ".join(errors));raise SystemExit(1)
    print("Configuration check passed. Live provider delivery, external approvals and backup recovery still require acceptance tests.")
    if args.core:print("CORE ONLY: advanced AI, voice, directory, tiles, traces or notifications may be unavailable.")
