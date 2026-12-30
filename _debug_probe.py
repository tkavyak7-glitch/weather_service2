"""Exercise chatbot functions and record outcomes. Debug only."""
import json
import time
from datetime import datetime, timedelta

from chatbot import find_city, handle_message, looks_like_weather
from nlp_engine import detect_intent, extract_city
from telugu import extract_city as te_city
from telugu import normalize as te_norm
from weather_service import get_coordinates, get_weather, normalize_text, parse_request, split_city

LOG = r"e:\INTERNSHIP1\.cursor\debug-468995.log"

FAKE_DATES = [(datetime(2026, 12, 25) + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(16)]
FAKE = {"daily": {"time": FAKE_DATES}, "current": {}}


def log(hid, msg, data):
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps({
            "sessionId": "468995", "hypothesisId": hid, "location": "_debug_probe.py",
            "message": msg, "data": data, "timestamp": int(time.time() * 1000),
        }) + "\n")


PHRASES = [
    "Will it rain today?",
    "Chennai",
    "Tirupati weather",
    "weather in Chennai tomorrow",
    "tomorrow",
    "what should I wear tomorrow in Tirupati",
    "7 day forecast",
    "day after tomorrow in Delhi",
    "next monday in Mumbai",
    "in 3 days",
    "weekend",
    "humidity in Hyderabad",
    "hello",
    "thanks",
    "help",
    "yesterday in Chennai",
    "Kothapalli, Chittoor",
    "తిరుపతిలో రేపు వర్షం పడుతుందా",
    "weather of 7 days from today in tirupati",
    "wether in chennai",
    "will it rain in New York tomorrow",
]

for text in PHRASES:
    intent = detect_intent(text)
    city_ex = extract_city(text)
    rest, split = split_city(text)
    found = find_city(text, "Chennai, Tamil Nadu, India")
    parsed = parse_request(rest if split else text, FAKE)
    log("D", "phrase", {
        "text": text, "intent": intent, "extract_city": city_ex,
        "split": split, "rest": rest, "find_city": found,
        "parsed": parsed, "norm": normalize_text(text),
        "looks": looks_like_weather(text, "Chennai"),
    })

te = "తిరుపతిలో రేపు వర్షం పడుతుందా"
log("B", "telugu helpers", {"norm": te_norm(te), "city": te_city(te), "intent_raw": detect_intent(te), "intent_norm": detect_intent(te_norm(te))})

# cities that fuzzy matching might destroy
for city in ["Salem", "Agra", "Surat", "Nellore", "Guntur", "Mysore", "Warangal", "Pune", "Goa", "Kota", "Delhi", "Chennai"]:
    log("C", "city token", {"city": city, "norm": normalize_text(city)})

# offline replies (no network): greeting, unknown, ask city
for text in ["hello", "Will it rain today?", "Chennai", "Tirupati weather"]:
    reply, loc = handle_message(text, None)
    log("A", "handle offline", {"text": text, "reply": reply, "loc": loc})

# one live weather call
try:
    loc = get_coordinates("Chennai")
    weather = get_weather(loc["latitude"], loc["longitude"]) if loc else None
    keys = list(weather.keys()) if weather else None
    daily_keys = list(weather["daily"].keys()) if weather else None
    reply, saved = handle_message("will it rain tomorrow in Chennai", None)
    log("F", "live weather", {
        "found": bool(loc), "name": None if not loc else loc.get("full_name"),
        "keys": keys, "daily_keys": daily_keys,
        "reply": None if reply is None else reply[:300],
    })
except Exception as e:
    log("F", "live weather failed", {"error": type(e).__name__, "detail": str(e)[:300]})
