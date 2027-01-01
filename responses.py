"""Friendly, human-sounding replies for the weather chatbot."""

import contextvars
import random
from datetime import datetime

from weather_service import get_weather_description

_LANG_OVERRIDE = contextvars.ContextVar("weather_reply_lang", default=None)


def set_lang_override(lang):
    """Set the reply language for the current context (returns a reset token)."""
    return _LANG_OVERRIDE.set(lang)


def reset_lang_override(token):
    _LANG_OVERRIDE.reset(token)

# Set to False if emojis look broken in your terminal
USE_EMOJI = True


def _e(symbol):
    return (" " + symbol) if USE_EMOJI else ""


RAIN_CODES = {51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82, 95, 96, 99}


# ---------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------
def _fmt(value):
    return "?" if value is None else f"{value:.0f}"


def _info(weather, i):
    """Collect everything we know about day number i (0 = today)."""
    daily = weather["daily"]

    def get(key):
        try:
            return daily[key][i]
        except (KeyError, IndexError):
            return None

    code = get("weather_code")
    return {
        "i": i,
        "date": datetime.strptime(daily["time"][i], "%Y-%m-%d"),
        "tmax": get("temperature_2m_max"),
        "tmin": get("temperature_2m_min"),
        "pop": get("precipitation_probability_max"),
        "wind": get("wind_speed_10m_max"),
        "code": code,
        "desc": get_weather_description(code) if code is not None
        else "unknown conditions",
    }


def _when(info):
    names = {0: "today", 1: "tomorrow", 2: "the day after tomorrow"}
    if info["i"] in names:
        return names[info["i"]]
    return f"on {info['date']:%A} ({info['date']:%d %b})"


def _when_cap(info):
    text = _when(info)
    return text[0].upper() + text[1:]


def _label(info):
    if info["i"] == 0:
        return f"Today ({info['date']:%a %d %b})"
    if info["i"] == 1:
        return f"Tomorrow ({info['date']:%a %d %b})"
    return f"{info['date']:%A %d %b}"


def _short(info):
    return f"{info['date']:%a %d %b}"


def _rain_level(info):
    """'high', 'medium' or 'low' chance of rain for that day."""
    pop = info["pop"]
    wet = info["code"] in RAIN_CODES
    if pop is None:
        return "high" if wet else "low"
    if pop >= 60 or (wet and pop >= 40):
        return "high"
    if pop >= 30 or wet:
        return "medium"
    return "low"


def _chance(info, word="about"):
    if info["pop"] is None:
        return ""
    return f" ({word} {info['pop']:.0f}% chance)"


def _heat_tip(tmax):
    if tmax is None:
        return ""
    if tmax >= 38:
        return " It's going to be very hot, so stay hydrated and avoid the afternoon sun!" + _e("🥵")
    if tmax >= 33:
        return " It'll be quite warm, so drink plenty of water." + _e("💧")
    if tmax <= 15:
        return " It's chilly, so wear something warm." + _e("🧥")
    return " Sounds like pleasant weather!" + _e("😊")


def _now_line(weather):
    cur = weather.get("current")
    if not cur:
        return ""
    return (f" Right now it's {_fmt(cur.get('temperature_2m'))}°C with "
            f"{_fmt(cur.get('relative_humidity_2m'))}% humidity and wind at "
            f"{_fmt(cur.get('wind_speed_10m'))} km/h.")


# ---------------------------------------------------------------
# Rain / umbrella
# ---------------------------------------------------------------
def _rain_single(info, place, weather):
    when = _when(info)
    level = _rain_level(info)
    if info["i"] == 0 and (weather.get("current", {}).get("precipitation") or 0) > 0:
        return f"It is raining now in {place}. Take an umbrella." + _e("☔")
    if level == "high":
        return f"Yes, it will rain {when} in {place}. Take an umbrella." + _e("☔")
    if level == "medium":
        return f"It may rain a little {when} in {place}. Keep an umbrella with you." + _e("🌦️")
    return f"No rain {when} in {place}. You do not need an umbrella." + _e("☀️")


def _rain_days_note(infos):
    wet = [i for i in infos if _rain_level(i) in ("high", "medium")]
    if not wet:
        return "Looks dry, so no umbrella needed!" + _e("☀️")
    days = ", ".join(
        f"{_short(i)} ({i['pop']:.0f}%)" if i["pop"] is not None else _short(i)
        for i in wet)
    if any(_rain_level(i) == "high" for i in wet):
        return f"Rain is likely on {days}. Better carry an umbrella then!" + _e("☔")
    return f"There's a slight chance of rain on {days}. Keep an umbrella handy." + _e("🌦️")


def _rain_multi(infos, place):
    if all(_rain_level(i) == "low" for i in infos):
        return (f"Good news! No rain is expected in {place} over the next "
                f"{len(infos)} days. You can leave the umbrella at home!"
                + _e("☀️"))
    return f"Here's the rain outlook for {place}: " + _rain_days_note(infos)


# ---------------------------------------------------------------
# Temperature
# ---------------------------------------------------------------
def _temp_single(info, place, weather):
    when = _when(info)
    tmax = info["tmax"]
    if info["i"] == 0 and weather.get("current") and weather["current"].get("temperature_2m") is not None:
        base = f"It is {_fmt(weather['current'].get('temperature_2m'))}°C now in {place}."
    else:
        base = f"{_when_cap(info)} in {place}, it will be {_fmt(tmax)}°C."
    if tmax is not None and tmax >= 35:
        return base + " It is very hot. Drink plenty of water." + _e("🥵")
    if tmax is not None and tmax >= 30:
        return base + " It is warm. Drink water." + _e("💧")
    if tmax is not None and tmax <= 16:
        return base + " It is cold. Wear warm clothes." + _e("🧥")
    return base + " Nice weather." + _e("😊")


def _temp_multi(infos, place):
    lines = [f"Here are the temperatures for {place}:"]
    for i in infos:
        lines.append(f"  • {_label(i)}: {_fmt(i['tmin'])}–{_fmt(i['tmax'])}°C")
    hottest = max((i for i in infos if i["tmax"] is not None),
                  key=lambda i: i["tmax"], default=None)
    if hottest:
        lines.append(f"The hottest day will be {_label(hottest)} at "
                     f"{_fmt(hottest['tmax'])}°C.")
    return "\n".join(lines)


# ---------------------------------------------------------------
# Wind
# ---------------------------------------------------------------
def _wind_tip(speed):
    if speed is None:
        return ""
    if speed >= 50:
        return " That's very strong, so please be careful outdoors!" + _e("⚠️")
    if speed >= 30:
        return " It'll be quite windy, so hold onto your hat!" + _e("💨")
    if speed >= 15:
        return " Just a light breeze." + _e("🍃")
    return " It'll be nice and calm." + _e("😌")


def _wind_single(info, place):
    return (f"{_when_cap(info)} in {place}, winds could reach up to "
            f"{_fmt(info['wind'])} km/h.{_wind_tip(info['wind'])}")


def _wind_multi(infos, place):
    lines = [f"Here's the wind outlook for {place}:"]
    for i in infos:
        lines.append(f"  • {_label(i)}: up to {_fmt(i['wind'])} km/h")
    return "\n".join(lines)


# ---------------------------------------------------------------
# Clothing advice
# ---------------------------------------------------------------
def _outfit(tmax):
    if tmax is None:
        return "comfortable clothes"
    if tmax >= 33:
        return "light, breathable cotton clothes, plus a hat or sunglasses"
    if tmax >= 26:
        return "light, comfortable clothes"
    if tmax >= 20:
        return "comfortable clothes with a light jacket for the evening"
    if tmax >= 14:
        return "a jacket or sweater"
    return "warm clothes, like a sweater and a jacket"


def _clothing(infos, place):
    tmax = max((i["tmax"] for i in infos if i["tmax"] is not None), default=None)
    tmin = min((i["tmin"] for i in infos if i["tmin"] is not None), default=None)
    rainy = any(_rain_level(i) in ("high", "medium") for i in infos)

    if len(infos) == 1:
        span = _when(infos[0])
    else:
        span = f"the next {len(infos)} days"

    text = (f"For {span} in {place} ({_fmt(tmin)}–{_fmt(tmax)}°C), "
            f"I'd suggest {_outfit(tmax)}.")
    if rainy:
        text += " And don't forget an umbrella!" + _e("☔")
    else:
        text += " No umbrella needed!" + _e("😎")
    return text


# ---------------------------------------------------------------
# General weather
# ---------------------------------------------------------------
def _general_single(info, place, weather):
    when = _when(info)
    level = _rain_level(info)
    cur = weather.get("current") or {}
    extra = []
    if info["tmin"] is not None and info["tmax"] is not None:
        extra.append(f"Low {_fmt(info['tmin'])}°C / High {_fmt(info['tmax'])}°C")
    if info.get("pop") is not None:
        extra.append(f"Rain {_fmt(info['pop'])}%")
    if info["i"] == 0 and cur.get("relative_humidity_2m") is not None:
        extra.append(f"Humidity {_fmt(cur['relative_humidity_2m'])}%")
    if info["i"] == 0 and cur.get("wind_speed_10m") is not None:
        extra.append(f"Wind {_fmt(cur['wind_speed_10m'])} km/h")
    details = ("\n" + " • ".join(extra)) if extra else ""
    if level == "high":
        return f"It will rain {when} in {place}. Take an umbrella." + _e("☔") + details
    if level == "medium":
        return f"Small chance of rain {when} in {place}. Keep an umbrella with you." + _e("🌦️") + details
    temp = _fmt(cur.get("temperature_2m")) if (info["i"] == 0 and cur.get("temperature_2m") is not None) else _fmt(info["tmax"])
    tmax = info["tmax"]
    if tmax is not None and tmax >= 34:
        return f"Hot weather {when} in {place}, {temp}°C. Drink plenty of water." + _e("🥵") + details
    if tmax is not None and tmax <= 16:
        return f"Cold weather {when} in {place}, {temp}°C. Wear warm clothes." + _e("🧥") + details
    return f"Good weather {when} in {place}, {temp}°C. No rain." + _e("☀️") + details


def _general_multi(infos, place):
    lines = [f"Here's the {len(infos)}-day forecast for {place}:"]
    for i in infos:
        rain = f", rain {i['pop']:.0f}%" if i["pop"] is not None else ""
        lines.append(f"  • {_label(i)}: {i['desc']}, "
                     f"{_fmt(i['tmin'])}–{_fmt(i['tmax'])}°C{rain}")
    lines.append(_rain_days_note(infos))
    return "\n".join(lines)


# ---------------------------------------------------------------
# Humidity
# ---------------------------------------------------------------
def _humidity(infos, place, weather):
    if not any(i["i"] == 0 for i in infos):
        return ("I can only check humidity for right now, so here's the "
                "overview instead:\n" + _general(infos, place, weather))
    h = (weather.get("current") or {}).get("relative_humidity_2m")
    if h is None:
        return f"Sorry, I don't have current humidity data for {place}."
    if h >= 80:
        feel = "damp and sticky"
    elif h >= 60:
        feel = "a bit muggy"
    elif h >= 35:
        feel = "comfortable"
    else:
        feel = "quite dry"
    return (f"Right now the humidity in {place} is {_fmt(h)}%, which feels "
            f"{feel}.")


def _general(infos, place, weather):
    if len(infos) == 1:
        return _general_single(infos[0], place, weather)
    return _general_multi(infos, place)


# ---------------------------------------------------------------
# Main entry: build the reply for a weather question
# ---------------------------------------------------------------
def build_reply(intent, weather, indices, place):
    total = len(weather["daily"]["time"])
    infos = [_info(weather, i) for i in indices if 0 <= i < total]

    if not infos:
        return "Sorry, I don't have a forecast for that day." + _e("😕")

    single = len(infos) == 1

    if intent == "rain":
        return _rain_single(infos[0], place, weather) if single else _rain_multi(infos, place)
    if intent == "temperature":
        return _temp_single(infos[0], place, weather) if single else _temp_multi(infos, place)
    if intent == "wind":
        return _wind_single(infos[0], place) if single else _wind_multi(infos, place)
    if intent == "clothing":
        return _clothing(infos, place)
    if intent == "humidity":
        return _humidity(infos, place, weather)
    return _general(infos, place, weather)


# ---------------------------------------------------------------
# Chat replies (no weather data needed)
# ---------------------------------------------------------------
def greeting_reply():
    return random.choice([
        "Hi there!" + _e("👋") + " I'm your weather buddy. Ask me about the "
        "weather in any city or village!",
        "Hello!" + _e("😊") + " Want to know the weather? Just tell me the "
        "place and the day.",
        "Hey!" + _e("🌤️") + " Ready to check the weather for you. Where "
        "shall we look?",
    ])


def goodbye_reply():
    return random.choice([
        "Goodbye! Stay safe and have a lovely day!" + _e("👋"),
        "Bye for now! Don't forget to check the weather before you go out!" + _e("🌦️"),
        "See you later! Take care!" + _e("😊"),
    ])


def thanks_reply():
    return random.choice([
        "You're welcome!" + _e("😊") + " Ask me anytime.",
        "Happy to help!" + _e("🌈") + " Anything else you'd like to know?",
        "Anytime!" + _e("🙌") + " Stay safe out there.",
    ])


def help_reply():
    return (
        "I'm your friendly weather buddy!" + _e("🌤️") + " You can ask me things like:\n"
        "  • Will it rain today in Tirupati?\n"
        "  • What's the weather tomorrow in Chennai?\n"
        "  • Do I need an umbrella on Friday?\n"
        "  • How hot will it be this weekend?\n"
        "  • What should I wear tomorrow?\n"
        "  • 7 day forecast for Delhi\n"
        "Villages work too. Just add the district, like "
        "'Kothapalli, Chittoor'."
    )


def unknown_reply():
    return ("Please ask a weather-related question — in any language!" + _e("🌤️")
            + " For example: 'Will it rain tomorrow in Tirupati?' or "
            "'What is the temperature in Chennai?'")


def ask_city_reply():
    return "Sure!" + _e("😊") + " Which city or village should I check?"


def not_found_reply(place):
    return (f"I couldn't find '{place}'" + _e("😕") + ". Please check the "
            "spelling, or add the district for villages, like "
            "'Kothapalli, Chittoor'.")


def out_of_range_reply():
    return ("I can only look up to 16 days ahead" + _e("📅") + ". Try a "
            "closer date!")


def past_reply():
    return ("I can only tell you about today and the days ahead, not past "
            "days" + _e("🕰️") + ".")


def error_reply(message):
    return f"Oops, something went wrong" + _e("😕") + f". {message}"


def location_reply(place_full):
    if not place_full:
        return "No city is selected yet. Search a city on the left or tell me a city name."
    parts = [p.strip() for p in str(place_full).split(",") if p.strip()]
    if len(parts) >= 2:
        return f"{parts[0]} is in {', '.join(parts[1:])}."
    return f"The city shown on the dashboard is {parts[0]}."


def confirm_reply(place_full=None):
    if place_full:
        city = str(place_full).split(",")[0].strip() or str(place_full)
        return (f"Yes, that's the live forecast for {city} from Open-Meteo" + _e("🌤️")
                + ". Weather can shift slightly during the day, so check back anytime!")
    return ("Yes, I pull live weather and forecast data from Open-Meteo" + _e("🌤️")
            + ". Ask me about any city to check!")


# ---------------------------------------------------------------
# Telugu and Hindi replies
# The page sends {"lang": "te"} or {"lang": "hi"} with each chat message.
# ---------------------------------------------------------------
def _lang():
    override = _LANG_OVERRIDE.get()
    if override:
        return str(override)[:2].lower()
    try:
        from flask import has_request_context, request
        if has_request_context():
            data = request.get_json(silent=True) or {}
            if isinstance(data, dict):
                return str(data.get("lang", "en"))[:2].lower()
    except ImportError:
        pass
    return "en"


TEXT = {
    "te": {
        "days": ["ఈరోజు", "రేపు", "ఎల్లుండి"],
        "general": "{when} {place}లో: {desc}, ఉష్ణోగ్రత {tmin}°C నుండి {tmax}°C.",
        "temperature": "{when} {place}లో కనిష్ఠ ఉష్ణోగ్రత {tmin}°C, గరిష్ఠ ఉష్ణోగ్రత {tmax}°C.",
        "wind": "{when} {place}లో గాలి వేగం గంటకు {wind} కి.మీ. వరకు ఉండవచ్చు.",
        "clothing": "{when} {place}లో ఉష్ణోగ్రత {tmin}°C నుండి {tmax}°C. {outfit}",
        "humidity": "ప్రస్తుతం {place}లో గాలిలో తేమ {h}% ఉంది ({feel}).",
        "h_feels": ["ఉక్కగా, చెమటలు పట్టేలా ఉంటుంది", "కొంచెం ఉక్కగా ఉంటుంది", "సౌకర్యంగా ఉంటుంది", "గాలి పొడిగా ఉంటుంది"],
        "pop": " వర్షం పడే అవకాశం {pop}%.",
        "umbrella": " గొడుగు తీసుకెళ్ళండి.",
        "hot": "తేలికపాటి కాటన్ బట్టలు వేసుకోండి.",
        "mild": "సౌకర్యవంతమైన బట్టలు వేసుకోండి.",
        "cool": "వెచ్చని బట్టలు వేసుకోండి.",
        "weather": ["ఆకాశం బాగుంటుంది", "మబ్బుగా ఉంటుంది", "పొగమంచు", "వర్షం", "మంచు", "ఉరుములు, వర్షం"],
        "greeting": "నమస్తే! ఏ ఊరి వాతావరణం కావాలో అడగండి.",
        "goodbye": "వెళ్ళొస్తాను! జాగ్రత్తగా ఉండండి.",
        "thanks": "పర్వాలేదు! ఇంకేమైనా అడగండి.",
        "help": "మీ భాషలో అడగండి, ఉదాహరణకు: తిరుపతిలో రేపు వర్షం పడుతుందా?",
        "unknown": "దయచేసి వాతావరణానికి సంబంధించిన ప్రశ్న అడగండి — ఏ భాషలోనైనా అడగవచ్చు! ఉదాహరణకు: తిరుపతిలో రేపు వర్షం పడుతుందా?",
        "ask_city": "ఏ నగరం లేదా ఊరు చూడాలి?",
        "not_found": "'{place}' కనబడలేదు. స్పెల్లింగ్ సరిచూడండి.",
        "out_of_range": "నేను 16 రోజుల వరకు మాత్రమే చూడగలను.",
        "past": "గడిచిన రోజుల వాతావరణం చెప్పలేను.",
        "error": "ఏదో పొరపాటు జరిగింది. {message}",
        "no_day": "ఆ రోజుకు సమాచారం లేదు.",
        "location_info": "డ్యాష్‌బోర్డ్‌లో ఉన్న ఊరు: {place}.",
    },
    "hi": {
        "days": ["आज", "कल", "परसों"],
        "general": "{when} {place} में: {desc}, तापमान {tmin}°C से {tmax}°C.",
        "temperature": "{when} {place} में न्यूनतम तापमान {tmin}°C और अधिकतम {tmax}°C.",
        "wind": "{when} {place} में हवा {wind} किमी प्रति घंटा तक चल सकती है.",
        "clothing": "{when} {place} में तापमान {tmin}°C से {tmax}°C. {outfit}",
        "humidity": "अभी {place} में हवा में नमी {h}% है ({feel}).",
        "h_feels": ["काफी उमस और चिपचिपाहट है", "हल्की उमस है", "मौसम आरामदायक है", "हवा सूखी है"],
        "pop": " बारिश की संभावना {pop}% है.",
        "umbrella": " छाता साथ रखें.",
        "hot": "हल्के सूती कपड़े पहनें.",
        "mild": "आरामदायक कपड़े पहनें.",
        "cool": "गर्म कपड़े पहनें.",
        "weather": ["आसमान साफ़ रहेगा", "बादल छाए रहेंगे", "कोहरा रहेगा", "बारिश होगी", "बर्फ़बारी होगी", "गरज और बिजली के साथ बारिश"],
        "greeting": "नमस्ते! किस जगह का मौसम जानना है?",
        "goodbye": "अलविदा! अपना ध्यान रखें.",
        "thanks": "आपका स्वागत है! और कुछ पूछें.",
        "help": "अपनी भाषा में पूछें, जैसे: तिरुपति में कल बारिश होगी क्या?",
        "unknown": "कृपया मौसम से जुड़ा सवाल पूछें — आप किसी भी भाषा में पूछ सकते हैं! जैसे: तिरुपति में कल बारिश होगी क्या?",
        "ask_city": "किस शहर या गाँव का मौसम देखूँ?",
        "not_found": "'{place}' नहीं मिला. स्पेलिंग जाँचें.",
        "out_of_range": "मैं सिर्फ़ 16 दिन आगे तक देख सकता हूँ.",
        "past": "बीते दिनों का मौसम नहीं बता सकता.",
        "error": "कुछ गड़बड़ हो गई. {message}",
        "no_day": "उस दिन की जानकारी नहीं है.",
        "location_info": "डैशबोर्ड पर दिख रहा शहर {place} है.",
    },
}


def _kind(code):
    if code is None or code <= 1:
        return 0
    if code <= 3:
        return 1
    if code <= 48:
        return 2
    if code >= 95:
        return 5
    if 71 <= code <= 77 or code in (85, 86):
        return 4
    return 3


def _native(t, intent, weather, info, place):
    i = info["i"]
    when = t["days"][i] if i < 3 else f"{info['date']:%d/%m}"
    if intent == "humidity" and i == 0:
        h = (weather.get("current") or {}).get("relative_humidity_2m")
        if h is not None:
            feels = t.get("h_feels") or ["", "", "", ""]
            idx = 0 if h >= 80 else (1 if h >= 60 else (2 if h >= 35 else 3))
            return t["humidity"].format(place=place, h=_fmt(h), feel=feels[idx])
    key = intent if intent in ("temperature", "wind", "clothing") else "general"
    tmax = info["tmax"]
    outfit = t["mild"]
    if tmax is not None and tmax >= 30:
        outfit = t["hot"]
    elif tmax is not None and tmax < 20:
        outfit = t["cool"]
    text = t[key].format(when=when, place=place, outfit=outfit,
                         desc=t["weather"][_kind(info["code"])],
                         tmin=_fmt(info["tmin"]), tmax=_fmt(tmax),
                         wind=_fmt(info["wind"]))
    if intent not in ("temperature", "wind"):
        if _rain_level(info) != "low":
            text += t["umbrella"]
    return text


_english_build_reply = build_reply


def build_reply(intent, weather, indices, place):
    t = TEXT.get(_lang())
    if not t:
        return _english_build_reply(intent, weather, indices, place)
    total = len(weather["daily"]["time"])
    lines = [_native(t, intent, weather, _info(weather, i), place)
             for i in indices if 0 <= i < total]
    return "\n".join(lines) or t["no_day"]


def _translated(key, english):
    def reply(*args):
        t = TEXT.get(_lang())
        if not t:
            return english(*args)
        value = args[0] if args else ""
        return t[key].format(place=value, message=value)
    return reply


greeting_reply = _translated("greeting", greeting_reply)
goodbye_reply = _translated("goodbye", goodbye_reply)
thanks_reply = _translated("thanks", thanks_reply)
help_reply = _translated("help", help_reply)
unknown_reply = _translated("unknown", unknown_reply)
ask_city_reply = _translated("ask_city", ask_city_reply)
not_found_reply = _translated("not_found", not_found_reply)
out_of_range_reply = _translated("out_of_range", out_of_range_reply)
past_reply = _translated("past", past_reply)
error_reply = _translated("error", error_reply)
_english_location_reply = location_reply
_english_confirm_reply = confirm_reply


def location_reply(place_full):
    t = TEXT.get(_lang())
    if not t or "location_info" not in t:
        return _english_location_reply(place_full)
    if not place_full:
        return t["ask_city"]
    return t["location_info"].format(place=place_full)


_CONFIRM_NATIVE = {
    "hi": (
        "हाँ, यह {place} का लाइव मौसम पूर्वानुमान (Open-Meteo) है। मौसम दिन में थोड़ा बदल सकता है!",
        "हाँ, मैं Open-Meteo से लाइव मौसम डेटा लाता हूँ। किसी भी शहर का नाम पूछें!",
    ),
    "ta": (
        "ஆம், இது {place} நகரத்தின் நேரடி வானிலை முன்னறிவிப்பு (Open-Meteo). நாளில் சிறிது மாற்றம் இருக்கலாம்!",
        "ஆம், நான் Open-Meteo-விலிருந்து நேரடி வானிலை தகவலைப் பெறுகிறேன். எந்த ஊரையும் கேளுங்கள்!",
    ),
    "kn": (
        "ಹೌದು, ಇದು {place} ನ ನೇರ ಹವಾಮಾನ ಮುನ್ಸೂಚನೆ (Open-Meteo). ದಿನದಲ್ಲಿ ಸ್ವಲ್ಪ ಬದಲಾಗಬಹುದು!",
        "ಹೌದು, ನಾನು Open-Meteo ನಿಂದ ನೇರ ಹವಾಮಾನ ಮಾಹಿತಿ ಪಡೆಯುತ್ತೇನೆ. ಯಾವುದೇ ಊರನ್ನು ಕೇಳಿ!",
    ),
    "ml": (
        "അതെ, ഇത് {place}-ലെ തത്സമയ കാലാവസ്ഥാ പ്രവചനമാണ് (Open-Meteo). പകലിൽ ചെറിയ മാറ്റങ്ങൾ വരാം!",
        "അതെ, ഞാൻ Open-Meteo-യിൽ നിന്ന് തത്സമയ കാലാവസ്ഥാ വിവരങ്ങളാണ് നൽകുന്നത്. ഏത് സ്ഥലവും ചോദിക്കൂ!",
    ),
}


def confirm_reply(place_full=None):
    code = _lang()
    if code in _CONFIRM_NATIVE:
        with_place, no_place = _CONFIRM_NATIVE[code]
        if place_full:
            city = str(place_full).split(",")[0].strip() or str(place_full)
            return with_place.format(place=city)
        return no_place
    return _english_confirm_reply(place_full)


# Tamil, Kannada and Malayalam
_KEYS = ["general", "temperature", "wind", "clothing", "humidity", "pop", "umbrella",
         "hot", "mild", "cool", "greeting", "goodbye", "thanks", "help", "unknown",
         "ask_city", "not_found", "out_of_range", "past", "error", "no_day", "location_info"]


def _add(code, days, weather, *values):
    TEXT[code] = dict(zip(_KEYS, values), days=days, weather=weather)


_add("ta", ["இன்று", "நாளை", "நாளை மறுநாள்"],
     ["தெளிவான வானம்", "மேகமூட்டம்", "பனிமூட்டம்", "மழை", "பனிப்பொழிவு", "இடியுடன் மழை"],
     "{when} {place}: {desc}, வெப்பநிலை {tmin}°C முதல் {tmax}°C வரை.",
     "{when} {place}: குறைந்தபட்சம் {tmin}°C, அதிகபட்சம் {tmax}°C.",
     "{when} {place}: காற்றின் வேகம் மணிக்கு {wind} கி.மீ. வரை.",
     "{when} {place}: வெப்பநிலை {tmin}°C முதல் {tmax}°C வரை. {outfit}",
     "இப்போது {place} காற்றில் ஈரப்பதம் {h}% உள்ளது.",
     " மழை வாய்ப்பு {pop}%.", " குடை எடுத்துச் செல்லுங்கள்.",
     "லேசான பருத்தி ஆடைகளை அணியுங்கள்.", "வசதியான ஆடைகளை அணியுங்கள்.", "கதகதப்பான ஆடைகளை அணியுங்கள்.",
     "வணக்கம்! எந்த ஊரின் வானிலை வேண்டும்?", "போய் வாருங்கள்!", "பரவாயில்லை!",
     "உங்கள் மொழியில் கேளுங்கள்: திருப்பதியில் நாளை மழை பெய்யுமா?",
     "தயவுசெய்து வானிலை தொடர்பான கேள்வியைக் கேளுங்கள் — எந்த மொழியிலும் கேட்கலாம்! உதாரணம்: திருப்பதியில் நாளை மழை பெய்யுமா?",
     "எந்த ஊரைப் பார்க்க வேண்டும்?", "'{place}' கிடைக்கவில்லை.",
     "16 நாட்கள் வரை மட்டுமே பார்க்க முடியும்.", "கடந்த நாட்களின் வானிலையைச் சொல்ல முடியாது.",
     "ஏதோ பிழை ஏற்பட்டது. {message}", "அந்த நாளுக்கான தகவல் இல்லை.",
     "முகப்பில் உள்ள ஊர் {place}.")

_add("kn", ["ಇಂದು", "ನಾಳೆ", "ನಾಡಿದ್ದು"],
     ["ಶುಭ್ರ ಆಕಾಶ", "ಮೋಡ ಕವಿದ ವಾತಾವರಣ", "ಮಂಜು", "ಮಳೆ", "ಹಿಮಪಾತ", "ಗುಡುಗು ಸಹಿತ ಮಳೆ"],
     "{when} {place}: {desc}, ತಾಪಮಾನ {tmin}°C ರಿಂದ {tmax}°C.",
     "{when} {place}: ಕನಿಷ್ಠ {tmin}°C, ಗರಿಷ್ಠ {tmax}°C.",
     "{when} {place}: ಗಾಳಿಯ ವೇಗ ಗಂಟೆಗೆ {wind} ಕಿ.ಮೀ. ವರೆಗೆ.",
     "{when} {place}: ತಾಪಮಾನ {tmin}°C ರಿಂದ {tmax}°C. {outfit}",
     "ಈಗ {place} ಗಾಳಿಯಲ್ಲಿ ತೇವಾಂಶ {h}% ಇದೆ.",
     " ಮಳೆಯ ಸಾಧ್ಯತೆ {pop}%.", " ಛತ್ರಿ ತೆಗೆದುಕೊಂಡು ಹೋಗಿ.",
     "ತೆಳುವಾದ ಹತ್ತಿ ಬಟ್ಟೆ ಧರಿಸಿ.", "ಆರಾಮದಾಯಕ ಬಟ್ಟೆ ಧರಿಸಿ.", "ಬೆಚ್ಚಗಿನ ಬಟ್ಟೆ ಧರಿಸಿ.",
     "ನಮಸ್ಕಾರ! ಯಾವ ಊರಿನ ಹವಾಮಾನ ಬೇಕು?", "ಹೋಗಿ ಬನ್ನಿ!", "ಪರವಾಗಿಲ್ಲ!",
     "ನಿಮ್ಮ ಭಾಷೆಯಲ್ಲಿ ಕೇಳಿ: ತಿರುಪತಿಯಲ್ಲಿ ನಾಳೆ ಮಳೆ ಬರುತ್ತದೆಯೇ?",
     "ದಯವಿಟ್ಟು ಹವಾಮಾನಕ್ಕೆ ಸಂಬಂಧಿಸಿದ ಪ್ರಶ್ನೆ ಕೇಳಿ — ಯಾವುದೇ ಭಾಷೆಯಲ್ಲಿ ಕೇಳಬಹುದು! ಉದಾಹರಣೆಗೆ: ತಿರುಪತಿಯಲ್ಲಿ ನಾಳೆ ಮಳೆ ಬರುತ್ತದೆಯೇ?",
     "ಯಾವ ಊರನ್ನು ನೋಡಲಿ?", "'{place}' ಸಿಗಲಿಲ್ಲ.",
     "16 ದಿನಗಳವರೆಗೆ ಮಾತ್ರ ನೋಡಬಲ್ಲೆ.", "ಕಳೆದ ದಿನಗಳ ಹವಾಮಾನ ಹೇಳಲಾರೆ.",
     "ಏನೋ ತಪ್ಪಾಗಿದೆ. {message}", "ಆ ದಿನದ ಮಾಹಿತಿ ಇಲ್ಲ.",
     "ಡ್ಯಾಶ್‌ಬೋರ್ಡ್‌ನಲ್ಲಿರುವ ಊರು {place}.")

_add("ml", ["ഇന്ന്", "നാളെ", "മറ്റന്നാൾ"],
     ["തെളിഞ്ഞ ആകാശം", "മേഘാവൃതം", "മൂടൽമഞ്ഞ്", "മഴ", "മഞ്ഞുവീഴ്ച", "ഇടിയോടു കൂടിയ മഴ"],
     "{when} {place}: {desc}, താപനില {tmin}°C മുതൽ {tmax}°C വരെ.",
     "{when} {place}: കുറഞ്ഞ താപനില {tmin}°C, കൂടിയത് {tmax}°C.",
     "{when} {place}: കാറ്റിന്റെ വേഗം മണിക്കൂറിൽ {wind} കി.മീ. വരെ.",
     "{when} {place}: താപനില {tmin}°C മുതൽ {tmax}°C വരെ. {outfit}",
     "ഇപ്പോൾ {place} വായുവിൽ ഈർപ്പം {h}% ആണ്.",
     " മഴയ്ക്ക് സാധ്യത {pop}%.", " കുട കരുതുക.",
     "നേർത്ത പരുത്തി വസ്ത്രങ്ങൾ ധരിക്കുക.", "സുഖപ്രദമായ വസ്ത്രങ്ങൾ ധരിക്കുക.", "ചൂടുള്ള വസ്ത്രങ്ങൾ ധരിക്കുക.",
     "നമസ്കാരം! ഏത് സ്ഥലത്തെ കാലാവസ്ഥയാണ് വേണ്ടത്?", "വീണ്ടും കാണാം!", "സന്തോഷം!",
     "നിങ്ങളുടെ ഭാഷയിൽ ചോദിക്കുക: തിരുപ്പതിയിൽ നാളെ മഴ പെയ്യുമോ?",
     "ദയവായി കാലാവസ്ഥയുമായി ബന്ധപ്പെട്ട ചോദ്യം ചോദിക്കൂ — ഏത് ഭാഷയിലും ചോദിക്കാം! ഉദാഹരണം: തിരുപ്പതിയിൽ നാളെ മഴ പെയ്യുമോ?",
     "ഏത് സ്ഥലം നോക്കണം?", "'{place}' കണ്ടെത്താനായില്ല.",
     "16 ദിവസം വരെ മാത്രമേ നോക്കാനാകൂ.", "കഴിഞ്ഞ ദിവസങ്ങളിലെ കാലാവസ്ഥ പറയാനാകില്ല.",
     "എന്തോ പിഴവ് സംഭവിച്ചു. {message}", "ആ ദിവസത്തെ വിവരം ഇല്ല.",
     "ഡാഷ്ബോർഡിൽ കാണുന്ന സ്ഥലം {place} ആണ്.")
