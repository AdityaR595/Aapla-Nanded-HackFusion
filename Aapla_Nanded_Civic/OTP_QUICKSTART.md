# Aapla Nanded — OTP-ready local staging release

**Demo only.** The configured Supabase project hosts the test identity in eu-west-1.
Do not enter real citizen data or expose this environment on the public internet.
No fixed OTP is validated by the application itself. Supabase supplies and verifies
the test challenge. Live SMS (MSG91 or another approved provider) is a separate
production acceptance step. Supabase's test OTP configuration has an expiry.

## Upgrade the existing Mac installation

1. Extract this ZIP beside your existing `Aapla_Nanded_Final` folder. Keep the old folder.
   Open Docker Desktop and wait until the engine is running.
2. Open Terminal in the **new** `Aapla_Nanded_OTP_Ready` folder.
3. Copy existing local configuration using:

   ```bash
   python3 deployment/setup_otp_staging.py --from ../Aapla_Nanded_Final
   ```

   This preserves the database and Valkey passwords, JWT signing secret and
   configured AI keys; it never prints them. If the old folder is elsewhere,
   give its actual path instead. The installer expects the original installation's
   generated 64-hex-character DB/Valkey passwords and will stop rather than
   reset or overwrite secrets. It does not copy real data or claim production approval.
4. Start or update the existing staging project (same name preserves existing
   Docker volumes; do not run `down -v`):

   ```bash
   docker compose -p aapla-staging -f docker-compose.yml -f docker-compose.staging.yml up -d --build db redis migrations api web worker scheduler
   ```

5. Confirm readiness and open the site:

   ```bash
   curl http://127.0.0.1:8080/ready
   open http://127.0.0.1:8080
   ```

   Expect `{"status":"ready","database":"connected","security_store":"shared"}`.
   The gateway is disabled and the web port is restricted to localhost.

## Test registration and returning login

Choose **Citizen → Registration → Phone + OTP**. Use synthetic details:
Demo Citizen, desired username (e.g. otp_citizen), the reserved fictional phone
`+12025550101`, locality Nanded, English, and an adult test DOB (e.g. 2000-01-01).
Confirm privacy consent, request the OTP, and enter the test code already saved
in Supabase (no text message will arrive). Never share tokens or live user OTPs.
Success opens the citizen dashboard. Sign out; wait at least 60 seconds from the
last OTP request if needed; select **Phone OTP** and use the same test number and
code. The local account should reopen. If the phone is already registered, use
the login panel rather than registering twice.

Other role cards remain visible; staff login is deliberately disabled in this
single-number mode. Staff authorization cannot be proven using a public fixed
test code. Use the separate existing offline preview for reviewing panels, or
a separately configured real-SMS staging project with approved test staff
accounts and authenticator-app MFA.

## Fresh installation instead of upgrading

First stop the older staging project (do not delete its volumes).
Run `python3 deployment/setup_otp_staging.py` without --from, then use project
name `aapla-otp` rather than `aapla-staging` in the command above. Do not reuse
the old project name with newly generated database credentials.

## If something fails

- `Enter a valid Indian mobile number`: make sure the staging override is
  included and the amber local-test banner appears.
- `OTP provider could not issue a code`: verify the Supabase test number is
  still configured, phone provider is enabled, and the test configuration has
  not expired. Do not send requests to a real number in test mode.
- `Too many requests`: wait 60 seconds for provider resend cooldown; the app
  also applies challenge and daily limits.
- `Account already registered`: choose citizen Phone OTP login with the same test number.
- `Connection refused`: `docker compose -p aapla-staging -f docker-compose.yml -f docker-compose.staging.yml ps -a`
  and inspect unhealthy services. Ensure old services are not holding port 8080.
- The original production compose, deployment preflight, India phone
  validation, and staff invitation + TOTP MFA remain separate. Disable/remove
  all Supabase fixed test numbers before production. Configure approved SMS
  sender/template and hook or an approved native provider, production-region
  and data/privacy approvals, and validate real delivery and staff MFA.
  Do not deploy the local staging overlay.

## Test report

See `OTP_TEST_RESULTS.txt` for actual executed checks and exclusions.
