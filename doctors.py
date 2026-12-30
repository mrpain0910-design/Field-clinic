import json, math, urllib.parse, urllib.request
import pandas as pd
import streamlit as st

AGENT = {"User-Agent": "AI-SmartCare-student-project/1.0"}

def fetch(url, data=None):
    with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=AGENT), timeout=30) as r:
        return json.load(r)

@st.cache_data(ttl=86400, show_spinner=False)
def locate(place):
    q = urllib.parse.urlencode({"q": place, "format": "json", "limit": 1})
    found = fetch("https://nominatim.openstreetmap.org/search?" + q)
    return (float(found[0]["lat"]), float(found[0]["lon"])) if found else None

@st.cache_data(ttl=3600, show_spinner="Finding doctors nearby...")
def nearby(lat, lon):
    query = f'[out:json][timeout:25];nwr["amenity"~"^(doctors|clinic|hospital)$"](around:15000,{lat},{lon});out center 200;'
    result = fetch("https://overpass-api.de/api/interpreter", urllib.parse.urlencode({"data": query}).encode())
    places = []
    for e in result["elements"]:
        tags, pos = e.get("tags", {}), e.get("center", e)
        if "name" not in tags:
            continue
        km = 111 * math.hypot(pos["lat"] - lat, (pos["lon"] - lon) * math.cos(math.radians(lat)))
        places.append({"name": tags["name"], "lat": pos["lat"], "lon": pos["lon"], "km": km,
                       "type": tags["amenity"], "phone": tags.get("phone") or tags.get("contact:phone"),
                       "speciality": tags.get("healthcare:speciality", "")})
    return sorted(places, key=lambda p: p["km"])

def current_place():
    return st.session_state.get("city", "Cuddalore, Tamil Nadu")

def sidebar_map():
    st.session_state.setdefault("city", "Cuddalore, Tamil Nadu")
    st.text_input("📍 Your location", key="city")
    try:
        here = locate(current_place())
        if here:
            st.map(pd.DataFrame([{"lat": here[0], "lon": here[1]}]), zoom=11, height=220)
        else:
            st.caption("Place not found. Try a nearby town name.")
    except Exception:
        st.caption("Map is unavailable right now.")
    st.toggle("🩺 Fetch doctors", key="fetch")

def show(specialist="General Physician"):
    st.subheader(f"Doctors and hospitals near {current_place()}")
    try:
        here = locate(current_place())
        if not here:
            st.warning("Place not found. Enter a nearby town name in the sidebar.")
            return
        places = nearby(*here)
    except Exception:
        st.warning("The map service is busy. Please try again in a minute.")
        return
    if not places:
        st.info("No listed doctors within 15 km. Visit your nearest government hospital.")
        return
    word = specialist.split()[0].lower()[:6]  # e.g. "dermat", "cardio"
    top = sorted(places, key=lambda p: word not in p["speciality"].lower())[:8]
    st.caption(f"You may need a {specialist}. Call first to confirm one is available. Source: OpenStreetMap, which may be incomplete.")
    st.map(pd.DataFrame(top)[["lat", "lon"]], height=300)
    for p in top:
        phone = f" · 📞 {p['phone']}" if p["phone"] else ""
        st.markdown(f"**{p['name']}**  \n{p['type'].title()} · {p['km']:.1f} km{phone}")
    st.caption("In an emergency, call 108.")
