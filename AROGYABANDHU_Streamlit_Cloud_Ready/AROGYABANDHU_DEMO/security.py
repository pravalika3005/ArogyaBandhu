import streamlit as st
import hashlib, hmac, os
from db import AuditLog, now

def hash_password(password):
    # PBKDF2-HMAC-SHA256 with per-user random salt; no third-party auth package needed.
    salt=os.urandom(16)
    digest=hashlib.pbkdf2_hmac("sha256",password.encode(),salt,310000)
    return salt.hex()+":"+digest.hex()

def verify_password(password, stored):
    try:
        salt_hex,digest_hex=stored.split(":")
        actual=hashlib.pbkdf2_hmac("sha256",password.encode(),bytes.fromhex(salt_hex),310000)
        return hmac.compare_digest(actual.hex(),digest_hex)
    except Exception: return False

def current_user(): return st.session_state.get("auth_user")
def login_user(user): st.session_state["auth_user"]=user
def logout_user(): st.session_state.pop("auth_user",None)
def require_role(user,*roles):
    if user.get("role") not in roles: st.error("You do not have permission to view this section."); st.stop()
def audit(db,user_id,action,entity_type,entity_id):
    db.add(AuditLog(user_id=user_id,action=action,entity_type=entity_type,entity_id=entity_id)); db.commit()
