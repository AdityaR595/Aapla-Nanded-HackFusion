import os
from pathlib import Path
from dotenv import load_dotenv
BASE_DIR=Path(__file__).resolve().parents[1]
load_dotenv(BASE_DIR/".env")
E=lambda k,d="":os.getenv(k,d).strip()
DEV=E("APP_ENV","production")=="development"
PREVIEW=DEV and E("LOCAL_PREVIEW")=="true"
def database_url():
    if PREVIEW: return f"sqlite:///{(BASE_DIR/'aapla_preview.db').as_posix()}"
    url=E("DATABASE_URL")
    if url: return url
    if DEV: return f"sqlite:///{(BASE_DIR/'nivaran_dev.db').as_posix()}"
    raise RuntimeError("DATABASE_URL is required")
JWT_SECRET_KEY=E("JWT_SECRET_KEY")
if len(JWT_SECRET_KEY)<32: raise RuntimeError("Set JWT_SECRET_KEY (32+ random characters)")
JWT_ALGORITHM="HS256"
JWT_EXPIRE_MINUTES=int(E("JWT_ACCESS_TOKEN_EXPIRE_MINUTES","60"))
REDIS_URL=E("REDIS_URL")
if not REDIS_URL and not DEV: raise RuntimeError("REDIS_URL is required")
MSG91_AUTH_KEY=E("MSG91_AUTH_KEY"); MSG91_TEMPLATE_ID=E("MSG91_TEMPLATE_ID")
APP_NAME=E("APP_NAME","Aapla Nanded")
LLM_PROVIDER=E("LLM_PROVIDER","heuristic"); LLM_BASE_URL=E("LLM_BASE_URL").rstrip("/"); LLM_API_KEY=E("LLM_API_KEY")
LLM_MODEL=E("LLM_MODEL","bharatgenai/Param2-17B-A2.4B-Thinking"); LOCAL_ASR_URL=E("LOCAL_ASR_URL")
DIGILOCKER_MODE=E("DIGILOCKER_MODE","sandbox" if DEV else "production")
DIGILOCKER_CLIENT_ID=E("DIGILOCKER_CLIENT_ID"); DIGILOCKER_CLIENT_SECRET=E("DIGILOCKER_CLIENT_SECRET")
DIGILOCKER_REDIRECT_URI=E("DIGILOCKER_REDIRECT_URI","http://localhost:5173/auth/digilocker/callback")
_DL="https://digilocker.meripehchaan.gov.in/public/oauth2"
DIGILOCKER_AUTHORIZE_URL=E("DIGILOCKER_AUTHORIZE_URL",_DL+"/1/authorize")
DIGILOCKER_TOKEN_URL=E("DIGILOCKER_TOKEN_URL",_DL+"/2/token")
CORS_ORIGINS=[o.strip() for o in E("CORS_ORIGINS","http://localhost:5173").split(",") if o.strip() and o.strip()!="*"]
if not DEV and DIGILOCKER_MODE != "production":
    raise RuntimeError("Production requires production DigiLocker mode")
if not DEV and E("GRIEVANCE_DATA_DIR"):
    raise RuntimeError("Synthetic training data must stay disabled in production")

if PREVIEW:
    CORS_ORIGINS=["http://localhost:5173", "http://127.0.0.1:5173"]

# The synthetic reference dataset is only enabled for local development.
DEMO_DATA_DIR = (Path(E("GRIEVANCE_DATA_DIR")) if E("GRIEVANCE_DATA_DIR") else BASE_DIR / "datasets") if DEV and (PREVIEW or E("GRIEVANCE_DATA_DIR")) else None

if not DEV:
    if E("APP_ENV","production")!="production":
        raise RuntimeError("APP_ENV must be development or production")
    if E("LOCAL_PREVIEW") == "true" or E("EXPORT_DEMO_TRACES") == "true" or E("PUBLIC_DEMO_TRACES")=="true":
        raise RuntimeError("Production prohibits local preview and synthetic tracing")
    if not CORS_ORIGINS or any(not origin.startswith("https://") for origin in CORS_ORIGINS):
        raise RuntimeError("Set an explicit HTTPS CORS origin for production")
    storage=E("ATTACHMENT_STORAGE","s3")
    if storage=="s3":
        if not E("ATTACHMENT_S3_ENDPOINT").startswith("https://") or not E("ATTACHMENT_S3_BUCKET"):
            raise RuntimeError("Configure private HTTPS object storage")
    elif storage=="volume":
        if E("ATTACHMENT_LOCAL_DIR")!="/evidence" or E("ATTACHMENT_VOLUME_ENCRYPTION_CONFIRMED")!="true":
            raise RuntimeError("Volume mode requires an approved encrypted host volume mounted at /evidence")
    else:raise RuntimeError("Production requires approved private evidence storage")
    if E("LANGSMITH_TRACING").lower()=="true" or E("LANGCHAIN_TRACING_V2").lower()=="true":
        raise RuntimeError("External automatic workflow tracing is disabled")

# A production deployment never accepts preview/local JWT or locally generated SMS OTP.
AUTH_PROVIDER=E("AUTH_PROVIDER","legacy" if DEV else "supabase")
SUPABASE_URL=E("SUPABASE_URL").rstrip("/")
SUPABASE_PUBLISHABLE_KEY=E("SUPABASE_PUBLISHABLE_KEY")
SMS_HOOK_SECRET=E("SUPABASE_SMS_HOOK_SECRET")
SMS_DELIVERY=E("SMS_DELIVERY","msg91")
if AUTH_PROVIDER not in ("legacy","supabase") or (not DEV and AUTH_PROVIDER!="supabase") or (PREVIEW and AUTH_PROVIDER!="legacy"):
    raise RuntimeError("Invalid authentication provider for this environment")
if AUTH_PROVIDER=="supabase":
    if not SUPABASE_URL.startswith("https://") or not SUPABASE_PUBLISHABLE_KEY:
        raise RuntimeError("Configure Supabase HTTPS URL and publishable key")
    if SMS_DELIVERY not in ("msg91","supabase_native"):
        raise RuntimeError("Unknown SMS delivery provider")
    if SMS_DELIVERY=="msg91" and not (MSG91_AUTH_KEY and MSG91_TEMPLATE_ID and SMS_HOOK_SECRET):
        raise RuntimeError("Configure MSG91 and Supabase SMS hook credentials")
# Only the reserved, fictional NANP number configured in the connected Supabase
# test project. Never accept fixed test OTPs in the app; Supabase verifies them.
OTP_TEST_PHONE = "+12025550101"
OTP_TEST_MODE = E("OTP_TEST_MODE", "false").lower() == "true"
if OTP_TEST_MODE and (
    not DEV or PREVIEW or AUTH_PROVIDER != "supabase" or SMS_DELIVERY != "supabase_native"
    or not CORS_ORIGINS or any(o not in ("http://localhost:8080", "http://127.0.0.1:8080") for o in CORS_ORIGINS)
):
    raise RuntimeError("OTP test mode requires isolated localhost development with Supabase native auth")
import json as _json
APPROVED_JURISDICTIONS=_json.loads(E("APPROVED_JURISDICTIONS_JSON","[]"))
if not isinstance(APPROVED_JURISDICTIONS,list) or any(not isinstance(x,str) or not x.strip() or len(x)>150 for x in APPROVED_JURISDICTIONS):
    raise RuntimeError("APPROVED_JURISDICTIONS_JSON must be an array of approved location labels")

# Production knowledge snapshot must be supplied and reviewed independently of hackathon CSVs.
APPROVED_DATA_DIR=Path(E("APPROVED_DATA_DIR")) if E("APPROVED_DATA_DIR") else None
APPROVED_DATA_SHA256=E("APPROVED_DATA_SHA256")
APPROVED_DATA_REFERENCE=E("APPROVED_DATA_REFERENCE")
APPROVED_MODEL_VALIDATED=E("APPROVED_MODEL_VALIDATED")=="true"
if APPROVED_DATA_DIR and (DEV or not APPROVED_DATA_REFERENCE or len(APPROVED_DATA_SHA256)!=64):
    raise RuntimeError("Approved knowledge requires production mode, snapshot fingerprint and approval reference")
if APPROVED_MODEL_VALIDATED and (not APPROVED_DATA_DIR or not E("APPROVED_MODEL_EVALUATION_REFERENCE")):
    raise RuntimeError("Field validated model requires approved data and evaluation reference")
KNOWLEDGE_DATA_DIR=DEMO_DATA_DIR if DEV else APPROVED_DATA_DIR
ASR_PROVIDER=E("ASR_PROVIDER","local" if LOCAL_ASR_URL else "disabled")
SARVAM_API_KEY=E("SARVAM_API_KEY")
ALLOW_HOSTED_VOICE=E("ALLOW_HOSTED_VOICE")=="true"
ALLOW_HOSTED_LLM=E("ALLOW_HOSTED_LLM")=="true"
if ASR_PROVIDER not in ("disabled","local","sarvam"):raise RuntimeError("Unknown ASR provider")
if ASR_PROVIDER=="local" and not LOCAL_ASR_URL:raise RuntimeError("LOCAL_ASR_URL required")
if ASR_PROVIDER=="sarvam" and (not SARVAM_API_KEY or not ALLOW_HOSTED_VOICE):raise RuntimeError("Sarvam ASR requires key and approved hosted voice policy")
if LLM_PROVIDER not in ("heuristic","local","openai_compatible","sarvam"):raise RuntimeError("Unknown LLM provider")
if LLM_PROVIDER=="sarvam" and (not SARVAM_API_KEY or not ALLOW_HOSTED_LLM):raise RuntimeError("Sarvam LLM requires key and approved hosted policy")
if LLM_PROVIDER in ("local","openai_compatible") and not LLM_BASE_URL:raise RuntimeError("LLM endpoint required")
if LLM_PROVIDER=="openai_compatible" and (not ALLOW_HOSTED_LLM or not LLM_BASE_URL.startswith("https://")):
    raise RuntimeError("Hosted OpenAI-compatible endpoint requires HTTPS and approval")


# Local model/ASR endpoints must be district-controlled; never classify a public hostname as local.
from urllib.parse import urlparse as _urlparse
from ipaddress import ip_address as _ip_address
def _local_endpoint(url):
    p=_urlparse(url)
    if p.scheme not in ("http","https") or p.username or p.password or p.fragment or not p.hostname:return False
    if p.hostname in {"localhost","ollama","asr","host.docker.internal"}:return True
    try:return _ip_address(p.hostname).is_private or _ip_address(p.hostname).is_loopback
    except ValueError:return p.scheme=="https" and p.hostname in {v.strip() for v in E("DISTRICT_LOCAL_MODEL_HOSTS").split(",") if v.strip()}
if LLM_PROVIDER=="local" and not _local_endpoint(LLM_BASE_URL):raise RuntimeError("Local model endpoint must be district-controlled")
if ASR_PROVIDER=="local" and not _local_endpoint(LOCAL_ASR_URL):raise RuntimeError("Local voice endpoint must be district-controlled")
