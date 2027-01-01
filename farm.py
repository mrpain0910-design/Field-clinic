import json, os
from datetime import date, timedelta
import numpy as np
import pandas as pd
import streamlit as st
from PIL import Image

NAN = float("nan")  # rule-based results have no model confidence
CROPS = {  # crop: (Kc mid, root depth mm, typical t/ha, days, N kg/ha)
    "Rice": (1.20, 500, 4.2, 120, 120), "Wheat": (1.15, 900, 3.5, 120, 120), "Maize": (1.20, 900, 5.0, 110, 135),
    "Tomato": (1.15, 700, 30, 130, 120), "Cotton": (1.15, 1000, 2.2, 170, 100), "Sugarcane": (1.25, 1200, 70, 360, 250),
    "Potato": (1.15, 500, 22, 100, 120), "Brinjal": (1.05, 700, 28, 140, 100), "Chilli": (1.05, 700, 10, 150, 100),
    "Okra": (1.00, 600, 11, 100, 80), "Onion": (1.05, 400, 17, 120, 90), "Cabbage": (1.05, 500, 28, 100, 120),
    "Cauliflower": (1.05, 500, 22, 110, 120), "Cucumber": (1.00, 600, 18, 90, 90),
    "Bean": (1.05, 600, 8, 90, 50), "Radish": (0.90, 300, 20, 50, 70), "Bitter Gourd": (1.00, 700, 12, 120, 90),
    "Bottle Gourd": (1.00, 700, 25, 130, 90), "Ridge Gourd": (1.00, 700, 12, 120, 90), "Snake Gourd": (1.00, 700, 15, 140, 90),
}
ADVICE = [  # words in the class name -> general care
    (("healthy",), "No disease seen. Keep checking the leaves every week."),
    (("virus", "curl", "mosaic", "yellow"), "Remove badly affected plants and control whitefly and aphids, which spread viruses."),
    (("insect", "mite", "jassid"), "Hand-pick pests, use sticky traps or neem spray."),
    (("wilt",), "Remove wilted plants, improve drainage and rotate crops."),
    (("bacterial", "black rot"), "Remove infected leaves, avoid overhead watering and do not work on wet plants."),
    (("mildew", "mold", "spot", "blight", "rust", "anthracnose"), "Remove infected leaves, improve airflow and ask about a suitable fungicide."),
]

def hero(title, text):
    st.markdown(f"<div style='background:linear-gradient(135deg,#0f4a34,#0a2a3d);border:1px solid #22c55e;border-radius:14px;padding:20px;margin-bottom:12px'><h2>{title}</h2><p>{text}</p></div>", unsafe_allow_html=True)

@st.cache_resource
def veg_model():
    if not os.path.exists("models/veg_model.keras"):
        return None
    import tensorflow as tf
    try:
        with open("models/veg_classes.json") as f:
            return tf.keras.models.load_model("models/veg_model.keras"), json.load(f)
    except Exception as error:
        st.warning(f"Your vegetable model could not be loaded: {error}")
        return None

def veg_predict(img):
    """Top three (class, confidence) from your own model, or an empty list."""
    loaded = veg_model()
    if not loaded:
        return []
    model, classes = loaded
    probs = model.predict(np.array(img.resize((224, 224)), dtype="float32")[None], verbose=0)[0]
    return [(classes[i].replace("_", " "), float(probs[i]) * 100) for i in np.argsort(probs)[::-1][:3]]

def crop_page(screen_leaf, add_history):
    hero("Diagnose your crop in minutes", "Upload a leaf photo and the model names the crop and disease.")
    photo = st.file_uploader("Leaf photo (JPG/PNG)", type=["jpg", "jpeg", "png"])
    if not photo:
        return
    img = Image.open(photo).convert("RGB")
    st.image(img, width=240)
    top = veg_predict(img)
    result = top[0] if top and top[0][1] >= 50 else None
    if not result:  # other crops: try the PlantVillage model, only if it is very sure
        cond, conf = screen_leaf(img)[:2]
        if conf >= 80:
            result = (cond, conf)
    if not result:
        st.warning("Not sure about this photo. Take a clear, close photo of one leaf in daylight.")
        for name, conf in top:
            st.write(f"Possible: {name} ({conf:.1f}%)")
        return
    name, conf = result
    st.success(f"**Photo result:** {name} ({conf:.1f}%)")
    for words, advice in ADVICE:
        if any(w in name.lower() for w in words):
            st.info(advice)
            break
    st.caption("A model prediction can be wrong. Confirm with your agriculture officer before spraying.")
    if st.session_state.get("last_leaf") != photo.file_id:  # log each photo once
        st.session_state.last_leaf = photo.file_id
        add_history("Crop Disease Detection", name, conf)

def irrigation_page(add_history):
    hero("Water only when the field needs it", "Enter soil, weather and crop details to get a water plan.")
    a, b, c = st.columns(3)
    crop = a.selectbox("Crop", list(CROPS))
    stage = b.selectbox("Growth stage", ["Initial", "Development", "Mid-season", "Late season"], index=2)
    soil = c.selectbox("Soil type", ["Sandy", "Loam", "Clay"], index=1)
    moisture = a.number_input("Soil moisture (%)", 0, 60, 22)
    temp = b.number_input("Temperature (°C)", 10, 48, 32)
    hum = c.number_input("Humidity (%)", 10, 100, 45)
    rain = a.number_input("Rain forecast (mm, 48 h)", 0, 300, 0)
    area = b.number_input("Field area (hectares)", 0.1, 100.0, 1.0)
    method = c.selectbox("Irrigation method", ["Flood / furrow", "Sprinkler", "Drip"])
    flow = a.number_input("Pump flow (litres per minute)", 50, 5000, 500)
    if not st.button("Plan irrigation", type="primary"):
        return
    kc, root = CROPS[crop][:2]
    kc *= {"Initial": 0.5, "Development": 0.8, "Mid-season": 1.0, "Late season": 0.75}[stage]
    full, dry = {"Sandy": (12, 5), "Loam": (27, 12), "Clay": (38, 22)}[soil]
    use = 0.109 * (temp + 17.8) * (1 + (50 - hum) / 200) * kc  # mm per day, approximate
    limit = full - (full - dry) * (0.2 if crop == "Rice" else 0.5)
    net = max(0, (full - moisture) / 100 * root - 0.8 * rain) if moisture <= limit else 0
    gross = net / {"Flood / furrow": 0.6, "Sprinkler": 0.75, "Drip": 0.9}[method]
    litres = gross * area * 10000
    x, y, z = st.columns(3)
    x.metric("Water to apply", f"{gross:.1f} mm")
    y.metric("Total volume", f"{litres:,.0f} L")
    z.metric("Pump time", f"{litres / flow / 60:.1f} h")
    if net:
        st.warning("Irrigate today, early morning or evening.")
    else:
        days = max(1, int((moisture - limit) / 100 * root / use))
        st.success(f"No irrigation needed today. Check again in about {days} day(s).")
    st.write(f"Daily crop water use: about **{use:.1f} mm**.")
    if method != "Drip" and net:
        st.info(f"Drip irrigation would save about {litres - net / 0.9 * area * 10000:,.0f} L this time.")
    st.caption("Estimate from standard crop factors. Check the soil in the field before watering.")
    add_history("Smart Irrigation", f"{gross:.1f} mm needed", NAN)

def yield_page(add_history):
    hero("See your harvest before it happens", "Forecast yield and find what is holding it back.")
    a, b = st.columns(2)
    crop = a.selectbox("Crop", list(CROPS))
    area = b.number_input("Area (hectares)", 0.1, 100.0, 2.0)
    rain = a.number_input("Season rainfall (mm)", 0, 3000, 500)
    temp = b.number_input("Average temperature (°C)", 10, 45, 26)
    nitrogen = a.number_input("Nitrogen applied (kg/ha)", 0, 400, 80)
    quality = b.number_input("Soil quality (1–5)", 1, 5, 3)
    irrigated = a.selectbox("Irrigation available", ["Yes", "No"])
    pest = b.selectbox("Pest and disease pressure", ["Low", "Medium", "High"], index=1)
    sown = a.date_input("Sowing date", date.today())
    price = b.number_input("Market price (₹ per quintal)", 0, 100000, 0)
    cost = a.number_input("Farming cost (₹ per hectare)", 0, 1000000, 0)
    if not st.button("Predict yield", type="primary"):
        return
    base, days, need = CROPS[crop][2:]
    factors = [  # name, score (1 = ideal), fix
        ("Water", 1.0 if irrigated == "Yes" else min(1.0, 0.4 + rain / 1500), "Add irrigation at flowering and filling stages."),
        ("Temperature", max(0.6, 1 - max(0, abs(temp - 26) - 4) * 0.03), "Adjust the sowing date or use a tolerant variety."),
        ("Nitrogen", min(1.0, 0.6 + 0.4 * nitrogen / need), "Do a soil test and apply nitrogen in split doses."),
        ("Soil quality", 0.7 + 0.1 * min(quality, 3), "Add compost or green manure."),
        ("Pests", {"Low": 1.0, "Medium": 0.88, "High": 0.7}[pest], "Scout weekly and use integrated pest management."),
    ]
    total = base * area
    for _, score, _ in factors:
        total *= score
    x, y = st.columns(2)
    x.metric("Expected harvest", f"{total:.1f} tonnes")
    y.metric("Expected harvest date", f"{sown + timedelta(days=days):%d %b %Y}")
    if price:
        income = total * 10 * price
        x.metric("Expected income", f"₹{income:,.0f}")
        if cost:
            y.metric("Expected profit", f"₹{income - cost * area:,.0f}")
    st.bar_chart(pd.DataFrame({"Score (%)": [f[1] * 100 for f in factors]}, index=[f[0] for f in factors]))
    for name, score, fix in factors:
        if score < 0.99:
            st.info(f"**{name}** is costing about {(1 - score) * 100:.0f}%: {fix}")
    st.caption("A rule-based estimate, not a trained model. Real yields vary with variety and weather.")
    add_history("Crop Yield Prediction", f"{crop}: {total:.2f} tons", NAN)
