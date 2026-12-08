import os, math, streamlit as st
from dotenv import load_dotenv
load_dotenv()

# Streamlit Community Cloud exposes configured values through st.secrets,
# while local development commonly uses .env. Copy only known scalar secrets
# into the environment before importing db.py/services.py (which read os.getenv).
_CLOUD_SECRET_KEYS = (
    "DATABASE_URL", "AROGYA_REQUIRE_POSTGRES", "BOOTSTRAP_ADMIN_USER",
    "BOOTSTRAP_ADMIN_PASSWORD", "OPENAI_API_KEY", "OPENAI_MODEL",
    "TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_FROM_NUMBER",
    "AMBULANCE_DISPATCH_PHONE",
)
for _secret_key in _CLOUD_SECRET_KEYS:
    try:
        _secret_value = st.secrets.get(_secret_key)
    except Exception:
        _secret_value = None
    if _secret_value is not None and str(_secret_value).strip():
        os.environ[_secret_key] = str(_secret_value)

from datetime import date, datetime, timedelta
from urllib.parse import quote
from db import init_db, SessionLocal, User, Patient, Emergency, Reading, Appointment, Visit, Followup, Medicine, ChatMessage, AuditLog, Facility
from security import hash_password, verify_password, current_user, login_user, logout_user, audit
from services import find_nearest_asha, find_nearest_ambulance, send_emergency_notifications, triage, ai_reply
from districts import STATES, LANGUAGES

st.set_page_config(page_title="AROGYABANDHU | Rural Health Network", page_icon="🩺", layout="wide", initial_sidebar_state="expanded")
st.markdown("""
<style>
:root { --brand:#087f68; }
.block-container {padding-top:1.3rem; padding-bottom:2rem; max-width:1440px;}
[data-testid="stMetric"] {background:#f3faf7;border:1px solid #d9eee6;padding:14px;border-radius:14px;}
.stButton>button, .stFormSubmitButton>button {border-radius:11px;min-height:2.7rem;font-weight:650;}
div[data-testid="stAlert"] {border-radius:12px;}
.small-muted {color:#65756f;font-size:.88rem;}
.hero {padding:1.2rem 1.4rem;border-radius:18px;background:linear-gradient(115deg,#e7f6ef,#eef6ff);border:1px solid #d9eee6;}
</style>
""", unsafe_allow_html=True)
init_db()
db=SessionLocal()

def rerun(): st.rerun()
def safe_audit(action, kind="app", ident=0):
    try: audit(db, me.id, action, kind, ident)
    except Exception: pass

def login_screen():
    st.markdown('<div class="hero"><h1>🩺 AROGYABANDHU</h1><h3>Rural Healthcare, Connected</h3><p>One simple place for patients, ASHA workers, doctors and health administrators.</p></div>',unsafe_allow_html=True)
    st.write("")
    left,right=st.columns([1.1,1])
    with left:
        st.subheader("Sign in")
        with st.form("login"):
            username=st.text_input("Username",placeholder="Enter your username")
            password=st.text_input("Password",type="password",placeholder="Enter password")
            ok=st.form_submit_button("Sign in",use_container_width=True)
        if ok:
            u=db.query(User).filter_by(username=username.strip().lower(),active=True).first()
            if u and verify_password(password,u.password_hash):
                login_user({"id":u.id,"username":u.username,"role":u.role,"name":u.name})
                audit(db,u.id,"login","user",u.id); rerun()
            else: st.error("Username or password is incorrect.")
        with st.expander("New patient? Create an account"):
            with st.form("register"):
                name=st.text_input("Full name"); phone=st.text_input("Phone number")
                uname=st.text_input("Create username"); pw=st.text_input("Create password",type="password")
                lang=st.selectbox("Preferred language",LANGUAGES)
                state=st.selectbox("State",list(STATES)); district=st.selectbox("District",STATES[state])
                village=st.text_input("Village / locality"); age=st.number_input("Age",0,120,30)
                if st.form_submit_button("Create patient account"):
                    if not name.strip() or not uname.strip() or len(pw)<8: st.error("Enter name, username and password (at least 8 characters).")
                    elif db.query(User).filter_by(username=uname.strip().lower()).first(): st.error("Username already exists.")
                    else:
                        u=User(username=uname.strip().lower(),password_hash=hash_password(pw),name=name.strip(),role="patient",phone=phone,language=lang,state=state,district=district,village=village)
                        db.add(u); db.flush()
                        db.add(Patient(user_id=u.id,name=name.strip(),phone=phone,village=village,age=int(age),state=state,district=district))
                        db.commit(); st.success("Account created. Please sign in.")
    with right:
        st.subheader("Create your AROGYABANDHU account")
        st.write("Patients can register here. ASHA workers, doctors, ambulance operators and administrators are added by an authorized administrator.")
        st.info("No sample users or fictional patient records are preloaded.")
        st.caption("For the first administrator, configure BOOTSTRAP_ADMIN_USER and BOOTSTRAP_ADMIN_PASSWORD before starting the app.")

user=current_user()
if not user:
    login_screen(); st.stop()
me=db.get(User,user["id"])
if not me or not me.active:
    logout_user(); st.error("This account is inactive."); st.stop()

page_map={
"patient":["Overview","Emergency SOS","Symptom checker","AI health assistant","Find medicines & facilities","My health records","Appointments & teleconsult"],
"asha":["Overview","My assigned patients","Emergency response","Health-kit readings","Pregnancy & child follow-ups","Medicine inventory","Village map"],
"doctor":["Overview","Appointment queue","Patient records","Consultation room","District health overview"],
"admin":["Overview","Users & patient allocation","Emergency control room","District map","Facility & medicine manager","Health bulletin","Audit trail"],
"ambulance":["Overview","24/7 Ambulance response"]
}
st.sidebar.markdown("## 🩺 AROGYABANDHU")
st.sidebar.caption(f"{me.name} · {me.role.upper()}")
st.sidebar.success(f"{me.state or 'State not set'} · {me.district or 'District not set'}")
page=st.sidebar.radio("Your workspace",page_map.get(me.role,["Overview"]))
if st.sidebar.button("Sign out",use_container_width=True):
    safe_audit("logout","user",me.id); logout_user(); rerun()
st.sidebar.divider()
st.sidebar.caption("Emergency response network · Maps require internet")
st.sidebar.markdown("[Emergency helpline: 112](tel:112)")
if os.getenv("AROGYA_OFFLINE_MODE") == "1":
    st.sidebar.info("Offline/local mode: patient records, registration and in-app SOS routing use this computer. GPS, online maps, SMS, AI, voice services and video calls need internet or configured services.")

def patient_for_user(uid):
    return db.query(Patient).filter_by(user_id=uid).first()
def all_patients():
    return db.query(Patient).order_by(Patient.name).all()
def patient_name(pid):
    p=db.get(Patient,pid); return p.name if p else "Unknown patient"
def district_form(key="location"):
    state=st.selectbox("State",list(STATES),key=f"{key}_state")
    district=st.selectbox("District",STATES[state],key=f"{key}_district")
    village=st.text_input("Village / locality / landmark",value=me.village or "",key=f"{key}_village")
    return state,district,village

def get_browser_location(key):
    st.caption("Allow location access when your browser asks. If it is unavailable, enter coordinates manually.")
    try:
        from streamlit_geolocation import streamlit_geolocation
        loc=streamlit_geolocation(key=key)
        if isinstance(loc,dict) and loc.get("latitude") is not None and loc.get("longitude") is not None:
            st.success(f"GPS location captured (accuracy approx. {loc.get('accuracy','unknown')} m).")
            return float(loc["latitude"]),float(loc["longitude"])
    except Exception:
        st.caption("Browser GPS component unavailable in this environment; use manual coordinates.")
    return None,None

def map_view(points,center=None,zoom=11,height=430):
    try:
        import folium
        from streamlit_folium import st_folium
        if center is None: center=[17.8,79.0]
        m=folium.Map(location=center,zoom_start=zoom,control_scale=True)
        for item in points:
            lat,lon=item.get("lat"),item.get("lon")
            if lat is None or lon is None: continue
            color=item.get("color","blue")
            folium.Marker([lat,lon],tooltip=item.get("label","Location"),popup=item.get("popup",item.get("label","Location")),
                          icon=folium.Icon(color=color,icon=item.get("icon","info-sign"))).add_to(m)
        st_folium(m,use_container_width=True,height=height,key=f"map_{page}_{me.id}_{len(points)}")
    except Exception as ex:
        st.warning("Interactive map package is unavailable. Use the map links below or install the map requirements.")
        for item in points:
            if item.get("lat") is not None:
                st.markdown(f"[Open {item.get('label','location')} in OpenStreetMap](https://www.openstreetmap.org/?mlat={item['lat']}&mlon={item['lon']}#map=14/{item['lat']}/{item['lon']})")

def show_patient_record(p):
    if not p: st.info("No patient record linked."); return
    st.subheader(f"{p.name} · Patient #{p.id}")
    st.write(f"**Age:** {p.age or '—'} · **Category:** {p.category or '—'} · **Blood group:** {p.blood_group or '—'}")
    st.write(f"**Area:** {p.village or '—'}, {p.district or ''}, {p.state or ''} · **Phone:** {p.phone or '—'}")
    if p.allergies: st.write(f"**Allergies:** {p.allergies}")
    visits=db.query(Visit).filter_by(patient_id=p.id).order_by(Visit.created_at.desc()).all()
    reads=db.query(Reading).filter_by(patient_id=p.id).order_by(Reading.recorded_at.desc()).all()
    c1,c2=st.columns(2)
    with c1:
        st.markdown("**Previous visits**")
        if visits: st.dataframe([{"Date":v.visit_date,"Reason":v.complaint,"Notes":v.notes,"Plan":v.plan} for v in visits],use_container_width=True,hide_index=True)
        else: st.caption("No previous visits recorded.")
    with c2:
        st.markdown("**Health-kit readings**")
        if reads: st.dataframe([{"Date":r.recorded_at.strftime("%d %b %Y"),"Measurement":r.kind,"Value":r.value,"Unit":r.unit} for r in reads],use_container_width=True,hide_index=True)
        else: st.caption("No readings recorded.")

def create_sos(patient=None):
    st.header("🚨 Emergency SOS")
    st.error("For a life-threatening emergency, call 112 immediately. This app alerts registered response teams; it does not replace the official 112 service.")
    st.write("Your SOS location and emergency details will be shared with the registered ambulance response desk and the assigned/nearest ASHA worker.")
    lat_auto,lon_auto=get_browser_location("sos_gps")
    with st.form("sos_form"):
        if me.role!="patient":
            pats=all_patients()
            psel=st.selectbox("Patient",pats,format_func=lambda p:f"{p.name} · #{p.id}") if pats else None
        else: psel=patient
        phone=st.text_input("Callback phone",value=(psel.phone if psel and psel.phone else me.phone or ""))
        state=st.selectbox("State",list(STATES),index=list(STATES).index((psel.state if psel and psel.state in STATES else me.state)) if (psel and psel.state in STATES) or me.state in STATES else 0)
        district=st.selectbox("District",STATES[state],index=STATES[state].index(psel.district) if psel and psel.district in STATES[state] else 0)
        location=st.text_input("Village / landmark",value=(psel.village if psel and psel.village else me.village or ""))
        category=st.selectbox("Emergency type",["Medical emergency","Pregnancy complication","Child emergency","Accident / injury","Breathing difficulty","Chest pain","Other"])
        details=st.text_area("What happened? (short description)")
        consent=st.checkbox("I agree to share these details and location with the response team.")
        st.markdown("**Location capture**")
        lat=st.number_input("Latitude (leave 0 if unavailable)",value=float(lat_auto if lat_auto is not None else me.latitude or 0),format="%.6f")
        lon=st.number_input("Longitude (leave 0 if unavailable)",value=float(lon_auto if lon_auto is not None else me.longitude or 0),format="%.6f")
        submitted=st.form_submit_button("🚨 SEND SOS TO AMBULANCE & ASHA",use_container_width=True)
    preview_pts=[]
    if lat and lon: preview_pts.append({"lat":lat,"lon":lon,"label":"Selected patient location","color":"red","icon":"info-sign"})
    asha_preview=find_nearest_asha(db,lat,lon) if lat and lon else None
    if not asha_preview:
        asha_preview=db.query(User).filter_by(role="asha",active=True,state=state,district=district).first()
    if asha_preview and asha_preview.latitude is not None and asha_preview.longitude is not None:
        preview_pts.append({"lat":asha_preview.latitude,"lon":asha_preview.longitude,"label":f"ASHA: {asha_preview.name}","color":"green","icon":"user"})
    ambulance_preview=find_nearest_ambulance(db,lat,lon,state,district)
    if ambulance_preview and ambulance_preview.latitude is not None and ambulance_preview.longitude is not None:
        preview_pts.append({"lat":ambulance_preview.latitude,"lon":ambulance_preview.longitude,"label":f"Ambulance: {ambulance_preview.name}","color":"orange","icon":"plus"})
    st.markdown("**Patient, ASHA and ambulance location preview**")
    map_view(preview_pts,center=[lat,lon] if lat and lon else [17.8,79.0],zoom=12,height=300)
    if submitted:
        if not consent: st.error("Please provide consent before sharing.")
        elif not location.strip(): st.error("Enter a village or landmark.")
        else:
            asha=find_nearest_asha(db,lat,lon) if lat and lon else None
            if not asha and psel and psel.asha_id: asha=db.get(User,psel.asha_id)
            if not asha:
                asha=db.query(User).filter_by(role="asha",active=True,state=state,district=district).first()
            ambulance=find_nearest_ambulance(db,lat,lon,state,district)
            ev=Emergency(patient_id=psel.id if psel else None,caller_user_id=me.id,phone=phone,location_text=f"{location}, {district}, {state}",latitude=lat or None,longitude=lon or None,category=category,details=details,state=state,district=district,assigned_asha_id=asha.id if asha else None,assigned_ambulance_id=ambulance.id if ambulance else None,status="Alert created")
            db.add(ev); db.commit()
            messages=send_emergency_notifications(db,ev,asha,ambulance)
            safe_audit("create_emergency","emergency",ev.id)
            st.success(f"SOS #{ev.id} created and routed to the response dashboards.")
            st.write(f"ASHA worker: **{asha.name}**" if asha else "ASHA: no matching registered worker; district control room must assign one.")
            st.write(f"Ambulance response desk: **{ambulance.name}**" if ambulance else "Ambulance: no operator account is registered for this area; admin must configure one.")
            for msg in messages: st.info(msg)
            st.warning("Dashboard routing works when responder accounts exist. SMS requires Twilio credentials. This app is not connected to government 108/102/112 dispatch; call 112 for life-threatening emergencies.")
            if lat and lon: st.markdown(f"[Open incident location in OpenStreetMap](https://www.openstreetmap.org/?mlat={lat}&mlon={lon}#map=15/{lat}/{lon})")
            else: st.info("No GPS coordinates were provided. Responders will need to use the village/landmark text.")
    events=db.query(Emergency).filter_by(caller_user_id=me.id).order_by(Emergency.created_at.desc()).limit(8).all()
    if events:
        st.subheader("Recent alerts")
        st.dataframe([{"ID":e.id,"Date":e.created_at,"Type":e.category,"Status":e.status,"Area":e.location_text} for e in events],use_container_width=True,hide_index=True)

def local_triage(group,age,symptoms,duration):
    critical={"Difficulty breathing","Unconsciousness / difficult to wake","Seizure","Severe bleeding","Chest pain","Blue lips or face","Pregnancy bleeding","Severe headache in pregnancy","Blurred vision in pregnancy","Reduced fetal movement","Severe dehydration"}
    urgent=critical.intersection(symptoms)
    if urgent: return "HIGH","Urgent medical assessment is needed","Call 112 or go to the nearest emergency department now. Do not wait for an online consultation."
    if group in ["Pregnant","Postnatal"] and symptoms.intersection({"Fever","Severe abdominal pain","Headache","Swelling of face/hands in pregnancy"}):
        return "HIGH","Pregnancy/postnatal symptoms need prompt in-person assessment","Contact your maternity care provider or go to a hospital now. If severe or rapidly worsening, call 112."
    if symptoms.intersection({"High fever","Repeated vomiting","Blood in stool","Unable to drink / breastfeed","Severe abdominal pain"}) or (age<5 and "Diarrhea" in symptoms) or duration in ["3–5 days","More than 5 days"]:
        return "MEDIUM","Arrange a clinician review soon","Contact your PHC/doctor today, drink safe fluids if able, and monitor closely. Escalate immediately if danger signs appear."
    if symptoms: return "LOW","No selected emergency warning sign detected","Rest, take fluids if appropriate, monitor temperature and symptoms, and seek medical advice if symptoms persist or worsen."
    return "LOW","No symptoms selected","Choose symptoms to get a screening suggestion. This tool cannot rule out illness."

def symptom_checker():
    st.header("🩺 Symptom checker")
    st.info("Educational demo screening only — not a diagnosis. If symptoms feel severe, seek urgent care even if the tool shows low risk.")
    with st.form("symptom_form"):
        age=st.number_input("Age (years)",0,120,30)
        group=st.selectbox("Patient group",["Adult","Child under 5","Child 5–17","Older adult (60+)","Pregnant","Postnatal","Chronic condition"])
        duration=st.selectbox("How long?",["Started today","1–2 days","3–5 days","More than 5 days"])
        symptoms=set(st.multiselect("Select symptoms",["Difficulty breathing","Unconsciousness / difficult to wake","Seizure","Severe bleeding","Chest pain","Blue lips or face","Severe dehydration","Unable to drink / breastfeed","Repeated vomiting","Blood in stool","High fever","Fever","Diarrhea","Cough","Rash","Headache","Severe abdominal pain","Pregnancy bleeding","Severe headache in pregnancy","Blurred vision in pregnancy","Reduced fetal movement","Swelling of face/hands in pregnancy","Weakness","Dizziness","Pain while urinating"]))
        state,district,village=district_form("symptom")
        go=st.form_submit_button("Check symptoms",use_container_width=True)
    if go:
        level,title,advice=local_triage(group,int(age),symptoms,duration)
        if level=="HIGH": st.error("🔴 HIGH RISK")
        elif level=="MEDIUM": st.warning("🟠 NEEDS CLINICIAN REVIEW")
        else: st.success("🟢 LOWER IMMEDIATE RISK")
        st.subheader(title); st.write(advice)
        st.caption(f"Area selected: {village}, {district}, {state}. No live district disease surveillance feed is connected in this demo.")
        if level in ["HIGH","MEDIUM"] and me.role=="patient":
            if st.button("Request a doctor appointment"): st.session_state["prefill_appointment"]="Symptom review: "+", ".join(symptoms); st.info("Open Appointments & teleconsult to submit a request.")
        st.caption("This screening logic is illustrative and has not been clinically validated. Do not use it to delay care.")

def offline_demo_reply(prompt, language):
    """Transparent canned multilingual responses when no AI API key is configured."""
    q=prompt.lower()
    topic="general"
    if any(x in q for x in ["breath","chest pain","unconscious","bleed","seizure","શ્વાસ"]): topic="emergency"
    elif any(x in q for x in ["pregnan","baby movement","antenatal","गर्भ","గర్భ"]): topic="pregnancy"
    elif any(x in q for x in ["diarrhea","loose motion","vomit","dehydrat","ORS"]): topic="stomach"
    elif any(x in q for x in ["fever","temperature","జ్వరం","बुखार"]): topic="fever"
    responses={
      "English": {
        "emergency":"This may be an emergency. Call 112 now or go to the nearest emergency department. Do not wait for chat. Keep the person accompanied.",
        "pregnancy":"Attend scheduled antenatal checks. Bleeding, severe headache, blurred vision, severe abdominal pain or reduced baby movement needs urgent in-person assessment.",
        "stomach":"Use safe drinking water and oral rehydration solution (ORS) for fluid loss if the person can drink. Seek care for blood in stool, repeated vomiting, very little urine, lethargy or inability to drink.",
        "fever":"Encourage rest and safe fluids. Monitor temperature. Seek clinician advice for persistent fever, a very unwell child, pregnancy, older age or worsening symptoms. Do not self-start antibiotics.",
        "general":"I can share general health information, but I cannot diagnose or prescribe. Tell me the person's age, symptoms and how long they have been present. For severe symptoms call 112 or visit a health facility."
      },
      "తెలుగు (Telugu)": {
        "emergency":"ఇది అత్యవసర పరిస్థితి కావచ్చు. వెంటనే 112కు కాల్ చేయండి లేదా సమీప అత్యవసర వైద్యశాలకు వెళ్లండి. చాట్ కోసం వేచి ఉండకండి.",
        "pregnancy":"గర్భధారణ సమయంలో క్రమం తప్పకుండా వైద్య పరీక్షలు చేయించుకోండి. రక్తస్రావం, తీవ్రమైన తలనొప్పి, చూపు మసకబారడం లేదా బిడ్డ కదలికలు తగ్గడం ఉంటే వెంటనే ఆసుపత్రికి వెళ్లండి.",
        "stomach":"సురక్షితమైన తాగునీరు ఉపయోగించండి. తాగగలిగితే ORS ఇవ్వండి. మలంలో రక్తం, పదేపదే వాంతులు లేదా నీరు తాగలేకపోవడం ఉంటే వైద్య సహాయం పొందండి.",
        "fever":"విశ్రాంతి తీసుకోండి, సురక్షితమైన ద్రవాలు తాగండి, ఉష్ణోగ్రతను గమనించండి. జ్వరం కొనసాగితే లేదా పరిస్థితి దిగజారితే వైద్యుడిని సంప్రదించండి.",
        "general":"నేను సాధారణ ఆరోగ్య సమాచారాన్ని మాత్రమే అందించగలను; వ్యాధి నిర్ధారణ లేదా మందుల సూచన చేయలేను. తీవ్రమైన లక్షణాలు ఉంటే 112కు కాల్ చేయండి లేదా ఆసుపత్రికి వెళ్లండి."
      },
      "हिन्दी (Hindi)": {
        "emergency":"यह आपात स्थिति हो सकती है। अभी 112 पर कॉल करें या नजदीकी आपातकालीन अस्पताल जाएँ। चैट का इंतज़ार न करें।",
        "pregnancy":"गर्भावस्था में नियमित जाँच कराएँ। रक्तस्राव, तेज सिरदर्द, धुंधला दिखना या बच्चे की हलचल कम होना हो तो तुरंत अस्पताल जाएँ।",
        "stomach":"साफ पानी का उपयोग करें। यदि व्यक्ति पी सकता है तो ORS दें। मल में खून, बार-बार उल्टी या पानी न पी पाना हो तो चिकित्सा सहायता लें।",
        "fever":"आराम करें, सुरक्षित तरल लें और तापमान देखें। बुखार बना रहे या हालत बिगड़े तो स्वास्थ्यकर्मी से संपर्क करें।",
        "general":"मैं सामान्य स्वास्थ्य जानकारी दे सकता हूँ, बीमारी का निदान या दवा नहीं बता सकता। गंभीर लक्षण हों तो 112 पर कॉल करें या अस्पताल जाएँ।"
      },
      "தமிழ் (Tamil)": {"emergency":"இது அவசரநிலையாக இருக்கலாம். உடனே 112-ஐ அழைக்கவும் அல்லது அருகிலுள்ள அவசர சிகிச்சை மையத்திற்குச் செல்லவும்.","pregnancy":"கர்ப்ப காலத்தில் வழக்கமான பரிசோதனைகளைச் செய்யுங்கள். இரத்தப்போக்கு, கடுமையான தலைவலி, மங்கலான பார்வை அல்லது குழந்தையின் அசைவு குறைந்தால் உடனே மருத்துவமனைக்குச் செல்லுங்கள்.","stomach":"பாதுகாப்பான குடிநீரைப் பயன்படுத்துங்கள். குடிக்க முடிந்தால் ORS கொடுக்கவும். இரத்தம் கலந்த மலம், தொடர்ந்து வாந்தி அல்லது குடிக்க முடியாமை இருந்தால் மருத்துவ உதவி பெறுங்கள்.","fever":"ஓய்வு எடுத்து பாதுகாப்பான திரவங்களை அருந்துங்கள். காய்ச்சல் நீடித்தால் அல்லது நிலை மோசமானால் மருத்துவரை அணுகுங்கள்.","general":"இது பொதுவான சுகாதாரத் தகவல் மட்டுமே; நோயறிதல் அல்லது மருந்து பரிந்துரை அல்ல. கடுமையான அறிகுறிகள் இருந்தால் 112-ஐ அழைக்கவும்."},
      "ಕನ್ನಡ (Kannada)": {"emergency":"ಇದು ತುರ್ತು ಪರಿಸ್ಥಿತಿಯಾಗಿರಬಹುದು. ತಕ್ಷಣ 112ಕ್ಕೆ ಕರೆ ಮಾಡಿ ಅಥವಾ ಹತ್ತಿರದ ತುರ್ತು ಚಿಕಿತ್ಸಾ ಕೇಂದ್ರಕ್ಕೆ ಹೋಗಿ.","pregnancy":"ಗರ್ಭಾವಸ್ಥೆಯಲ್ಲಿ ನಿಯಮಿತ ತಪಾಸಣೆ ಮಾಡಿಸಿಕೊಳ್ಳಿ. ರಕ್ತಸ್ರಾವ, ತೀವ್ರ ತಲೆನೋವು, ದೃಷ್ಟಿ ಮಸುಕಾಗುವುದು ಅಥವಾ ಮಗುವಿನ ಚಲನೆ ಕಡಿಮೆಯಾದರೆ ತಕ್ಷಣ ಆಸ್ಪತ್ರೆಗೆ ಹೋಗಿ.","stomach":"ಸುರಕ್ಷಿತ ಕುಡಿಯುವ ನೀರನ್ನು ಬಳಸಿ. ಕುಡಿಯಲು ಸಾಧ್ಯವಿದ್ದರೆ ORS ನೀಡಿ. ಮಲದಲ್ಲಿ ರಕ್ತ, ಮರುಮರು ವಾಂತಿ ಅಥವಾ ಕುಡಿಯಲು ಆಗದಿದ್ದರೆ ವೈದ್ಯಕೀಯ ಸಹಾಯ ಪಡೆಯಿರಿ.","fever":"ವಿಶ್ರಾಂತಿ ಪಡೆಯಿರಿ ಮತ್ತು ಸುರಕ್ಷಿತ ದ್ರವಗಳನ್ನು ಕುಡಿಯಿರಿ. ಜ್ವರ ಮುಂದುವರಿದರೆ ಅಥವಾ ಸ್ಥಿತಿ ಹದಗೆಟ್ಟರೆ ಆರೋಗ್ಯ ಕಾರ್ಯಕರ್ತರನ್ನು ಸಂಪರ್ಕಿಸಿ.","general":"ಇದು ಸಾಮಾನ್ಯ ಆರೋಗ್ಯ ಮಾಹಿತಿ ಮಾತ್ರ; ರೋಗನಿರ್ಣಯ ಅಥವಾ ಔಷಧಿ ಸಲಹೆ ಅಲ್ಲ. ತೀವ್ರ ಲಕ್ಷಣಗಳಿದ್ದರೆ 112ಕ್ಕೆ ಕರೆ ಮಾಡಿ."},
      "বাংলা (Bengali)": {"emergency":"এটি জরুরি অবস্থা হতে পারে। এখনই ১১২ নম্বরে ফোন করুন অথবা নিকটস্থ জরুরি বিভাগে যান। চ্যাটের জন্য অপেক্ষা করবেন না।","pregnancy":"গর্ভাবস্থায় নিয়মিত পরীক্ষা করান। রক্তপাত, তীব্র মাথাব্যথা, ঝাপসা দেখা বা শিশুর নড়াচড়া কমে গেলে দ্রুত হাসপাতালে যান।","stomach":"নিরাপদ পানীয় জল ব্যবহার করুন। পান করতে পারলে ORS দিন। পায়খানায় রক্ত, বারবার বমি বা পান করতে না পারলে চিকিৎসা নিন।","fever":"বিশ্রাম নিন, নিরাপদ তরল পান করুন এবং তাপমাত্রা দেখুন। জ্বর থাকলে বা অবস্থা খারাপ হলে স্বাস্থ্যকর্মীর সঙ্গে যোগাযোগ করুন।","general":"এটি সাধারণ স্বাস্থ্যতথ্য, রোগ নির্ণয় বা ওষুধের পরামর্শ নয়। গুরুতর লক্ষণ থাকলে ১১২ নম্বরে ফোন করুন বা হাসপাতালে যান।"}
    }
    return responses.get(language,responses["English"])[topic]

def ai_assistant():
    st.header("💬 Multilingual health assistant")
    st.caption("Text assistant with optional AI provider. Not for emergencies, diagnosis or treatment decisions.")
    lang=st.selectbox("Response language",LANGUAGES,index=LANGUAGES.index(me.language) if me.language in LANGUAGES else 0)
    try:
        from streamlit_mic_recorder import speech_to_text
        heard=speech_to_text(language={"English":"en-IN","తెలుగు (Telugu)":"te-IN","हिन्दी (Hindi)":"hi-IN","தமிழ் (Tamil)":"ta-IN","ಕನ್ನಡ (Kannada)":"kn-IN","বাংলা (Bengali)":"bn-IN"}.get(lang,"en-IN"),start_prompt="🎙️ Start voice input",stop_prompt="⏹️ Stop recording",just_once=True,use_container_width=True,key="voice_input")
        heard_text=heard.get("text") if isinstance(heard,dict) else heard
        if heard_text: st.session_state["voice_prompt"]=heard_text
    except Exception:
        st.caption("Voice capture add-on is unavailable. You can still type your question.")
    prompt=st.chat_input("Type a health question...")
    if st.session_state.get("voice_prompt") and not prompt:
        prompt=st.session_state.pop("voice_prompt")
        st.write(f"Voice input: {prompt}")
    history=db.query(ChatMessage).filter_by(user_id=me.id,thread_key="health").order_by(ChatMessage.created_at.desc()).limit(16).all()
    for msg in reversed(history):
        with st.chat_message(msg.role): st.write(msg.content)
    if prompt:
        db.add(ChatMessage(user_id=me.id,role="user",content=prompt,thread_key="health")); db.commit()
        if os.getenv("OPENAI_API_KEY"):
            response=ai_reply(prompt,lang)
        else:
            response=offline_demo_reply(prompt,lang)
            st.caption("Offline demo assistant: this is a prewritten safety response, not a generative AI diagnosis.")
        db.add(ChatMessage(user_id=me.id,role="assistant",content=response,thread_key="health")); db.commit()
        with st.chat_message("assistant"): st.write(response)
        try:
            from gtts import gTTS
            import io
            tts_lang={"English":"en","తెలుగు (Telugu)":"te","हिन्दी (Hindi)":"hi","தமிழ் (Tamil)":"ta","ಕನ್ನಡ (Kannada)":"kn","বাংলা (Bengali)":"bn"}.get(lang,"en")
            audio=io.BytesIO(); gTTS(response,lang=tts_lang).write_to_fp(audio); st.audio(audio.getvalue(),format="audio/mp3")
        except Exception: st.caption("Spoken response requires internet and a supported text-to-speech language package.")
    st.caption("Voice capture and speech playback require internet/browser support. Language accuracy must be validated with native speakers.")

def facility_search():
    st.header("🏥 Find nearby healthcare & medicines")
    state=st.selectbox("State",list(STATES),key="fac_state"); district=st.selectbox("District",STATES[state],key="fac_dist")
    typ=st.selectbox("Facility type",["All","PHC","Community Health Centre","District Hospital","Private clinic","Pharmacy"])
    facilities=db.query(Facility).filter_by(state=state,district=district).all()
    if typ!="All": facilities=[f for f in facilities if f.facility_type==typ]
    if facilities:
        st.warning("Verify facility address, phone number and opening hours before travelling.")
        for f in facilities:
            st.markdown(f"**{f.name}** · {f.facility_type}  \n{f.address} · {f.phone or 'Phone not listed'} · {f.hours}")
            if f.latitude and f.longitude: st.markdown(f"[Directions / map](https://www.google.com/maps?q={f.latitude},{f.longitude})")
    else:
        st.info("No facility records entered for this district yet. An administrator can add verified facilities.")
    facility_points=[{"lat":f.latitude,"lon":f.longitude,"label":f.name,"popup":f"{f.facility_type} · {f.district}","color":"blue","icon":"plus"} for f in facilities if f.latitude and f.longitude]
    gps_lat,gps_lon=get_browser_location("facility_search_gps")
    if gps_lat is not None and gps_lon is not None:
        facility_points.append({"lat":gps_lat,"lon":gps_lon,"label":"Your current location","color":"red","icon":"user"})
    st.subheader("Map view")
    map_view(facility_points,center=[gps_lat,gps_lon] if gps_lat is not None else [17.8,79.0],zoom=12,height=320)
    st.subheader("Medicine availability")
    query=st.text_input("Search medicine",placeholder="e.g. ORS, Iron + Folic Acid")
    meds=db.query(Medicine).all()
    if query: meds=[m for m in meds if query.lower() in m.name.lower()]
    if meds: st.dataframe([{"Medicine":m.name,"Available stock":m.stock,"Facility":m.facility,"Expiry":m.expiry or "—"} for m in meds],use_container_width=True,hide_index=True)
    else: st.info("No matching medicine stock is listed.")

def patient_appointments(p):
    st.header("Appointments & teleconsultation")
    doctors=db.query(User).filter_by(role="doctor",active=True).all()
    with st.form("book"):
        reason=st.text_area("Reason for consultation",value=st.session_state.pop("prefill_appointment",""))
        mode=st.selectbox("Consultation type",["Chat","Video","In-person"])
        doctor_id=st.selectbox("Preferred doctor",[0]+[d.id for d in doctors],format_func=lambda x:"Any available doctor" if x==0 else next(d.name for d in doctors if d.id==x))
        when=st.date_input("Preferred date",value=date.today()+timedelta(days=1),min_value=date.today())
        submit=st.form_submit_button("Request appointment",use_container_width=True)
    if submit and reason.strip():
        a=Appointment(patient_id=p.id if p else None,patient_user_id=me.id,doctor_id=doctor_id or None,reason=reason,mode=mode,scheduled_date=str(when),status="Requested")
        db.add(a); db.commit(); safe_audit("request_appointment","appointment",a.id); st.success(f"Appointment request #{a.id} submitted.")
    ap=db.query(Appointment).filter_by(patient_user_id=me.id).order_by(Appointment.created_at.desc()).all()
    for a in ap:
        with st.expander(f"Appointment #{a.id} · {a.scheduled_date} · {a.mode} · {a.status}"):
            st.write(a.reason)
            doc=db.get(User,a.doctor_id) if a.doctor_id else None
            st.write(f"Doctor: {doc.name if doc else 'Awaiting assignment'}")
            if a.status in ["Assigned","Completed"] and a.mode=="Video":
                room=f"https://meet.jit.si/arogyabandhu-demo-{a.id}"
                st.warning("Demo video room uses a public Jitsi room. Do not discuss real patient information here.")
                st.markdown(f"[Join demo video room]({room})")
            if a.status=="Assigned" and a.mode=="Chat":
                st.caption("Open the chat room below to exchange demo messages.")
                chat_room(a)

def chat_room(a):
    key=f"appt-{a.id}"
    msgs=db.query(ChatMessage).filter_by(thread_key=key).order_by(ChatMessage.created_at.asc()).all()
    for msg in msgs:
        with st.chat_message(msg.role): st.write(msg.content)
    message=st.text_input("Message",key=f"msg_{key}")
    if st.button("Send message",key=f"send_{key}") and message.strip():
        db.add(ChatMessage(user_id=me.id,role="user" if me.role=="patient" else "assistant",content=message,thread_key=key)); db.commit(); rerun()

def map_for_records(emergencies, users=None, extra_facilities=None):
    pts=[]
    for e in emergencies:
        if e.latitude and e.longitude: pts.append({"lat":e.latitude,"lon":e.longitude,"label":f"Emergency #{e.id}","popup":f"{e.category} · {e.status}","color":"red","icon":"warning-sign"})
    for u in users or []:
        if u.latitude and u.longitude: pts.append({"lat":u.latitude,"lon":u.longitude,"label":u.name,"popup":f"{u.role} · {u.village}","color":"green","icon":"user"})
    for f in extra_facilities or []:
        if f.latitude and f.longitude: pts.append({"lat":f.latitude,"lon":f.longitude,"label":f.name,"popup":f.facility_type,"color":"blue","icon":"plus"})
    return pts

@st.fragment(run_every="10s")
def ambulance_live_queue():
    """Refresh the ambulance incident queue every ten seconds while its dashboard is open."""
    open_count=db.query(Emergency).filter_by(assigned_ambulance_id=me.id).filter(Emergency.status!="Closed").count()
    total_count=db.query(Emergency).filter_by(assigned_ambulance_id=me.id).count()
    a,b,c=st.columns(3); a.metric("Open SOS incidents",open_count); b.metric("All assigned incidents",total_count); c.metric("Service area",me.district or "Not set")
    st.subheader("Incoming SOS alerts · refreshes every 10 seconds")
    incoming=db.query(Emergency).filter_by(assigned_ambulance_id=me.id).filter(Emergency.status!="Closed").order_by(Emergency.created_at.desc()).all()
    if not incoming:
        st.success("No open SOS incidents are currently assigned to this ambulance account.")
        return
    for e in incoming:
        with st.container(border=True):
            st.markdown(f"### 🚨 SOS #{e.id} · {e.category}")
            st.write(f"**Received:** {e.created_at} · **Status:** {e.status}")
            st.write(f"**Location:** {e.location_text}")
            st.write(f"**Callback:** {e.phone or 'Not provided'}")
            st.write(f"**Details:** {e.details or 'Not provided'}")
            if e.latitude is not None and e.longitude is not None:
                st.markdown(f"[Navigate to patient in Google Maps](https://www.google.com/maps/dir/?api=1&destination={e.latitude},{e.longitude}) · [OpenStreetMap](https://www.openstreetmap.org/?mlat={e.latitude}&mlon={e.longitude}#map=15/{e.latitude}/{e.longitude})")
            else:
                st.warning("GPS coordinates were not captured. Use the village/landmark and call the patient.")
            asha=db.get(User,e.assigned_asha_id) if e.assigned_asha_id else None
            st.write(f"**ASHA coordination:** {asha.name if asha else 'Not assigned'} · {asha.phone if asha and asha.phone else 'No phone on file'}")
            statuses=["Alert created","Acknowledged","Ambulance assigned","En route","Patient reached","Transferred to facility","Closed"]
            current=e.status if e.status in statuses else "Alert created"
            new_status=st.selectbox("Incident status",statuses,index=statuses.index(current),key=f"ambulance_status_{e.id}")
            note=st.text_input("Dispatch / response note",key=f"ambulance_note_{e.id}")
            if st.button("Update ambulance response",key=f"ambulance_update_{e.id}"):
                e.status=new_status
                if note.strip(): e.details=(e.details or "")+f"\n[Ambulance update {datetime.utcnow().isoformat(timespec='minutes')}]: {note.strip()}"
                db.commit(); safe_audit("ambulance_update_emergency","emergency",e.id); st.success("Incident status updated."); rerun()


# PATIENT PAGES
if me.role=="patient":
    p=patient_for_user(me.id)
    if page=="Overview":
        st.markdown(f'<div class="hero"><h2>Namaste, {me.name} 👋</h2><p>Your health support, records and care team in one place.</p></div>',unsafe_allow_html=True)
        a,b,c,d=st.columns(4)
        a.metric("Patient ID",p.id if p else "—")
        b.metric("Appointments",db.query(Appointment).filter_by(patient_user_id=me.id).count())
        c.metric("Pending follow-ups",db.query(Followup).filter_by(patient_id=p.id,status="Pending").count() if p else 0)
        d.metric("Emergency alerts",db.query(Emergency).filter_by(caller_user_id=me.id).count())
        st.subheader("Quick actions")
        x,y,z=st.columns(3)
        with x: st.error("**Emergency?**"); st.write("Get help and share your location.")
        with y: st.info("**Feeling unwell?**"); st.write("Use the symptom checker for basic guidance.")
        with z: st.success("**Need a doctor?**"); st.write("Request a consultation.")
        st.caption("Your profile and health information are stored in your registered account.")
        if p:
            due=db.query(Followup).filter_by(patient_id=p.id,status="Pending").order_by(Followup.due_date).all()
            if due:
                st.subheader("Upcoming care reminders")
                st.dataframe([{"Due date":f.due_date,"Visit":f.kind,"Instructions":f.note or "—"} for f in due],use_container_width=True,hide_index=True)
            show_patient_record(p)
    elif page=="Emergency SOS": create_sos(p)
    elif page=="Symptom checker": symptom_checker()
    elif page=="AI health assistant": ai_assistant()
    elif page=="Find medicines & facilities": facility_search()
    elif page=="My health records":
        st.header("My health records")
        if p: show_patient_record(p)
        with st.form("profile_edit"):
            st.subheader("Update my profile")
            age=st.number_input("Age",0,120,int(p.age or 30) if p else 30)
            gender=st.selectbox("Gender",["Prefer not to say","Female","Male","Other"])
            blood=st.selectbox("Blood group",["Unknown","A+","A-","B+","B-","AB+","AB-","O+","O-"])
            allergies=st.text_input("Allergies",value=p.allergies or "" if p else "")
            ec=st.text_input("Emergency contact",value=p.emergency_contact or "" if p else "")
            if st.form_submit_button("Save profile") and p:
                p.age=int(age); p.gender=gender; p.blood_group=blood; p.allergies=allergies; p.emergency_contact=ec; db.commit(); st.success("Profile updated.")
    elif page=="Appointments & teleconsult": patient_appointments(p)

# ASHA PAGES
elif me.role=="asha":
    assigned=db.query(Patient).filter_by(asha_id=me.id).all()
    if page=="Overview":
        st.title("ASHA field dashboard")
        a,b,c=st.columns(3)
        a.metric("Assigned patients",len(assigned))
        b.metric("Open emergencies",db.query(Emergency).filter_by(assigned_asha_id=me.id).filter(Emergency.status!="Closed").count())
        c.metric("Pending follow-ups",db.query(Followup).filter_by(asha_id=me.id,status="Pending").count())
        st.subheader("Today's follow-up list")
        fs=db.query(Followup).filter_by(asha_id=me.id,status="Pending").order_by(Followup.due_date).all()
        if fs: st.dataframe([{"Patient":patient_name(f.patient_id),"Due":f.due_date,"Type":f.kind,"Notes":f.note} for f in fs],use_container_width=True,hide_index=True)
        else: st.success("No pending follow-ups.")
    elif page=="My assigned patients":
        st.header("My assigned patients")
        search=st.text_input("Search patient by name")
        rows=[p for p in assigned if search.lower() in p.name.lower()]
        for p in rows:
            with st.expander(f"{p.name} · #{p.id} · {p.district or ''}"):
                show_patient_record(p)
    elif page=="Emergency response":
        st.header("Emergency response · ASHA worker")
        st.caption("SOS incidents are routed here when this worker is assigned as the nearest or allocated ASHA.")
        es=db.query(Emergency).filter_by(assigned_asha_id=me.id).order_by(Emergency.created_at.desc()).all()
        for e in es:
            with st.expander(f"🚨 #{e.id} · {e.category} · {e.status}",expanded=e.status!="Closed"):
                st.write(e.location_text); st.write(e.phone,e.details)
                if e.latitude and e.longitude: st.markdown(f"[Navigate to patient](https://www.google.com/maps/dir/?api=1&destination={e.latitude},{e.longitude})")
                states=["Alert created","Acknowledged","Ambulance assigned","En route","Patient reached","Transferred to facility","Closed"]
                current=e.status if e.status in states else states[0]
                new=st.selectbox("Response status",states,index=states.index(current),key=f"status{e.id}")
                if st.button("Update response",key=f"update{e.id}"):
                    e.status=new; db.commit(); safe_audit("update_emergency","emergency",e.id); rerun()
        if not es: st.info("No assigned emergencies.")
    elif page=="Health-kit readings":
        st.header("Record health-kit reading")
        if not assigned: st.info("No assigned patients.")
        else:
            with st.form("reading"):
                patient=st.selectbox("Patient",assigned,format_func=lambda p:p.name)
                kind=st.selectbox("Measurement",["Blood pressure","Pulse","Temperature","SpO2","Blood glucose","Weight","Height","Mid-upper arm circumference"])
                value=st.text_input("Reading value",placeholder="e.g. 120/80")
                unit=st.text_input("Unit",value="as shown on device")
                notes=st.text_area("Notes")
                if st.form_submit_button("Save reading") and value.strip():
                    db.add(Reading(patient_id=patient.id,asha_id=me.id,worker_name=me.name,kind=kind,value=value,unit=unit,notes=notes)); db.commit(); safe_audit("add_reading","patient",patient.id); st.success("Reading saved to patient record.")
    elif page=="Pregnancy & child follow-ups":
        st.header("Pregnancy & child follow-ups")
        with st.form("follow"):
            patient=st.selectbox("Patient",assigned,format_func=lambda p:p.name) if assigned else None
            kind=st.selectbox("Follow-up type",["Antenatal visit","Postnatal visit","Newborn check","Child immunization","Growth monitoring","Nutrition counselling","Chronic care","General check-up"])
            due=st.date_input("Due date",date.today()+timedelta(days=7))
            note=st.text_area("Visit instructions")
            if st.form_submit_button("Create follow-up") and patient:
                db.add(Followup(patient_id=patient.id,asha_id=me.id,due_date=str(due),kind=kind,note=note)); db.commit(); safe_audit("create_followup","patient",patient.id); st.success("Follow-up reminder created.")
        fs=db.query(Followup).filter_by(asha_id=me.id).order_by(Followup.due_date).all()
        for f in fs:
            with st.expander(f"{patient_name(f.patient_id)} · {f.kind} · Due {f.due_date} · {f.status}"):
                st.write(f.note)
                if f.status=="Pending" and st.button("Mark visit completed",key=f"done{f.id}"):
                    f.status="Completed"; db.commit(); safe_audit("complete_followup","followup",f.id); rerun()
    elif page=="Medicine inventory":
        st.header("Medicine inventory")
        meds=db.query(Medicine).order_by(Medicine.name).all()
        if meds: st.dataframe([{"Medicine":m.name,"Stock":m.stock,"Facility":m.facility,"Expiry":m.expiry} for m in meds],use_container_width=True,hide_index=True)
        with st.form("asha_stock"):
            name=st.text_input("Medicine name"); stock=st.number_input("Current stock",0,100000,0); facility=st.text_input("Facility / village store",value=me.village or "")
            if st.form_submit_button("Update stock") and name.strip() and facility.strip():
                m=db.query(Medicine).filter_by(name=name,facility=facility).first()
                if m: m.stock=int(stock); m.updated_at=datetime.utcnow()
                else: db.add(Medicine(name=name,stock=int(stock),facility=facility))
                db.commit(); st.success("Inventory updated.")
    elif page=="Village map":
        st.header("Village & care-team map")
        pts=map_for_records(db.query(Emergency).filter_by(assigned_asha_id=me.id).all(),[me])
        for p in assigned:
            # patient pins only where coordinates are available on the linked user profile
            u=db.get(User,p.user_id)
            if u and u.latitude and u.longitude: pts.append({"lat":u.latitude,"lon":u.longitude,"label":p.name,"color":"blue"})
        map_view(pts,center=[me.latitude,me.longitude] if me.latitude and me.longitude else [17.8,79.0])
        st.caption("Map markers appear only for records with saved coordinates. Ask admin to update missing coordinates.")

# AMBULANCE RESPONSE DASHBOARD
elif me.role=="ambulance":
    if page=="Overview":
        st.title("24/7 Ambulance response dashboard")
        st.caption("Incoming SOS incidents for this response account refresh automatically every 10 seconds while this page remains open.")
        ambulance_live_queue()
        st.subheader("Incident location map")
        pts=map_for_records(db.query(Emergency).filter_by(assigned_ambulance_id=me.id).all(),[])
        map_view(pts,center=[me.latitude,me.longitude] if me.latitude is not None and me.longitude is not None else [17.8,79.0])
    elif page=="24/7 Ambulance response":
        st.header("24/7 Ambulance response")
        ambulance_live_queue()

# DOCTOR PAGES
elif me.role=="doctor":
    if page=="Overview":
        st.title("Doctor workspace")
        pending=db.query(Appointment).filter((Appointment.doctor_id==me.id)|(Appointment.doctor_id==None)).filter(Appointment.status.in_(["Requested","Assigned"])).count()
        a,b,c=st.columns(3); a.metric("Appointments awaiting review",pending); b.metric("Patients seen",db.query(Visit).filter_by(doctor_id=me.id).count()); c.metric("Today's date",date.today().strftime("%d %b"))
        st.info("Review appointment requests, check available history, and document your consultation.")
    elif page=="Appointment queue":
        st.header("Appointment queue")
        appts=db.query(Appointment).filter((Appointment.doctor_id==me.id)|(Appointment.doctor_id==None)).order_by(Appointment.created_at).all()
        for a in appts:
            p=db.get(Patient,a.patient_id) if a.patient_id else None
            with st.expander(f"Appointment #{a.id} · {p.name if p else 'Patient'} · {a.mode} · {a.status}"):
                st.write(a.reason); st.write(f"Requested date: {a.scheduled_date}")
                if a.doctor_id is None and st.button("Accept and assign to me",key=f"accept{a.id}"):
                    a.doctor_id=me.id; a.status="Assigned"; db.commit(); safe_audit("assign_appointment","appointment",a.id); rerun()
                if p: show_patient_record(p)
                with st.form(f"consult{a.id}"):
                    notes=st.text_area("Consultation notes")
                    plan=st.text_area("Plan / advice / referral")
                    if st.form_submit_button("Save consultation"):
                        db.add(Visit(patient_id=a.patient_id,doctor_id=me.id,visit_date=str(date.today()),complaint=a.reason,notes=notes,plan=plan))
                        a.status="Completed"; db.commit(); safe_audit("complete_consultation","appointment",a.id); st.success("Consultation saved.")
                if a.status=="Assigned" and a.mode=="Video":
                    st.warning("Demo video room; do not use with real patient information.")
                    st.markdown(f"[Open Jitsi demo room](https://meet.jit.si/arogyabandhu-demo-{a.id})")
                if a.status=="Assigned" and a.mode=="Chat": chat_room(a)
    elif page=="Patient records":
        ps=db.query(Patient).join(Appointment,Appointment.patient_id==Patient.id).filter(Appointment.doctor_id==me.id).distinct().all()
        if ps:
            search=st.text_input("Search patient")
            ps=[p for p in ps if search.lower() in p.name.lower()]
            for p in ps:
                with st.expander(f"{p.name} · #{p.id}"): show_patient_record(p)
        else: st.info("No patients linked to your appointments.")
    elif page=="Consultation room":
        st.info("Accept an appointment in Appointment queue to open its chat/video demo room and save consultation notes.")
    elif page=="District health overview":
        st.header("District health overview")
        state=st.selectbox("State",list(STATES)); district=st.selectbox("District",STATES[state])
        pts=db.query(Patient).filter_by(state=state,district=district).all()
        st.metric("Patients registered in this district",len(pts))
        st.caption("Counts reflect records entered in this system, not official public-health surveillance.")

# ADMIN PAGES
elif me.role=="admin":
    if page=="Overview":
        st.markdown('<div class="hero"><h2>Administrator control centre</h2><p>Manage registered users and emergency response across Andhra Pradesh and Telangana.</p></div>',unsafe_allow_html=True)
        a,b,c,d=st.columns(4)
        a.metric("Registered users",db.query(User).count()); b.metric("Patients",db.query(Patient).count())
        c.metric("Open SOS alerts",db.query(Emergency).filter(Emergency.status!="Closed").count()); d.metric("Appointments",db.query(Appointment).count())
        st.subheader("Quick system health")
        st.success("Database connected")
        st.info("SMS requires configured provider credentials. Official 108/102/112 dispatch and surveillance feeds require authorized integrations.")
    elif page=="Users & patient allocation":
        st.header("Create staff account")
        with st.form("staff"):
            name=st.text_input("Full name"); uname=st.text_input("Username"); pw=st.text_input("Temporary password",type="password")
            role=st.selectbox("Role",["asha","doctor","ambulance","admin"]); phone=st.text_input("Phone (+91...)")
            lang=st.selectbox("Language",LANGUAGES); state=st.selectbox("State",list(STATES)); district=st.selectbox("District",STATES[state])
            village=st.text_input("Village / service area")
            lat=st.number_input("Latitude (0 if unknown)",format="%.6f",value=0.0); lon=st.number_input("Longitude (0 if unknown)",format="%.6f",value=0.0)
            if st.form_submit_button("Create staff account"):
                if not name.strip() or not uname.strip() or len(pw)<8 or db.query(User).filter_by(username=uname.strip().lower()).first(): st.error("Check required fields, password length (8+) and username uniqueness.")
                else:
                    db.add(User(name=name,username=uname.strip().lower(),password_hash=hash_password(pw),role=role,phone=phone,language=lang,state=state,district=district,village=village,latitude=lat,longitude=lon)); db.commit(); st.success("Staff account created.")
        st.subheader("Allocate patient to ASHA worker")
        pats=all_patients(); ash=db.query(User).filter_by(role="asha",active=True).all()
        if pats and ash:
            with st.form("allocate"):
                psel=st.selectbox("Patient",pats,format_func=lambda p:p.name); asel=st.selectbox("ASHA worker",ash,format_func=lambda u:f"{u.name} · {u.district or ''}")
                if st.form_submit_button("Assign patient"):
                    psel.asha_id=asel.id; db.commit(); safe_audit("allocate_patient","patient",psel.id); st.success("Patient assigned.")
        st.dataframe([{"Name":u.name,"Username":u.username,"Role":u.role,"Phone":u.phone,"State":u.state,"District":u.district,"Active":u.active} for u in db.query(User).all()],use_container_width=True,hide_index=True)
    elif page=="Emergency control room":
        st.header("Emergency control room")
        es=db.query(Emergency).order_by(Emergency.created_at.desc()).all()
        st.dataframe([{"ID":e.id,"Created":e.created_at,"Type":e.category,"Area":e.location_text,"ASHA":db.get(User,e.assigned_asha_id).name if e.assigned_asha_id and db.get(User,e.assigned_asha_id) else "Unassigned","Ambulance":db.get(User,e.assigned_ambulance_id).name if e.assigned_ambulance_id and db.get(User,e.assigned_ambulance_id) else "Unassigned","Status":e.status} for e in es],use_container_width=True,hide_index=True)
        pts=map_for_records(es,db.query(User).filter_by(role="asha").all())
        map_view(pts)
        for e in es:
            with st.expander(f"Incident #{e.id} · {e.status}"):
                status=st.selectbox("Status",["Alert created","Acknowledged","En route","Patient reached","Transferred to facility","Closed"],index=["Alert created","Acknowledged","En route","Patient reached","Transferred to facility","Closed"].index(e.status) if e.status in ["Alert created","Acknowledged","En route","Patient reached","Transferred to facility","Closed"] else 0,key=f"admin_e{e.id}")
                if st.button("Save status",key=f"admin_save{e.id}"): e.status=status; db.commit(); rerun()
    elif page=="District map":
        st.header("AP & Telangana district coverage")
        state=st.selectbox("State",list(STATES)); district=st.selectbox("District",STATES[state])
        st.metric("Districts available in selector",len(STATES[state]))
        users=db.query(User).filter_by(state=state,district=district).all()
        pats=db.query(Patient).filter_by(state=state,district=district).all()
        es=db.query(Emergency).filter_by(state=state,district=district).all()
        st.write(f"**{district}:** {len(pats)} patients · {len(users)} staff · {len(es)} emergencies in the database.")
        pts=map_for_records(es,[u for u in users if u.role=="asha"])
        state_center=[16.5,80.6] if state=="Andhra Pradesh" else [17.9,79.0]
        map_view(pts,center=state_center,zoom=7)
        st.caption("The district selector covers the configured AP and Telangana districts. Map pins require real coordinates; boundaries and official facility points are not bundled.")
    elif page=="Facility & medicine manager":
        st.header("Facility directory")
        with st.form("facility"):
            name=st.text_input("Facility name"); typ=st.selectbox("Type",["PHC","Community Health Centre","District Hospital","Private clinic","Pharmacy"])
            state=st.selectbox("State",list(STATES)); district=st.selectbox("District",STATES[state])
            village=st.text_input("Village / locality"); address=st.text_input("Full address"); phone=st.text_input("Phone")
            lat=st.number_input("Latitude (0 if unknown)",format="%.6f"); lon=st.number_input("Longitude (0 if unknown)",format="%.6f")
            if st.form_submit_button("Save facility") and name.strip():
                db.add(Facility(name=name,facility_type=typ,state=state,district=district,village=village,address=address,phone=phone,latitude=lat or None,longitude=lon or None)); db.commit(); st.success("Facility saved.")
        st.subheader("Medicine stock")
        with st.form("medadmin"):
            name=st.text_input("Medicine name"); stock=st.number_input("Available quantity",0,100000,0); facility=st.text_input("Facility name"); expiry=st.text_input("Expiry date (YYYY-MM-DD)")
            if st.form_submit_button("Save stock") and name.strip() and facility.strip():
                m=db.query(Medicine).filter_by(name=name,facility=facility).first()
                if m: m.stock=int(stock); m.expiry=expiry; m.updated_at=datetime.utcnow()
                else: db.add(Medicine(name=name,stock=int(stock),facility=facility,expiry=expiry))
                db.commit(); st.success("Medicine stock saved.")
        st.dataframe([{"Medicine":m.name,"Stock":m.stock,"Facility":m.facility,"Expiry":m.expiry} for m in db.query(Medicine).all()],use_container_width=True,hide_index=True)
        st.subheader("Registered facilities")
        st.dataframe([{"Name":f.name,"Type":f.facility_type,"State":f.state,"District":f.district,"Phone":f.phone} for f in db.query(Facility).all()],use_container_width=True,hide_index=True)
    elif page=="Health bulletin":
        st.header("District health bulletin")
        state=st.selectbox("State",list(STATES)); district=st.selectbox("District",STATES[state])
        st.warning("DEMO CONTENT ONLY: these illustrative seasonal reminders are not live outbreak reports and do not indicate disease prevalence in this district.")
        season=st.selectbox("Sample bulletin",["Monsoon preparedness","Summer health","General prevention"])
        bulletins={
        "Monsoon preparedness":[("Diarrhoeal illness prevention","Use safe drinking water, wash hands, and seek care for dehydration or blood in stool."),("Mosquito-borne illness prevention","Remove standing water, use mosquito protection, and seek medical review for fever.")],
        "Summer health":[("Heat illness prevention","Drink safe fluids, avoid peak heat where possible, and seek urgent care for confusion or collapse."),("Food safety","Eat freshly prepared food and maintain safe water storage.")],
        "General prevention":[("Routine immunization","Check the child's immunization card and visit the local health worker for due vaccines."),("Maternal health","Attend scheduled antenatal visits and seek urgent care for bleeding, severe headache or reduced fetal movement.")]}
        for title,desc in bulletins[season]:
            with st.container(border=True): st.markdown(f"**{title}**"); st.write(desc)
        st.caption(f"Selected coverage: {district}, {state}. Content is general education only.")
    elif page=="Audit trail":
        logs=db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(500).all()
        st.dataframe([{"Time":x.created_at,"User ID":x.user_id,"Action":x.action,"Entity":x.entity_type,"Record ID":x.entity_id} for x in logs],use_container_width=True,hide_index=True)

db.close()
