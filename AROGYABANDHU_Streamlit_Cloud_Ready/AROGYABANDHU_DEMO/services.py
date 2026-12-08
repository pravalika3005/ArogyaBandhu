import os, math, json, urllib.request
from db import User

LANGUAGES=["English","Hindi","Telugu","Tamil","Kannada","Bengali"]

def find_nearest_asha(db,lat,lon):
    if not lat or not lon: return None
    candidates=db.query(User).filter_by(role="asha",active=True).filter(User.latitude.isnot(None),User.longitude.isnot(None)).all()
    if not candidates: return None
    def dist(u):
        r=6371
        p1,p2=math.radians(lat),math.radians(u.latitude)
        dp=math.radians(u.latitude-lat); dl=math.radians(u.longitude-lon)
        a=math.sin(dp/2)**2+math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
        return 2*r*math.asin(math.sqrt(a))
    return min(candidates,key=dist)


def find_nearest_ambulance(db,lat,lon,state=None,district=None):
    """Select active ambulance operator, preferring same district/state."""
    candidates=db.query(User).filter_by(role="ambulance",active=True).all()
    if not candidates: return None
    local=[u for u in candidates if u.district==district and (not state or u.state==state)] if district else []
    regional=[u for u in candidates if not state or u.state==state]
    candidates=local or regional or candidates
    located=[u for u in candidates if u.latitude is not None and u.longitude is not None]
    if lat and lon and located:
        def dist(u):
            r=6371; p1,p2=math.radians(lat),math.radians(u.latitude)
            dp=math.radians(u.latitude-lat); dl=math.radians(u.longitude-lon)
            a=math.sin(dp/2)**2+math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
            return 2*r*math.asin(math.sqrt(a))
        return min(located,key=dist)
    return candidates[0]

def send_emergency_notifications(db,event,asha,ambulance=None):
    messages=[]
    # Twilio SMS: configure credentials and verified recipient numbers.
    sid=os.getenv("TWILIO_ACCOUNT_SID"); token=os.getenv("TWILIO_AUTH_TOKEN")
    sender=os.getenv("TWILIO_FROM_NUMBER")
    recipients=[]
    if asha and asha.phone: recipients.append(("ASHA",asha.phone))
    if ambulance and ambulance.phone: recipients.append(("Ambulance response desk",ambulance.phone))
    dispatch_phone=os.getenv("AMBULANCE_DISPATCH_PHONE")
    if dispatch_phone: recipients.append(("Ambulance dispatch",dispatch_phone))
    if not (sid and token and sender):
        messages.append("In-app SOS is routed to the assigned ASHA and ambulance dashboards. SMS was not sent: configure Twilio credentials to enable phone alerts.")
        return messages
    from urllib.parse import urlencode
    import base64
    body=f"AROGYABANDHU SOS #{event.id}. {event.category}. Location: {event.location_text}. Coordinates: {event.latitude},{event.longitude}. Callback: {event.phone}. Call emergency services if needed."
    for label,to in recipients:
        data=urlencode({"From":sender,"To":to,"Body":body}).encode()
        req=urllib.request.Request(f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json",data=data)
        auth=base64.b64encode(f"{sid}:{token}".encode()).decode()
        req.add_header("Authorization","Basic "+auth)
        try:
            with urllib.request.urlopen(req,timeout=12) as res:
                messages.append(f"{label} SMS provider accepted message (HTTP {res.status}); delivery is not guaranteed.")
        except Exception as ex:
            messages.append(f"{label} SMS failed: {type(ex).__name__}.")
    if not recipients: messages.append("No responder phone numbers configured. The incident remains visible in the app dashboards.")
    return messages

def triage(group,age,symptoms,duration):
    s=set(symptoms)
    red={"Difficulty breathing","Unconsciousness / difficult to wake","Seizure","Severe bleeding","Chest pain","Blue lips or face","Pregnancy bleeding","Severe headache in pregnancy","Blurred vision in pregnancy","Reduced fetal movement"}
    amber={"Severe dehydration","Unable to drink / breastfeed","Repeated vomiting","Blood in stool","High fever","Severe abdominal pain"}
    if s & red:
        return {"level":"HIGH","headline":"One or more emergency warning signs were selected.",
        "action":"Seek immediate in-person emergency assessment. Call 112 in India or go to the nearest emergency facility. Do not wait for an online consultation or this app. Keep the patient accompanied.",
        "red_flags":"Breathing difficulty, unconsciousness, seizure, severe bleeding, chest pain, pregnancy bleeding, severe pregnancy headache/vision changes, reduced fetal movement or rapid deterioration.",
        "disclaimer":"Rule-based safety prompt only. Not a diagnosis, validated risk score or substitute for clinical assessment."}
    if s & amber or (group=="Child under 5" and "Fever" in s) or (group=="Older adult (60+)" and ("Fever" in s or "Weakness" in s)):
        return {"level":"MEDIUM","headline":"Prompt clinical review is recommended.",
        "action":"Contact an ASHA/ANM or PHC today for assessment and consider a doctor consultation. If symptoms worsen or a danger sign appears, seek emergency care immediately. Do not start prescription medicines based on this screen.",
        "red_flags":"Any breathing difficulty, confusion, unconsciousness, seizure, severe dehydration, inability to drink, severe pain or rapid worsening.",
        "disclaimer":"Conservative rules, not a clinically validated prediction model. A clinician must determine the care pathway."}
    if s:
        return {"level":"LOW","headline":"No listed emergency danger sign was selected.",
        "action":"This does not prove the illness is mild. Rest, maintain fluids if safe to swallow, monitor symptoms and contact a health worker if symptoms persist or worsen. Follow local public-health advice and age/pregnancy-specific guidance.",
        "red_flags":"Seek urgent care for breathing difficulty, unconsciousness, seizure, severe bleeding, chest pain, pregnancy danger signs, inability to drink or rapid worsening.",
        "disclaimer":"Not a diagnosis. Absence of a listed danger sign does not rule out serious illness."}
    return {"level":"LOW","headline":"Select symptoms to receive guidance.",
        "action":"If the person is unwell, contact a trained health worker. Do not use an empty symptom form to decide that care is unnecessary.",
        "red_flags":"Any severe or rapidly worsening symptom.",
        "disclaimer":"Not a medical assessment."}

def ai_reply(prompt,language):
    key=os.getenv("OPENAI_API_KEY")
    if not key:
        return ("AI service is not configured. You can still use Smart Health Guidance for basic safety screening. "
                "For urgent symptoms, call 112 or visit an emergency facility. Configure an approved AI provider "
                "and clinically reviewed multilingual prompts before enabling this assistant.")
    # OpenAI-compatible Responses API call; keep model configurable.
    model=os.getenv("OPENAI_MODEL","gpt-4.1-mini")
    payload={"model":model,"input":[
      {"role":"system","content":f"You are a cautious public-health information assistant. Reply in {language}, in simple accessible language. Do not diagnose, prescribe, or claim certainty. Ask concise clarifying questions when useful. Identify emergency danger signs and direct immediate in-person care; never route emergencies to chat. Encourage qualified clinicians and local PHC. Do not invent local outbreak data."},
      {"role":"user","content":prompt}],
      "max_output_tokens":500}
    req=urllib.request.Request("https://api.openai.com/v1/responses",data=json.dumps(payload).encode(),
       headers={"Authorization":"Bearer "+key,"Content-Type":"application/json"})
    try:
        with urllib.request.urlopen(req,timeout=25) as r: data=json.loads(r.read())
        texts=[]
        for item in data.get("output",[]):
            for c in item.get("content",[]):
                if c.get("type")=="output_text": texts.append(c.get("text",""))
        return "\n".join(texts) or "I could not generate a response. Please contact a health worker."
    except Exception:
        return "The AI service is temporarily unavailable. Please contact a health worker or PHC."
