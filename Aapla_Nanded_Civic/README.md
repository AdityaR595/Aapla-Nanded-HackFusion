## Combined preview · Extensions 1–7

Read [DEMO.md](DEMO.md) for setup, role switching, the seven demo workflows and the citizen privacy centre. Earlier release and OTP notes below describe other configurations.

## Extension 1 · Live policy management

Start the local preview with preview.ps1 on Windows or bash preview.sh on macOS/Linux. The preview uses a separate synthetic SQLite database. On first start the launcher applies migrations through 0013.

File a pothole report in Nanded and leave it open. Choose Change portal, Administrator, then Policy Management. Select C001 and Nanded. Validate and preview V2, compare the district rule and the projected case deadline, then activate. Return to the citizen's case list to supply the landmark. The same reference stays open throughout. Use the department selector on the portal screen to view the new officer queue.

After V2, choose any of the four invalid V3 examples to see the row and reason. Choose Valid V3 and continue to V4. The comparison selectors also show previously activated versions. The four bundled configuration files per version can be replaced together through the file picker. Use only synthetic data. The 24,000 evaluation examples are excluded from operational data. V4 escalation windows are recorded for Extension 7.

> **Local OTP-ready release:** Start with [OTP_QUICKSTART.md](OTP_QUICKSTART.md). This is a localhost-only acceptance environment; live SMS and district production approvals are separate.

# Aapla Nanded — Final production release candidate

**Start with [FINAL_RELEASE.md](FINAL_RELEASE.md). It supersedes older deployment instructions.** Live provider and district approval are mandatory; the preview remains isolated.

# Milestone 6 — Civic Identity & Access Engine

**Read [MILESTONE_6.md](MILESTONE_6.md) for current production authentication, migration, configuration and outstanding gates.** Milestone 6 supersedes earlier 5.3 auth instructions; local preview remains unchanged.

# Aapla Nanded — Milestone 5.3 Autonomous Action Engine

The four original v3 portals and landing page are retained, connected to the 5.2B FastAPI, SQL database and LangGraph orchestration. This is a **local evaluation release**, not an approved live government service. See MILESTONE_5_3.md, MILESTONE_5_2C.md, MERGE_NOTES.md and PRODUCTION_STATUS.md.

## Start preview without OTP (Mac / Linux)
Install Python 3.12 and Node.js 22 or 24. Extract the ZIP, open a terminal inside the extracted folder, then:
```bash
bash preview.sh
```

## Windows (no WSL needed)
Install Python 3.12 (with Python Launcher) and Node.js 22 or 24. Open Command Prompt in the extracted project folder:
```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\preview.ps1
```
The Windows launcher is supplied but was not executed in this Linux environment.

Both scripts open a localhost-only backend and Vite frontend. Visit **http://127.0.0.1:5173/preview** and pick a portal. The local demo requires no account, password or OTP. Production and staging continue to use their configured authentication. Choose the same department for the officer and worker to test assignment. The demo users are generated on demand in local SQLite only. There are no seeded live complaints. The synthetic historical CSV remains for evaluation and is not shown as active cases. Keep the terminal open; Ctrl+C stops the preview. Never publish preview to the Internet.

## Milestone 5.3
Action Centre, private Case Updates, durable mock delivery receipts, automatic pre-deadline escalation, duplicate group updates, and verified routine closure are now integrated. See MILESTONE_5_3.md for the workflow, simulation boundaries and demo steps. Migration 0008 adds the action workflow tables.

## Milestone 5.2C
This build adds local multilingual civic phrase interpretation, a temperature-calibrated category classifier, 64-dimensional latent-semantic case embeddings with versioned database storage, exact pgvector cosine when the PostgreSQL extension is installed (portable fallback for SQLite), conservative semantic/geographical/time grouping, conditional Kaplan–Meier SLA forecasting and recurring-incident alerts. No AI API key is required for the local preview. Draft and filing run the same policy and evidence checks. The cited guidance uses eligible completed records from the 800-case synthetic history; protected cases are excluded. Citations link the observations to case IDs, locations, dates and recorded outcomes. An optional configured model can rank retrieved citations; local generation produces the cited observations even without a model. All supplied CSVs remain synthetic and separate from live data. See the milestone notes for evaluation, constraints and verification.

Existing local databases should be backed up and migrated with `python -m alembic upgrade head` before launching 5.3. Migration 0007 creates the synthetic precedent embedding table; preview startup indexes eligible completed, non-protected history. Do not import synthetic data into production.

## Test the workflow
1. Open Citizen. Enter a synthetic complaint (e.g. damaged road in Nanded), select Nanded taluka, and click the map or use GPS. Run the AI analysis; inspect and confirm the draft.
2. Switch to Officer. The preview officer/worker belong to Public Works Department. If the matter is routed elsewhere, an administrator must provision the proper staff or authorized officer must review routing. Assign to the worker.
3. Switch to Field Worker. Start the assignment and upload an after-photo with remarks. Return to Officer to verify the evidence.
4. Switch to Citizen to inspect before/after proof, confirm closure or dispute and reopen.
5. Switch to Admin for GIS, density circles, live analytics, staff provisioning, CSV export, audit logs, official directory and the restored 5.2B agent playground. Playground tests are independent of real complaints.

## Maps
Local preview uses OpenStreetMap tiles with attribution; the internet and tile service must be available. Map markers and public density circles come from the API, not seeded points. Public hotspots show approximate cells of at least three active non-sensitive reports. A blank map without reports is expected.
In a production build the default tile source is the local /tiles/{z}/{x}/{y}.png service. Supply approved tiles in the tiles directory or configure an approved HTTPS map provider through MAP_TILE_TEMPLATE and MAP_TILE_APPROVED_HOST. See FINAL_RELEASE.md. No map tiles are bundled. Third-party tiles may reveal the viewed area; use a district-controlled provider in production.

## Authentication & privacy
Password and citizen phone-only registration/login use the backend OTP challenge and verification endpoints. Staff need admin provisioning and password plus OTP. In local development SMS is not sent; the one-time code is logged by the backend terminal. Do not use real personal data in preview. Production uses Supabase verification and the signed MSG91 delivery hook (or explicitly configured Supabase SMS provider); staff are invited and use TOTP MFA. DigiLocker federation is disabled in production until approved. Voice supports district-controlled ASR or an approved Sarvam account; if unconfigured the app reports unavailability and text intake works. The original directory is reference information inherited from v3 and has not been freshly verified.

## Verification and deployment
The included dist was built from the merged source. To rebuild, from frontend run npm ci and npm run build with the required config. From backend, with dependencies installed, run python -m pytest -q (install pytest if needed). PostgreSQL tests require a fresh disposable TEST_DATABASE_URL. See PRODUCTION_STATUS.md for Docker and staging gates. Never use the test suite against a real database.

## Gemini Live in the Citizen portal

On Windows, extract the project, open PowerShell in its root, and run:

```powershell
powershell -ExecutionPolicy Bypass -File .\preview-gemini.ps1
```

Enter your Gemini key at the hidden prompt. In the Citizen portal, select the
headset icon in the header, give consent, choose a language, and start the call.
Use a fictional complaint. Give the issue, ward or locality and a public
landmark. When asked about a photo, say yes to open the manual attachment step.
The same call continues after you upload or skip the photo. When the structured
complaint is ready, end the call to fill the description and available form
fields. Confirm or adjust the suggested pin and category before you generate
the draft. Unmatched ward names and landmarks require manual selection.
The photo stays with the grievance form. Gemini receives only the upload result,
without the photo.

The Gemini gateway runs only in local preview. The standard preview command
continues to work without a Gemini key. The key is server-side and the gateway
does not store call audio or conversation transcripts. Audio and typed replies
are streamed to Google after consent. Report text transferred to the existing
form follows the normal draft and filing workflow.

Before enabling the gateway for real citizens, connect its session authorization
to deployed citizen accounts, configure HTTPS and secure WebSocket forwarding,
use a shared ticket/rate-limit store if the gateway runs across instances,
and confirm the provider's data-handling terms. Keep private complaints on the
regular intake path until hosted voice is approved for that data.
