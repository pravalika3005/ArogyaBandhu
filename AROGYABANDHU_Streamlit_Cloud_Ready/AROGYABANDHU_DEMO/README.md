# AROGYABANDHU — Rural Healthcare Network

Python + Streamlit application with separate patient, ASHA, doctor, administrator and ambulance-response workspaces. SQLite is used for local development; PostgreSQL is supported for hosted multi-user deployments.

## First-time setup (Windows)

1. Extract the project ZIP.
2. Copy `.env.example` to `.env` and set a unique administrator username and strong password in `BOOTSTRAP_ADMIN_USER` and `BOOTSTRAP_ADMIN_PASSWORD`. Keep `.env` private; never commit it.
3. Double-click `run_windows.bat`.
4. Open the local Streamlit URL shown in the terminal (normally `http://localhost:8501`).
5. Sign in using the administrator credentials you configured. From **Users & patient allocation**, create ASHA, doctor and ambulance operator accounts. Enter verified phone numbers, state/district and accurate GPS coordinates for each responder.
6. Patients create their own accounts using **Create an account** on the sign-in page.

There are no preloaded demo accounts or fictional patient records. The first administrator is created only when bootstrap credentials are configured. Staff accounts are created by the administrator; patient self-registration is open.

## Emergency SOS routing

1. A patient opens **Emergency SOS**, confirms consent, enters a callback phone number and village/landmark, and captures GPS coordinates (or enters coordinates manually).
2. On SOS submission, an emergency incident is stored with the location, coordinates, callback number, emergency type and description.
3. The system assigns the nearest registered ASHA worker when coordinates are available (otherwise it tries the patient's allocated ASHA or an ASHA in the same district).
4. It assigns an active ambulance-response account, preferring the same district and state and then the nearest registered ambulance account with coordinates.
5. The same incident appears in the assigned ASHA's **Emergency response** page and the assigned ambulance operator's **24/7 Ambulance response dashboard**. The ambulance dashboard displays the patient location, callback number, emergency details, ASHA contact and navigation links. The ambulance operator can acknowledge, update dispatch status, add response notes and close the incident.
6. The administrator can monitor incidents and assignees in **Emergency control room**.

**Important:** Dashboard routing is in-app routing, not a connection to a government ambulance dispatch system. A registered ambulance operator must be logged into the hosted application and actively monitor the queue. SMS alerts to both the assigned ASHA and ambulance account can be attempted when valid Twilio credentials and phone numbers are configured. SMS delivery is not guaranteed and is not an acknowledgement. `AMBULANCE_DISPATCH_PHONE` can additionally notify an organization-owned dispatch phone.

This app is not connected to government 108/102/112 dispatch and cannot guarantee 24x7 ambulance availability or response. For a life-threatening emergency, call **112** directly. Before live operation, obtain authorization and a technical integration from the relevant state/district ambulance operator, define shifts and backup escalation, and conduct end-to-end tests with the response organization.

## Configure SMS (optional)

Set these in the private `.env` file or hosting secrets:

- `TWILIO_ACCOUNT_SID`
- `TWILIO_AUTH_TOKEN`
- `TWILIO_FROM_NUMBER`
- `AMBULANCE_DISPATCH_PHONE` (optional additional dispatch recipient)

Each ASHA and ambulance operator account should have a verified phone number. Configure and test the provider's India messaging permissions, sender registration and delivery before relying on SMS.

## Run locally (Linux/macOS)

```bash
cp .env.example .env
# Edit .env and set BOOTSTRAP_ADMIN_USER and BOOTSTRAP_ADMIN_PASSWORD
chmod +x run_local.sh
./run_local.sh
```

## Deploy on Streamlit Community Cloud (online)

**Important:** Community Cloud's local filesystem is not durable. Do not use the default SQLite database for real hosted patient accounts or SOS records. Configure a managed PostgreSQL database first (for example, a PostgreSQL service from Neon or Supabase), then store its connection URL in Streamlit Cloud Secrets. The app is configured to require PostgreSQL when `AROGYA_REQUIRE_POSTGRES = "1"` is set.

1. Create a private GitHub repository and upload the contents of this `AROGYABANDHU_DEMO` folder to the repository root. Keep `app.py`, `db.py`, `services.py`, `districts.py`, and `requirements.txt` together at the root. Do not upload `.env`, `.streamlit/secrets.toml`, database files, or real patient data.
2. Create a managed PostgreSQL database. Copy its connection URL and ensure SSL is enabled. Use a strong unique database password.
3. Open [Streamlit Community Cloud](https://share.streamlit.io/) and sign in with GitHub. Choose **Create app**, select your repository and branch, and set the main file path to `app.py`.
4. In **Advanced settings → Secrets**, paste the values from `.streamlit/secrets.toml.example`, replacing the database URL, administrator username and password. Keep `AROGYA_REQUIRE_POSTGRES = "1"`. Add Twilio/OpenAI secrets only if those services are configured.
5. Choose Python 3.12 in Advanced settings, deploy, and review the app logs if startup fails.
6. Sign in with the bootstrap administrator username/password. Create and verify ASHA, doctor and ambulance operator accounts, including phone numbers and accurate service-area coordinates. Patients can self-register.
7. Test patient SOS from a separate browser/device and verify that the same incident appears in both responder dashboards and that the ambulance status update persists.

The first administrator is created once when the database is first initialized. After confirming that the administrator can sign in, remove `BOOTSTRAP_ADMIN_PASSWORD` (and optionally `BOOTSTRAP_ADMIN_USER`) from Community Cloud Secrets and save. Do not delete the administrator account from the database.

**Hosted limitations:** Streamlit Community Cloud is suitable for a prototype/pilot, not a guaranteed 24/7 emergency dispatch service. Responders need to monitor the app; SMS requires Twilio and successful provider delivery; official 108/102/112 dispatch is not integrated. Use a managed PostgreSQL database with backups and restrict access to the app/repository. Do not enter real patient data until security, privacy, clinical and operational reviews are complete.

## Deploy with Docker Compose

1. Copy `.env.example` to `.env` and replace all placeholder credentials.
2. Run `docker compose up --build -d`.
3. Put the application behind HTTPS. Do not expose the database port publicly.
4. Create and verify staff accounts, responder rosters, coordinates and service areas.

## Other modules

The app includes patient records, appointments, doctor consultation notes, ASHA follow-ups and health-kit readings, medicine/facility records, maps, multilingual health assistant scaffolding and conservative symptom screening. Facility listings must be entered and verified by an administrator. Symptom guidance is not a diagnosis or clinically validated triage tool. AI, voice and SMS integrations depend on external services and configuration.

## Production readiness

This is a working application prototype, not a certified production healthcare or emergency-dispatch system. Before handling real patient data, complete security/privacy review, HTTPS, encryption, backups, access controls, consent and retention workflows, audit monitoring, clinical governance, local-language clinical validation, verified facility data, responder agreements and emergency dispatch integration. Use PostgreSQL rather than local SQLite for a hosted multi-user deployment.

## Existing database from an earlier demo build

The application no longer creates sample accounts or synthetic records. If you previously ran a version that seeded demo data, back up your database and start with a fresh database before using this build if you do not want those old records retained. For local SQLite, stop the app and remove `data/arogyabandhu_v2.db`; the next launch creates an empty database and the configured bootstrap administrator.

## Run in local/offline mode

The app's core local workflows (patient registration/login, local SQLite records, ASHA/ambulance accounts, SOS incident storage and in-app responder dashboards) can run on one computer or on a local network without internet **after Python and the core packages have been installed**.

### One-time preparation (requires internet)

- On Windows, run `run_windows.bat` once. It creates `.venv` and installs the full feature set.
- On Linux/macOS, run `./run_local.sh` once.
- Alternatively, install only the offline core dependencies with `python -m pip install -r requirements-offline.txt` inside your virtual environment.

### Start without internet

- Windows: double-click `run_windows_offline.bat`.
- Linux/macOS: run `./run_local_offline.sh`.
- Open `http://localhost:8501` on the same computer. For a local-network pilot, configure Streamlit's server address and firewall deliberately; do not expose patient data on an untrusted network.

### What works offline and what does not

- **Works locally:** patient registration/login, SQLite patient records, staff login, ASHA/ambulance dashboards, database-based SOS assignment, incident status updates and local audit records.
- **Needs internet or external configuration:** GPS permission/provider availability, online map tiles and map links, Twilio SMS, OpenAI AI chat, gTTS speech playback, Jitsi video calls, and first-time package installation.
- If GPS cannot be acquired, enter the patient's latitude/longitude manually. The SOS still stores the village/landmark. Without coordinates, nearest-worker selection falls back to district/state matching.
- Offline mode is a local demonstration/pilot mode, not a connection to official ambulance dispatch. It cannot send alerts to responders who are on different devices unless the app and database are hosted on a reachable shared server/local network.

## Run the SOS database smoke test

After installing the core dependencies, run:

```bash
python verify_sos_workflow.py
```

This test creates a temporary SQLite database, verifies that a patient SOS is assigned to an ASHA and ambulance account, confirms both responder inbox filters can see the same incident and checks that `En route` is saved. It does not create sample records in your real application database and does not replace browser/GPS/SMS testing.
