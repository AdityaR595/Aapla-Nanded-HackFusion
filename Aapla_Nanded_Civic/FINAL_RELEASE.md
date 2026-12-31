# Aapla Nanded — final deployment release candidate

This package supersedes all earlier deployment instructions. It retains the four original role-specific portals and all six mandatory agent capabilities. It is a production-oriented candidate, not a certified or live-deployed government service. No citizen data, fake active grievances, secret credentials or default staff accounts are packaged. The three event-supplied synthetic CSVs are restricted to localhost evaluation.

## 1. Review locally (no phone/credentials)

Install Python 3.12 and Node 22+, open a terminal in the extracted folder:
- Mac/Linux: `bash preview.sh`
- Windows PowerShell: `.\preview.ps1` (or from CMD: `powershell -NoProfile -ExecutionPolicy Bypass -File .\preview.ps1`)
- Open http://127.0.0.1:5173/preview. Choose citizen, worker, officer or admin.
- Create your own grievance; assign, upload work evidence, verify, confirm/dispute. Preview is strictly local; it generates demo accounts on demand and simulated delivery receipts. The synthetic reference history is not active grievances.

## 2. First clean production deployment (Linux Docker host recommended)

Prerequisites: approved India-region infrastructure, Docker Engine + Compose v2, Python 3, public DNS name pointing to host, TCP 80/443, encrypted disks (database, broker, evidence, backup and host logs), operational monitoring, approval for all providers. Do not expose any database or internal service ports. This is a single-host deployment, not HA.

Run from the project directory:
```sh
python3 deployment/configure.py --domain YOUR_REAL_DOMAIN --email YOUR_REAL_OPERATOR_EMAIL
```

This generates different secrets per installation, never overwrites them, and creates root `.env` and `backend/.env`. Keep both private. Choose an approved Supabase region before adding public URL/publishable key. A connected project was found in eu-west-1; optional `--connected-supabase` loads only its public configuration. Do not use it for live district data without explicit region authorization, or provision an approved project instead.

Fill the backend config from the table below; never commit credential files. For production volume storage set `ATTACHMENT_VOLUME_ENCRYPTION_CONFIRMED=true` only after verifying encryption. Alternatively configure private HTTPS S3-compatible encrypted storage.

Run:
```sh
python3 deployment/preflight.py
bash deployment/deploy.sh
```

On Windows use `python deployment/configure.py ...`, `python deployment/preflight.py` and `powershell -NoProfile -ExecutionPolicy Bypass -File deployment/deploy.ps1` with Docker Desktop (server hosting strongly recommended). The production deploy script checks config, builds containers, waits for HTTPS /ready and fails rather than advertising unready service. A deliberate `--core` (PowerShell `-Core`) permits a reduced capability service; not full acceptance.

The Caddy gateway is the only public network entry. It provisions TLS on a reachable DNS name. Nginx serves the original React UI, API and tiles same-origin. PostgreSQL/pgvector stores cases and audit events; Valkey supplies replay protection, rate limits and the Celery queue; API runs behind gunicorn; one Celery beat schedules worker jobs. Migration runs before API. Fresh DB only: upgrading an existing database requires a verified staging backup and migration rehearsal. Do not run `docker compose down -v` against a real service.

Provision first administrator from trusted root console only:
```sh
docker compose exec api python -m scripts.create_admin district_admin +91YOUR_APPROVED_NUMBER
```
Replace with actual authorized phone; enter appointment reference and deliver the one-time invitation securely. No public role selection in production; citizens self-register and verify phone, staff receive invitations and enroll TOTP. Application permissions are authoritative server-side, not Supabase user-editable metadata.

## 3. Configuration and external acceptance

| Feature | Configuration / acceptance |
|---|---|
| Supabase + MSG91 phone OTP | SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY, AUTH_PROVIDER_REGION_APPROVAL_REFERENCE, MSG91_AUTH_KEY, MSG91_TEMPLATE_ID, SUPABASE_SMS_HOOK_SECRET, SMS_PROVIDER_APPROVAL_REFERENCE. Enable phone sign-in, configure Send SMS HTTP hook to the exact route in MILESTONE_6.md, approve DLT template, receive real handset SMS, verify expiration / replay / rate limits. |
| Access | Initial admin console invitation, staff scope and MFA, role escalation attempts, disabled account sessions. |
| District policy + RAG + SLA | Place authorized, de-identified district CSVs under deployment/approved-data. Never rename synthetic CSV as real. Use `python backend/scripts/approved_snapshot_fingerprint.py deployment/approved-data`, record approval SHA/reference, APPROVED_DATA_DIR=/approved-knowledge, jurisdiction/department JSON and triage department. Read MILESTONE_7.md for schema and approval procedure. |
| LLM / voice | Approved Sarvam AI key and consent settings, or district controlled model/ASR endpoints; validate Marathi, Hindi and English user inputs and model quality on real approved evaluation cases. Offline rules/manual review are fallback, not equal to live inference. |
| Langfuse | District-approved private HTTPS host, keys, EXPORT_PRIVATE_TRACES=true. Public share links are only for isolated synthetic demos, never live complaints; run judge demo with separate data/account. |
| Notifications | Configure allowlisted signed HTTPS email/WhatsApp/webhook endpoints; source receiver in backend/integrations/relay.py can be deployed separately with durable PostgreSQL receipt storage and approved SMTP, MSG91 WhatsApp, n8n credentials. A real receipt and real delivery are different; verify both. |
| GIS and official directory | Approved local tile PNGs or MAP_TILE_TEMPLATE + MAP_TILE_APPROVED_HOST, approval reference; set an approved directory JSON file in /approved-knowledge with reviewed contacts and helplines. Verify tile rights and attribution. |
| DigiLocker and government identity federation | Existing integration skeleton is not certified or live-enabled without official partner credentials, callback approval and district governance. Phone possession is not proof of residence or citizenship. |
| Operations | Confirm admin Operations shows recent worker heartbeats, knowledge state, queue counts and configured channels. Test retry, outage handling, and privacy request review. |

Directory JSON shape: `{"approval_reference":"actual reference","verified_on":"YYYY-MM-DD","entries":[{"group":"leadership","name":"approved public official","designation":"approved title","phone":"approved public number","email":"approved public email","location":"approved office"}],"helplines":[]}`. Groups: leadership, collectorate, sdo, tahsil. Only reviewed official public contacts.

## 4. Backups, rollback and security

- Set BACKUP_AGE_RECIPIENT to authorized public age recovery key and BACKUP_DIR to a protected off-host destination. Run `bash deployment/backup.sh`; install age first. For a consistent case/evidence recovery checkpoint, pause writes in a scheduled maintenance window, back up DB and evidence together, then resume. S3 requires separate versioned backups.
- Keep recovery private key offline with authorized custodians. Verify SHA256SUMS; decrypt into isolated restricted staging and restore with pg_restore and evidence tar after provisioning an empty DB from the same image. Validate access, migration head, evidence ownership, counts and restore time. Never restore into live production without review.
- Use a release digest, monitored certificate renewal, restricted host SSH, provider key rotation, encrypted off-host backup and alerting. Pin verified image digests on the actual deployment host. No public logs of user submissions or secrets. Define the district retention, lawful basis, incident response, grievance and privacy request policy before go-live.
- An encrypted volume setting is an operator acknowledgement, not proof that data is encrypted. No legal compliance or security certification is claimed.
- Do not scale beat replicas; multiple API and worker replicas require DB pool sizing, load tests and shared encrypted evidence storage. For multi-host HA, use managed/clustered PostgreSQL with failover, shared broker, S3 and load-balanced ingress. This release is single-host.

## 5. Final acceptance (required before real citizens)

1. Confirm real OTP arrival/verification and expiry/replay handling; invalid phone, under-age registration, duplicate account, logout, staff MFA and revocation.
2. Verify citizen-to-officer-to-worker-to-officer-to-citizen closure and dispute with evidence. Test routine policy-authorized resolution after proof; sensitive and identity-hiding cases must never auto-close/reject.
3. Confirm Marathi/Hindi/English voice/text, user confirmation, precedent and confidence, affected population, grouping (every citizen retains reference), SLA pre-breach alert and autonomous action.
4. Verify real external deliveries and private trace; test no consent, timeout, provider reconnect, no premature success and sensitive restrictions.
5. Confirm map tiles, cross-role privacy, per-jurisdiction access, hotspot suppression, privacy requests and authorized staff review.
6. Verify migration on PostgreSQL, Valkey and Celery, HTTPS readiness, backups and restore, dependency/image scans, browser tests, load/soak tests and penetration review in staging.

The local automated test suite and browser production compile results are in FINAL_TEST_RESULTS.txt. External services and end-to-end live deployment are not verified by unit tests. All dependencies must be available to the target build machine. The CI workflow repeats SQLite, disposable PostgreSQL and frontend build on a compatible runner.
