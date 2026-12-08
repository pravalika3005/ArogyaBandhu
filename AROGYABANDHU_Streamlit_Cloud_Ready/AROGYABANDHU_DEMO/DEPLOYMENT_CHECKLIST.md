# Deployment acceptance checklist

Do not call this production-ready until all items are verified by the deploying organization.

## Infrastructure
- [ ] PostgreSQL managed/hosted with encrypted storage and automated backups
- [ ] HTTPS, HSTS, secure cookies, firewall and private database network
- [ ] Secrets stored in a secrets manager, not source control
- [ ] Monitoring, alerting, log retention and disaster recovery tested

## Identity and privacy
- [ ] MFA for staff, password reset, lockout and session expiry
- [ ] Role and patient-level authorization tested
- [ ] Patient consent, withdrawal and data access/correction workflows
- [ ] Encryption at rest and encrypted backups
- [ ] Security assessment and penetration test completed

## Emergency response
- [ ] Create ambulance operator accounts for each service area and verify district/state, GPS coordinates and callback phone
- [ ] Confirm patient SOS appears in both the assigned ASHA and ambulance operator dashboards
- [ ] Confirm ambulance dashboard refreshes its incident queue automatically and status changes are visible to ASHA/admin
- [ ] Official ambulance/dispatch operator integration approved
- [ ] Verified 24x7 ASHA and responder rota with fallback contacts
- [ ] GPS permission, accuracy and stale-location handling tested
- [ ] SMS/push delivery, acknowledgements, retries and escalation tested
- [ ] 112 fallback always visible and tested
- [ ] Mock drills conducted with PHC and ambulance teams

## Clinical and language validation
- [ ] Triage protocols approved by qualified clinicians
- [ ] Separate child, pregnancy, postnatal and elderly pathways validated
- [ ] Native-speaker review for six languages
- [ ] AI safety testing and escalation testing
- [ ] Voice input/output provider and offline fallback selected
- [ ] Disease surveillance source authorized and freshness displayed

## Integrations
- [ ] SMS provider account and sender registration approved
- [ ] Video provider / WebRTC deployment and security review
- [ ] AI provider privacy and data-processing terms reviewed
- [ ] Health kit device accuracy, calibration and worker training


## Streamlit Community Cloud checks
- [ ] GitHub repository contains the project files at its root; no `.env`, real `secrets.toml`, database files or patient data committed
- [ ] Managed PostgreSQL provisioned with SSL and backups
- [ ] `DATABASE_URL` set in Community Cloud Secrets and `AROGYA_REQUIRE_POSTGRES="1"`
- [ ] Unique bootstrap administrator credentials set; remove bootstrap password after first successful admin login
- [ ] App deploys from `app.py` with Python 3.12 and requirements install successfully
- [ ] Patient registration and login tested in browser
- [ ] ASHA and ambulance accounts created with correct service-area information
- [ ] SOS tested from a separate device/browser; both dashboards receive the same incident
- [ ] Ambulance status update persists after refresh
- [ ] GPS permission tested over HTTPS; manual coordinate fallback tested
- [ ] Twilio SMS tested separately if enabled; provider acceptance is not proof of delivery
