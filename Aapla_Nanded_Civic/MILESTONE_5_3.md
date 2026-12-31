# Milestone 5.3 — Autonomous Action Engine

This release extends the tested 5.2C AI intelligence and v3-derived UI. It is a working **local hackathon evaluation build**, not a live government deployment.

## Journey
1. Citizen confirms the structured draft. Server recomputes the category, confidence, jurisdiction, sensitive/identity-hiding flags and policy from the supplied master/directory; client suggestions do not grant authority.
2. Agent workflow commits with case and action ledger in a single database transaction. Routine eligible case: ROUTED. Protected, uncertain or out-of-policy case: REVIEW_QUEUED. Sensitive/critical case also generates PRIORITY_REVIEW.
3. A historical conditional SLA risk >= 0.60 (if an adequate cohort exists) generates PREDICTIVE_ALERT before the deadline; actual breach generates DEADLINE_BREACHED. Alerts are persistent, deduplicated by case/reopen cycle and require officer attention. Acknowledgement does not close a case. Reopen creates its own escalation.
4. Normal worker assignment → start → completion proof → officer verification → citizen resolution or dispute. If an eligible routine issue has **already** been resolved, an officer can attest and upload actual proof without creating a redundant work order. The server rechecks policy, then requests citizen confirmation. On affirmative confirmation the action engine records ROUTINE_FINALIZED automatically. It never invents proof, independently determines that a repair occurred, auto-rejects or autonomously closes sensitive cases.
5. Duplicate grouping shares aggregate progress notifications, not citizen identities, other references, or case status. Each citizen separately retains and controls their own complaint.
6. Every action creates an event; citizen and assigned worker inboxes enforce current ownership. Eligible non-sensitive notifications and mock department webhook IDs enter the outbox. Simulated email/WhatsApp/webhooks use persisted local receiver receipts (no network calls or real contact details). Retries are bounded (five attempts), with exponential backoff. Sensitive/identity-hiding cases have no external delivery; delivery-time policy is rechecked.
7. Officers see their department's live action ledger, escalations, and delivery statuses. Administrators see district-wide actions and have a development-only scheduler control. Preview runs a bounded delivery poll and SLA scan every 15s. Celery beat schedules SLA every 5 minutes and deliveries every 30 seconds outside preview; production external adapters are held.
8. Existing Langfuse spans are exported only when development opt-in EXPORT_DEMO_TRACES=true and actual credentials are configured, for synthetic playground runs only. The playground can create a local unauthenticated capability link to a strictly redacted trace (24-hour expiry; names/model IDs/outcome only). Link is localhost-only in preview and is NOT a hosted public Langfuse link. A project trace URL is displayed if an SDK export returns it; actual hosted visibility and permissions require staging verification. Never expose the preview server publicly.

## Demo sequence
- Launch via preview.sh (macOS/Linux) or preview.ps1 (Windows).
- Demo Citizen: select Ardhapur, pin map, file "A pothole has developed near Lahan and two-wheelers are swerving around it." Inspect Case Updates. Demo Officer belongs to Public Works. For a legitimately already-resolved routine case, select it, attest actual evidence and upload JPEG/PNG; citizen then explicitly confirms. Use synthetic test evidence ONLY in preview.
- File a synthetic sensitive complaint and inspect review/priority escalation in Admin Action Centre. The routine shortcut must be unavailable.
- File two matching reports near the same location/time; separate reference IDs, aggregate group updates, no silent closure. Admin Action Centre shows forecast alerts if historical threshold is reached. Use process pending actions or wait for scheduler.
- Admin Agent Playground: start synthetic run, confirm and run, generate redacted link. Admin Action Centre: view simulated receipts. Actual provider credentials are not required for this demo.

## Database and architecture
Alembic 0008: case_actions, case_notifications, action_deliveries, mock_delivery_receipts, case_escalations, demo_trace_shares. Existing records retained. Back up an existing database and upgrade head first. Existing historical cases do not become live complaints. Runtime data and uploaded photos are not included in ZIP.

API /api/v1/actions: inbox, inbox/{id}/read, dashboard, escalations/{id}/ack, process (development admin), demo-traces/{run_id}/share (development admin), demo-traces/{token} (redacted development capability). /api/v1/grievances/{reference}/routine-verify requires staff role and department scope, current policy, evidence and attestation. PostgreSQL outbox uses locked batches; SQLite uses an immediate transaction. Production concurrency/load, provider delivery, real data validation and retention require staging.

## Remaining milestones
6: Production-grade identity integration (Supabase OTP or approved district provider, staff provisioning, verified sessions; no self-assigned privileged role).
7: Approved real integrations (district-supported multilingual ASR/model, notification providers, Langfuse hosted synthetic trace, approved policy/history).
8: PostgreSQL/Redis/Celery staging, security/privacy/load/restore checks, accessibility, deployment, final demo/evaluation. Synthetic data and preview identities disabled in production.
