import os
from datetime import datetime
from sqlalchemy import create_engine, Column, Integer, String, Boolean, Float, Text, DateTime, ForeignKey, inspect, text
from sqlalchemy.orm import declarative_base, sessionmaker

DATABASE_URL=os.getenv("DATABASE_URL","sqlite:///./data/arogyabandhu_v2.db").strip()
# Accept provider-standard PostgreSQL URLs while explicitly using the installed
# psycopg v3 driver. Keep SQLite for local/offline development only.
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL="postgresql+psycopg://"+DATABASE_URL[len("postgres://"):]
elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL="postgresql+psycopg://"+DATABASE_URL[len("postgresql://"):]
_require_postgres=os.getenv("AROGYA_REQUIRE_POSTGRES","0").strip().lower() in {"1","true","yes"}
if _require_postgres and not DATABASE_URL.startswith("postgresql+"):
    raise RuntimeError("Hosted deployment requires PostgreSQL. Set DATABASE_URL in Streamlit Cloud app Secrets; do not use local SQLite for hosted patient records.")
connect_args={"check_same_thread":False} if DATABASE_URL.startswith("sqlite") else {}
os.makedirs("data",exist_ok=True)
_engine_options={"connect_args":connect_args,"pool_pre_ping":True}
if DATABASE_URL.startswith("postgresql+"):
    _engine_options.update({"pool_recycle":300,"pool_size":3,"max_overflow":2})
engine=create_engine(DATABASE_URL,**_engine_options)
SessionLocal=sessionmaker(bind=engine,autoflush=False,autocommit=False)
Base=declarative_base()
def now(): return datetime.utcnow()

class User(Base):
    __tablename__="users"
    id=Column(Integer,primary_key=True); username=Column(String(80),unique=True,index=True,nullable=False)
    password_hash=Column(String(255),nullable=False); name=Column(String(160),nullable=False)
    role=Column(String(20),nullable=False); phone=Column(String(40)); language=Column(String(30),default="English")
    village=Column(String(160)); latitude=Column(Float); longitude=Column(Float); state=Column(String(80)); district=Column(String(120)); active=Column(Boolean,default=True)

class Patient(Base):
    __tablename__="patients"
    id=Column(Integer,primary_key=True); user_id=Column(Integer,ForeignKey("users.id"),unique=True)
    name=Column(String(160),nullable=False); phone=Column(String(40)); village=Column(String(160))
    age=Column(Integer); asha_id=Column(Integer,ForeignKey("users.id")); consent_records=Column(Boolean,default=True)
    state=Column(String(80)); district=Column(String(120)); gender=Column(String(30)); blood_group=Column(String(10)); allergies=Column(Text); emergency_contact=Column(String(40)); category=Column(String(40),default="Adult")

class Emergency(Base):
    __tablename__="emergencies"
    id=Column(Integer,primary_key=True); patient_id=Column(Integer,ForeignKey("patients.id"))
    caller_user_id=Column(Integer,ForeignKey("users.id")); phone=Column(String(40)); location_text=Column(String(300))
    latitude=Column(Float); longitude=Column(Float); category=Column(String(100)); details=Column(Text); state=Column(String(80)); district=Column(String(120))
    assigned_asha_id=Column(Integer,ForeignKey("users.id")); assigned_ambulance_id=Column(Integer,ForeignKey("users.id")); status=Column(String(60),default="Alert created")
    created_at=Column(DateTime,default=now)

class Reading(Base):
    __tablename__="readings"
    id=Column(Integer,primary_key=True); patient_id=Column(Integer,ForeignKey("patients.id"))
    asha_id=Column(Integer,ForeignKey("users.id")); worker_name=Column(String(160))
    kind=Column(String(80)); value=Column(String(100)); unit=Column(String(80)); notes=Column(Text)
    recorded_at=Column(DateTime,default=now)

class Appointment(Base):
    __tablename__="appointments"
    id=Column(Integer,primary_key=True); patient_id=Column(Integer,ForeignKey("patients.id"))
    patient_user_id=Column(Integer,ForeignKey("users.id")); doctor_id=Column(Integer,ForeignKey("users.id"))
    reason=Column(Text); mode=Column(String(20)); scheduled_date=Column(String(20))
    status=Column(String(40),default="Requested"); created_at=Column(DateTime,default=now)

class Visit(Base):
    __tablename__="visits"
    id=Column(Integer,primary_key=True); patient_id=Column(Integer,ForeignKey("patients.id"))
    doctor_id=Column(Integer,ForeignKey("users.id")); visit_date=Column(String(20))
    complaint=Column(Text); notes=Column(Text); plan=Column(Text); created_at=Column(DateTime,default=now)

class Followup(Base):
    __tablename__="followups"
    id=Column(Integer,primary_key=True); patient_id=Column(Integer,ForeignKey("patients.id"))
    asha_id=Column(Integer,ForeignKey("users.id")); due_date=Column(String(20)); kind=Column(String(100))
    note=Column(Text); status=Column(String(30),default="Pending")

class Medicine(Base):
    __tablename__="medicines"
    id=Column(Integer,primary_key=True); name=Column(String(160)); stock=Column(Integer,default=0)
    facility=Column(String(180)); expiry=Column(String(20)); updated_at=Column(DateTime,default=now)

class ChatMessage(Base):
    __tablename__="chat_messages"
    id=Column(Integer,primary_key=True); user_id=Column(Integer,ForeignKey("users.id"))
    role=Column(String(20)); content=Column(Text); created_at=Column(DateTime,default=now); thread_key=Column(String(100),default="general")

class AuditLog(Base):
    __tablename__="audit_logs"
    id=Column(Integer,primary_key=True); user_id=Column(Integer,ForeignKey("users.id"))
    action=Column(String(100)); entity_type=Column(String(80)); entity_id=Column(Integer)
    created_at=Column(DateTime,default=now)


class Facility(Base):
    __tablename__="facilities"
    id=Column(Integer,primary_key=True); name=Column(String(180),nullable=False); facility_type=Column(String(80),default="PHC")
    state=Column(String(80)); district=Column(String(120)); village=Column(String(160)); address=Column(String(300))
    phone=Column(String(40)); latitude=Column(Float); longitude=Column(Float); hours=Column(String(100),default="Demo listing - verify locally")

def init_db():
    Base.metadata.create_all(engine)
    # Add the ambulance routing field to databases created by earlier versions.
    columns={c["name"] for c in inspect(engine).get_columns("emergencies")}
    if "assigned_ambulance_id" not in columns:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE emergencies ADD COLUMN assigned_ambulance_id INTEGER REFERENCES users(id)"))
    # Bootstrap administrator only when explicitly configured.
    username=os.getenv("BOOTSTRAP_ADMIN_USER"); password=os.getenv("BOOTSTRAP_ADMIN_PASSWORD")
    if username and password:
        from security import hash_password
        s=SessionLocal()
        try:
            if not s.query(User).filter_by(username=username.lower()).first():
                s.add(User(username=username.lower(),password_hash=hash_password(password),
                           name="System Administrator",role="admin"))
                s.commit()
        finally: s.close()
