"""Local database smoke test for patient -> ASHA + ambulance SOS routing.
Creates a temporary SQLite database only; it does not touch the app database.
Run: python verify_sos_workflow.py
"""
import os
import tempfile
from pathlib import Path

with tempfile.TemporaryDirectory(prefix="arogyabandhu_sos_test_") as tmp:
    db_path = Path(tmp) / "sos_test.db"
    os.environ["DATABASE_URL"] = f"sqlite:///{db_path.as_posix()}"
    from db import init_db, SessionLocal, User, Patient, Emergency
    from services import find_nearest_asha, find_nearest_ambulance

    init_db()
    db = SessionLocal()
    try:
        patient_user = User(username="test.patient", password_hash="test-only", name="Test Patient",
                            role="patient", phone="9000000001", state="Telangana",
                            district="Hyderabad", village="Test Colony")
        asha = User(username="test.asha", password_hash="test-only", name="Test ASHA",
                    role="asha", phone="9000000002", state="Telangana", district="Hyderabad",
                    latitude=17.3850, longitude=78.4867)
        ambulance = User(username="test.ambulance", password_hash="test-only", name="Test Ambulance Desk",
                         role="ambulance", phone="9000000003", state="Telangana", district="Hyderabad",
                         latitude=17.3900, longitude=78.4900)
        db.add_all([patient_user, asha, ambulance])
        db.flush()
        patient = Patient(user_id=patient_user.id, name=patient_user.name, phone=patient_user.phone,
                          state="Telangana", district="Hyderabad", village="Test Colony")
        db.add(patient)
        db.flush()

        lat, lon = 17.3850, 78.4867
        selected_asha = find_nearest_asha(db, lat, lon)
        selected_ambulance = find_nearest_ambulance(db, lat, lon, "Telangana", "Hyderabad")
        assert selected_asha and selected_asha.id == asha.id, "ASHA assignment failed"
        assert selected_ambulance and selected_ambulance.id == ambulance.id, "Ambulance assignment failed"

        incident = Emergency(patient_id=patient.id, caller_user_id=patient_user.id,
                             phone=patient_user.phone, location_text="Test Colony, Hyderabad, Telangana",
                             latitude=lat, longitude=lon, category="Medical emergency",
                             details="Automated SOS smoke test", state="Telangana", district="Hyderabad",
                             assigned_asha_id=selected_asha.id,
                             assigned_ambulance_id=selected_ambulance.id, status="Alert created")
        db.add(incident)
        db.commit()
        incident_id = incident.id

        # These are the same database filters used by each responder dashboard.
        asha_inbox = db.query(Emergency).filter_by(id=incident_id, assigned_asha_id=asha.id).one_or_none()
        ambulance_inbox = db.query(Emergency).filter_by(id=incident_id, assigned_ambulance_id=ambulance.id).one_or_none()
        assert asha_inbox and ambulance_inbox, "SOS is not visible to both responders"
        assert asha_inbox.id == ambulance_inbox.id, "Responders do not see the same incident"
        assert ambulance_inbox.latitude == lat and ambulance_inbox.longitude == lon, "GPS coordinates not stored"

        ambulance_inbox.status = "En route"
        db.commit()
        db.expire_all()
        saved = db.get(Emergency, incident_id)
        assert saved.status == "En route", "En route status did not persist"

        print("PASS 1: Patient record created in temporary test database")
        print("PASS 2: ASHA assigned by nearest registered coordinates")
        print("PASS 3: Ambulance operator assigned for the district")
        print("PASS 4: Same SOS visible to both responder inbox queries")
        print("PASS 5: Patient GPS coordinates retained in the incident")
        print("PASS 6: Ambulance status 'En route' persisted")
        print("PASS: SOS database workflow smoke test complete")
    finally:
        db.close()
