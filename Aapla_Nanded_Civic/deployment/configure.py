"""Generate per-installation secrets; never overwrite an existing installation."""
import argparse, os, secrets
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def read(path):
    return dict(line.split("=",1) for line in path.read_text().splitlines() if line.strip() and not line.lstrip().startswith("#") and "=" in line)
def write(path,data):
    fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    with os.fdopen(fd,"w") as f:
        f.write("# Installation configuration. Keep private.\n")
        for k,v in data.items():f.write(f"{k}={v}\n")
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--domain",required=True);p.add_argument("--email",required=True)
    p.add_argument("--connected-supabase",action="store_true",help="Optional EU-hosted project; requires district approval.")
    a=p.parse_args()
    import re
    if not re.fullmatch(r"[a-zA-Z0-9](?:[a-zA-Z0-9.-]*[a-zA-Z0-9])?\.[a-zA-Z]{2,63}",a.domain) or ".." in a.domain or not re.fullmatch(r"[^\s@#=]+@[^\s@#=]+\.[^\s@#=]+",a.email):p.error("Provide a public DNS name and email address.")
    paths=[ROOT/".env",ROOT/"backend/.env"]
    if any(x.exists() for x in paths):p.error("Existing .env found; edit securely rather than regenerating passwords.")
    root=read(ROOT/".env.example"); root.update(PUBLIC_DOMAIN=a.domain,ACME_EMAIL=a.email)
    for k in ("POSTGRES_PASSWORD","POSTGRES_APP_PASSWORD","REDIS_PASSWORD"):root[k]=secrets.token_hex(32)
    back=read(ROOT/"backend/.env.example")
    back.update(DATABASE_URL=f"postgresql+psycopg://nanded_app:{root['POSTGRES_APP_PASSWORD']}@db:5432/nanded",
        REDIS_URL=f"redis://:{root['REDIS_PASSWORD']}@redis:6379/0",CELERY_BROKER_URL=f"redis://:{root['REDIS_PASSWORD']}@redis:6379/1",
        JWT_SECRET_KEY=secrets.token_hex(48),CORS_ORIGINS="https://"+a.domain,ATTACHMENT_STORAGE="volume",
        NOTIFICATION_RELAY_SECRET=secrets.token_hex(48),DIGILOCKER_REDIRECT_URI="https://"+a.domain+"/auth/digilocker/callback")
    if a.connected_supabase:back.update(read(ROOT/"deployment/supabase-connected-project.env.example"))
    write(paths[0],root);write(paths[1],back)
    print("Created .env and backend/.env. Fill approved provider configuration; run deployment/preflight.py before deployment.")
if __name__=="__main__":main()
