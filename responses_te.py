"""Telugu replies for the weather chatbot (same functions as responses.py)."""

import random

from responses import RAIN_CODES, _e, _fmt, _info, _rain_level

WEEKDAYS = ["సోమవారం", "మంగళవారం", "బుధవారం", "గురువారం", "శుక్రవారం", "శనివారం", "ఆదివారం"]

DESC = {
    0: "నిర్మలమైన ఆకాశం", 1: "ఎక్కువగా ఎండ", 2: "కొంత మేఘావృతం", 3: "పూర్తిగా మేఘావృతం",
    45: "పొగమంచు", 48: "పొగమంచు", 51: "తేలికపాటి జల్లులు", 53: "జల్లులు",
    55: "ఎక్కువ జల్లులు", 56: "చల్లని జల్లులు", 57: "చల్లని జల్లులు",
    61: "తేలికపాటి వర్షం", 63: "మోస్తరు వర్షం", 65: "భారీ వర్షం",
    66: "గడ్డకట్టే వర్షం", 67: "గడ్డకట్టే వర్షం", 71: "తేలికపాటి మంచు", 73: "మంచు",
    75: "భారీ మంచు", 77: "మంచు రేణువులు", 80: "తేలికపాటి వర్షపు జల్లులు",
    81: "వర్షపు జల్లులు", 82: "భారీ వర్షపు జల్లులు", 85: "మంచు జల్లులు",
    86: "భారీ మంచు జల్లులు", 95: "ఉరుములతో వర్షం", 96: "ఉరుములు, వడగండ్లతో వర్షం",
    99: "ఉరుములు, భారీ వడగండ్లతో వర్షం",
}


def _desc(info):
    return DESC.get(info["code"], "తెలియని వాతావరణం")


def _dm(info):
    return f"{info['date']:%d/%m}"


def _when(info):
    names = {0: "ఈ రోజు", 1: "రేపు", 2: "ఎల్లుండి"}
    if info["i"] in names:
        return names[info["i"]]
    return f"{WEEKDAYS[info['date'].weekday()]} ({_dm(info)})"


def _label(info):
    if info["i"] == 0:
        return f"ఈ రోజు ({_dm(info)})"
    if info["i"] == 1:
        return f"రేపు ({_dm(info)})"
    return f"{WEEKDAYS[info['date'].weekday()]} {_dm(info)}"


def _short(info):
    return f"{WEEKDAYS[info['date'].weekday()]} ({_dm(info)})"


def _chance(info, only=False):
    if info["pop"] is None:
        return ""
    return f" (కేవలం {info['pop']:.0f}%)" if only else f" ({info['pop']:.0f}% అవకాశం)"


def _heat_tip(tmax):
    if tmax is None:
        return ""
    if tmax >= 38:
        return " చాలా వేడిగా ఉంటుంది. నీళ్లు ఎక్కువగా తాగండి, మధ్యాహ్నం ఎండలో తిరగకండి!" + _e("🥵")
    if tmax >= 33:
        return " కొంచెం వేడిగా ఉంటుంది, నీళ్లు బాగా తాగండి." + _e("💧")
    if tmax <= 15:
        return " చలిగా ఉంటుంది, వెచ్చని బట్టలు వేసుకోండి." + _e("🧥")
    return " వాతావరణం బాగుంటుంది!" + _e("😊")


def _now_line(weather):
    cur = weather.get("current")
    if not cur:
        return ""
    return (f" ప్రస్తుతం {_fmt(cur.get('temperature_2m'))}°C ఉంది, గాలిలో తేమ "
            f"{_fmt(cur.get('relative_humidity_2m'))}%, గాలి వేగం గంటకు "
            f"{_fmt(cur.get('wind_speed_10m'))} కి.మీ.")


# ---------------- rain ----------------
def _rain_single(info, place, weather):
    when, level = _when(info), _rain_level(info)
    if info["i"] == 0 and (weather.get("current", {}).get("precipitation") or 0) > 0:
        return f"{place}లో ఇప్పుడే వర్షం పడుతోంది. గొడుగు తీసుకెళ్లండి." + _e("☔")
    if level == "high":
        return f"{place}లో {when} వర్షం పడుతుంది. గొడుగు తీసుకెళ్లండి." + _e("☔")
    if level == "medium":
        return f"{place}లో {when} కొంచెం వర్షం పడవచ్చు. గొడుగు తీసుకెళ్లడం మంచిది." + _e("🌦️")
    return f"{place}లో {when} వర్షం పడదు. గొడుగు అవసరం లేదు." + _e("☀️")


def _rain_days_note(infos):
    wet = [i for i in infos if _rain_level(i) in ("high", "medium")]
    if not wet:
        return "వర్షం లేదు, గొడుగు అవసరం లేదు!" + _e("☀️")
    days = ", ".join(f"{_short(i)} {i['pop']:.0f}%" if i["pop"] is not None else _short(i)
                     for i in wet)
    if any(_rain_level(i) == "high" for i in wet):
        return f"{days} రోజుల్లో వర్షం పడే అవకాశం ఎక్కువ. గొడుగు తీసుకెళ్లండి!" + _e("☔")
    return f"{days} రోజుల్లో కొద్దిగా వర్షం పడవచ్చు. గొడుగు దగ్గర ఉంచుకోండి." + _e("🌦️")


def _rain_multi(infos, place):
    if all(_rain_level(i) == "low" for i in infos):
        return (f"శుభవార్త! {place} — రాబోయే {len(infos)} రోజుల్లో వర్షం పడే అవకాశం "
                f"లేదు. గొడుగు అవసరం లేదు!" + _e("☀️"))
    return f"{place} — వర్ష సూచన: " + _rain_days_note(infos)


# ---------------- temperature ----------------
def _temp_single(info, place, weather):
    when = _when(info)
    tmax = info["tmax"]
    if info["i"] == 0 and weather.get("current") and weather["current"].get("temperature_2m") is not None:
        cur_t = _fmt(weather["current"].get("temperature_2m"))
        base = f"{place}లో ఇప్పుడు {cur_t}°C ఉంది."
    else:
        base = f"{place}లో {when} {_fmt(tmax)}°C ఉంటుంది."
    if tmax is not None and tmax >= 35:
        return base + " చాలా ఎండగా ఉంటుంది. నీళ్లు ఎక్కువగా తాగండి." + _e("🥵")
    if tmax is not None and tmax >= 30:
        return base + " కొంచెం వేడిగా ఉంటుంది. నీళ్లు తాగండి." + _e("💧")
    if tmax is not None and tmax <= 16:
        return base + " చలిగా ఉంటుంది. వెచ్చని బట్టలు వేసుకోండి." + _e("🧥")
    return base + " వాతావరణం బాగుంటుంది." + _e("😊")


def _temp_multi(infos, place):
    lines = [f"{place} — ఉష్ణోగ్రతలు:"]
    for i in infos:
        lines.append(f"  • {_label(i)}: {_fmt(i['tmin'])}–{_fmt(i['tmax'])}°C")
    hottest = max((i for i in infos if i["tmax"] is not None),
                  key=lambda i: i["tmax"], default=None)
    if hottest:
        lines.append(f"అన్నిటికంటే వేడి రోజు {_label(hottest)}, {_fmt(hottest['tmax'])}°C.")
    return "\n".join(lines)


# ---------------- wind ----------------
def _wind_tip(speed):
    if speed is None:
        return ""
    if speed >= 50:
        return " చాలా బలమైన గాలి, బయట జాగ్రత్తగా ఉండండి!" + _e("⚠️")
    if speed >= 30:
        return " గాలి బాగా వీస్తుంది." + _e("💨")
    if speed >= 15:
        return " తేలికపాటి గాలి." + _e("🍃")
    return " గాలి ప్రశాంతంగా ఉంటుంది." + _e("😌")


def _wind_single(info, place):
    speed = info["wind"]
    when = _when(info)
    if speed is not None and speed >= 45:
        return f"{place}లో {when} గాలి చాలా ఎక్కువగా వీస్తుంది. బయట జాగ్రత్తగా ఉండండి." + _e("⚠️")
    if speed is not None and speed >= 25:
        return f"{place}లో {when} గాలి బాగా వీస్తుంది." + _e("💨")
    return f"{place}లో {when} గాలి మామూలుగా ఉంటుంది." + _e("😌")


def _wind_multi(infos, place):
    lines = [f"{place} — గాలి వేగం:"]
    for i in infos:
        lines.append(f"  • {_label(i)}: గంటకు {_fmt(i['wind'])} కి.మీ. వరకు")
    return "\n".join(lines)


# ---------------- clothing ----------------
def _outfit(tmax):
    if tmax is None:
        return "సౌకర్యవంతమైన బట్టలు"
    if tmax >= 33:
        return "పలుచని కాటన్ బట్టలు, టోపీ లేదా కళ్లద్దాలు"
    if tmax >= 26:
        return "పలుచని, సౌకర్యవంతమైన బట్టలు"
    if tmax >= 20:
        return "సౌకర్యవంతమైన బట్టలు, సాయంత్రానికి తేలికపాటి జాకెట్"
    if tmax >= 14:
        return "జాకెట్ లేదా స్వెటర్"
    return "స్వెటర్, జాకెట్ వంటి వెచ్చని బట్టలు"


def _clothing(infos, place):
    tmax = max((i["tmax"] for i in infos if i["tmax"] is not None), default=None)
    rainy = any(_rain_level(i) in ("high", "medium") for i in infos)
    span = _when(infos[0]) if len(infos) == 1 else f"రాబోయే {len(infos)} రోజులు"
    text = f"{span} {place}లో {_outfit(tmax)} వేసుకోండి."
    text += (" గొడుగు కూడా తీసుకెళ్లండి." + _e("☔")) if rainy else (" గొడుగు అవసరం లేదు." + _e("😎"))
    return text


# ---------------- general ----------------
def _general_single(info, place, weather):
    when = _when(info)
    level = _rain_level(info)
    cur = weather.get("current") or {}
    extra = []
    if info["tmin"] is not None and info["tmax"] is not None:
        extra.append(f"ఉష్ణోగ్రత {_fmt(info['tmin'])}°C నుండి {_fmt(info['tmax'])}°C")
    if info.get("pop") is not None:
        extra.append(f"వర్షం అవకాశం {_fmt(info['pop'])}%")
    if info["i"] == 0 and cur.get("relative_humidity_2m") is not None:
        extra.append(f"తేమ {_fmt(cur['relative_humidity_2m'])}%")
    if info["i"] == 0 and cur.get("wind_speed_10m") is not None:
        extra.append(f"గాలి {_fmt(cur['wind_speed_10m'])} కి.మీ/గం")
    details = (". " + ", ".join(extra) + ".") if extra else ""
    if level == "high":
        return f"{place}లో {when} వర్షం పడుతుంది. గొడుగు తీసుకెళ్లండి{details}" + _e("☔")
    if level == "medium":
        return f"{place}లో {when} కొంచెం వర్షం పడవచ్చు. గొడుగు దగ్గర ఉంచుకోండి{details}" + _e("🌦️")
    temp = _fmt(cur.get("temperature_2m")) if (info["i"] == 0 and cur.get("temperature_2m") is not None) else _fmt(info["tmax"])
    tmax = info["tmax"]
    if tmax is not None and tmax >= 34:
        return f"{place}లో {when} ఎండ ఎక్కువగా ఉంటుంది, {temp}°C. నీళ్లు ఎక్కువగా తాగండి{details}" + _e("🥵")
    if tmax is not None and tmax <= 16:
        return f"{place}లో {when} చలిగా ఉంటుంది, {temp}°C. వెచ్చని బట్టలు వేసుకోండి{details}" + _e("🧥")
    return f"{place}లో {when} వాతావరణం బాగుంది, {temp}°C. వర్షం పడదు{details}" + _e("☀️")


def _general_multi(infos, place):
    wet = [WEEKDAYS[i["date"].weekday()] for i in infos if _rain_level(i) in ("high", "medium")]
    if not wet:
        return f"{place}లో రాబోయే {len(infos)} రోజులు వర్షం పడదు. వాతావరణం బాగుంటుంది." + _e("☀️")
    return f"{place}లో {', '.join(wet[:3])} వర్షం పడవచ్చు. గొడుగు తీసుకెళ్లండి." + _e("☔")


def _general(infos, place, weather):
    if len(infos) == 1:
        return _general_single(infos[0], place, weather)
    return _general_multi(infos, place)


def _humidity(infos, place, weather):
    if not any(i["i"] == 0 for i in infos):
        return _general(infos, place, weather)
    h = (weather.get("current") or {}).get("relative_humidity_2m")
    if h is None:
        return f"{place}లో ఇప్పుడు గాలిలో తేమ వివరాలు లేవు."
    if h >= 75:
        return f"{place}లో ఇప్పుడు ఉక్కగా, తేమగా ఉంది."
    if h <= 35:
        return f"{place}లో ఇప్పుడు గాలి పొడిగా ఉంది."
    return f"{place}లో ఇప్పుడు వాతావరణం సౌకర్యంగా ఉంది."


def build_reply(intent, weather, indices, place):
    total = len(weather["daily"]["time"])
    infos = [_info(weather, i) for i in indices if 0 <= i < total]
    if not infos:
        return "క్షమించండి, ఆ రోజు వాతావరణ వివరాలు నా దగ్గర లేవు." + _e("😕")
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


# ---------------- chat replies ----------------
def greeting_reply():
    return random.choice([
        "నమస్కారం!" + _e("👋") + " నేను మీ వాతావరణ సహాయకుడిని. ఏ నగరం లేదా ఊరి వాతావరణం కావాలో అడగండి!",
        "హలో!" + _e("😊") + " వాతావరణం తెలుసుకోవాలా? ఊరి పేరు, రోజు చెప్పండి.",
    ])


def goodbye_reply():
    return random.choice([
        "వీడ్కోలు! జాగ్రత్తగా ఉండండి, మంచి రోజు గడపండి!" + _e("👋"),
        "మళ్లీ కలుద్దాం! బయటకు వెళ్లే ముందు వాతావరణం చూడండి!" + _e("🌦️"),
    ])


def thanks_reply():
    return random.choice([
        "పర్వాలేదు!" + _e("😊") + " ఎప్పుడైనా అడగండి.",
        "సంతోషం!" + _e("🌈") + " ఇంకేమైనా తెలుసుకోవాలా?",
    ])


def help_reply():
    return (
        "నేను మీ వాతావరణ సహాయకుడిని!" + _e("🌤️") + " ఇలా అడగండి:\n"
        "  • తిరుపతిలో ఈ రోజు వర్షం పడుతుందా?\n"
        "  • రేపు చెన్నైలో వాతావరణం ఎలా ఉంటుంది?\n"
        "  • శుక్రవారం గొడుగు కావాలా?\n"
        "  • ఈ వారాంతం ఎంత వేడిగా ఉంటుంది?\n"
        "  • రేపు ఏం బట్టలు వేసుకోవాలి?\n"
        "  • ఢిల్లీలో 7 రోజుల వాతావరణం\n"
        "చిన్న ఊర్ల కోసం జిల్లా కూడా రాయండి, ఉదా: 'Kothakota, Chittoor'."
    )


def unknown_reply():
    return ("దయచేసి వాతావరణానికి సంబంధించిన ప్రశ్న అడగండి" + _e("🌤️")
            + " — మీరు ఏ భాషలోనైనా అడగవచ్చు! ఉదాహరణకు: "
            "'రేపు తిరుపతిలో వర్షం పడుతుందా?'")


def ask_city_reply():
    return "తప్పకుండా!" + _e("😊") + " ఏ నగరం లేదా ఊరి వాతావరణం చూడాలి?"


def not_found_reply(place):
    return (f"'{place}' ఊరు దొరకలేదు" + _e("😕") + ". స్పెల్లింగ్ చూడండి, లేదా ఊరి పేరుతో "
            "పాటు జిల్లా కూడా రాయండి, ఉదా: 'Kothakota, Chittoor'.")


def out_of_range_reply():
    return "నేను 16 రోజుల వరకు మాత్రమే చెప్పగలను" + _e("📅") + ". దగ్గరి తేదీ అడగండి!"


def past_reply():
    return "నేను ఈ రోజు, రాబోయే రోజుల వాతావరణం మాత్రమే చెప్పగలను, గడిచిన రోజులది కాదు" + _e("🕰️") + "."


def error_reply(message):
    return "క్షమించండి, ఏదో తప్పు జరిగింది" + _e("😕") + f". {message}"


def location_reply(place_full):
    if not place_full:
        return "ఇంకా ఏ ఊరు ఎంపిక కాలేదు. ఊరి పేరు చెప్పండి."
    parts = [p.strip() for p in str(place_full).split(",") if p.strip()]
    if len(parts) >= 2:
        return f"{parts[0]} — {', '.join(parts[1:])}లో ఉంది."
    return f"డ్యాష్‌బోర్డ్‌లో ఉన్న ఊరు {parts[0]}."


def confirm_reply(place_full=None):
    if place_full:
        city = str(place_full).split(",")[0].strip() or str(place_full)
        return (f"అవును, ఇది {city} యొక్క లైవ్ వాతావరణ సమాచారం (Open-Meteo)" + _e("🌤️")
                + ". రోజులో వాతావరణం కొంచెం మారవచ్చు!")
    return ("అవును, నేను Open-Meteo నుండి లైవ్ వాతావరణ సమాచారం చూపిస్తాను" + _e("🌤️")
            + ". ఏ ఊరి వివరాలు కావాలో అడగండి!")
