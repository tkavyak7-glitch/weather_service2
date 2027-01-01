"""Chatbot brain: takes one message, returns a reply string.
No print() / input() here, so the web server (and a terminal, if you
want) can both use it."""

import re

import code_mix
import responses
import responses_te
import telugu
import translator
from nlp_engine import STOP_WORDS, detect_intent, extract_city, extract_city_fallback
from weather_service import (
    TIME_WORDS,
    _build_location,
    request_json,
    get_weather_description,
    WeatherAPIError,
    get_coordinates,
    get_coordinate_candidates,
    get_weather,
    has_weather_or_day_word,
    normalize_text,
    parse_request,
    per_request,
    split_city,
)

WEATHER_INTENTS = {"rain", "clothing", "temperature", "wind", "humidity", "weather"}


def _remove_city_text(text, city):
    if not city:
        return text
    if re.fullmatch(r"[A-Za-z0-9\s,.'-]+", city):
        pattern = r"\b" + re.escape(city) + r"\b"
    else:
        pattern = re.escape(city)
    rest = re.sub(pattern, " ", text, count=1, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", rest).strip()


def _find_city_with_source(user_input, last_city=None, is_te=False):
    """Returns (city, rest_of_sentence, from_fallback)."""
    if is_te:
        city = telugu.extract_city(user_input)
        te_norm = telugu.normalize(user_input)
        if city:
            return city, _remove_city_text(te_norm, city), False
        return last_city, te_norm, False

    rest, city = split_city(user_input)
    if city:
        return city, rest, False

    city = extract_city(user_input)
    if city and re.fullmatch(TIME_WORDS, normalize_text(city)):
        city = None          # "tomorrow" is not a city
    if city:
        return city, _remove_city_text(user_input, city), False

    city = extract_city_fallback(user_input)
    if city and re.fullmatch(TIME_WORDS, normalize_text(city)):
        city = None
    if city:
        return city, _remove_city_text(user_input, city), True

    return last_city, user_input, False


def find_city(user_input, last_city=None):
    """Returns (city, rest_of_sentence)."""
    city, rest, _ = _find_city_with_source(user_input, last_city,
                                           is_te=telugu.is_telugu(user_input))
    return city, rest


def _looks_like_bare_place(user_input, is_te=False):
    """True for inputs like 'Chennai', 'New York', 'Kothapalli, Chittoor'."""
    cleaned = user_input.strip().strip(" .,?!'\"")
    if not cleaned or "?" in user_input:
        return False
    tokens = cleaned.split()
    if not (1 <= len(tokens) <= 4):
        return False
    if is_te:
        return bool(telugu.extract_city(user_input)) and len(tokens) <= 3
    for raw in tokens:
        plain = re.sub(r"'s$", "", raw.strip(".,?!'"), flags=re.IGNORECASE).lower()
        if not plain or not re.fullmatch(r"[a-z][a-z.'-]*", plain):
            return False
        if plain in STOP_WORDS or normalize_text(plain) in STOP_WORDS:
            return False
    return True


def looks_like_weather(user_input, last_city, is_te=False):
    """Short follow-ups such as 'tomorrow' or 'today in tirupati'."""
    if is_te:
        te_norm = telugu.normalize(user_input)
        if not has_weather_or_day_word(te_norm):
            return False
        return bool(telugu.extract_city(user_input) or last_city)
    if not has_weather_or_day_word(user_input):
        return False
    _, city = split_city(user_input)
    return bool(city or extract_city(user_input) or last_city)


def _handle_with_responder(user_input, last_location, resp, is_te, skip_disambig=False):
    last_city = last_location["full_name"] if last_location else None
    nlp_text = telugu.normalize(user_input) if is_te else user_input
    intent = detect_intent(nlp_text)

    # ---- small talk ----
    if intent == "greeting":
        return resp.greeting_reply(), last_location
    if intent == "goodbye":
        return resp.goodbye_reply(), last_location
    if intent == "thanks":
        return resp.thanks_reply(), last_location
    if intent == "help":
        return resp.help_reply(), last_location
    if intent == "ack":
        lang_code = "te" if is_te else (responses._LANG_OVERRIDE.get() or "en")
        if lang_code == "te":
            return "సరే! ఏదైనా నగరం లేదా రోజు వాతావరణం కావాలంటే అడగండి.", last_location
        msg = "Okay! Ask me anytime if you want to check the weather."
        return (translator.from_english(msg, lang_code) if lang_code != "en" else msg), last_location
    if intent == "confirm":
        place_full = last_location.get("full_name") if last_location else None
        return resp.confirm_reply(place_full), last_location
    if intent == "location_info":
        # If the user asked about a specific place ("where is Kothakota?"), look it up;
        # otherwise tell them where the dashboard's current city is.
        asked_city = None
        if not is_te:
            m_where = re.search(r"\bwhere\s+is\s+([A-Za-z][A-Za-z\s,.'-]{1,40}?)\s*[?!.]*$", nlp_text.strip(), flags=re.IGNORECASE)
            if m_where:
                candidate = m_where.group(1).strip()
                noise = {"it", "this", "that", "here", "there", "city", "the city", "this city",
                         "that city", "my city", "one city", "dashboard", "dashbord", "place",
                         "location", "my location", "my place", "my village", "my town",
                         "the place", "this place", "that place", "the location", "screen", "left"}
                if candidate.lower() not in noise:
                    asked_city = candidate
        target_loc = last_location
        if asked_city:
            try:
                found = get_coordinates(asked_city)
                if found:
                    target_loc = found
                elif not last_location:
                    return resp.not_found_reply(asked_city), last_location
            except WeatherAPIError:
                pass
        place_full = target_loc.get("full_name") if target_loc else None
        return resp.location_reply(place_full), (target_loc or last_location)

    # ---- weather ----
    bare_place = False
    if intent not in WEATHER_INTENTS:
        if looks_like_weather(user_input, last_city, is_te=is_te):
            intent = "weather"
        elif _looks_like_bare_place(user_input, is_te=is_te):
            intent = "weather"
            bare_place = True
        else:
            # Ask for clarification on vague/unclear conversational inputs instead of rejecting outright
            low = nlp_text.lower()
            vague_cue = bool(re.search(r"\?|\b(?:there|outside|here|more|details?|about|check|tell|kya|ela|hege|eppadi)\b", low))
            if vague_cue:
                lang_code = "te" if is_te else (responses._LANG_OVERRIDE.get() or "en")
                if last_location:
                    place_short = (last_location.get("name") or last_location.get("full_name", "")).split(",")[0].strip()
                    if lang_code == "te":
                        return f"{place_short} కోసం మీరు ఏ సమాచారం తెలుసుకోవాలనుకుంటున్నారు — ఉష్ణోగ్రత, వర్షం, తేమ, లేదా గాలి?", last_location
                    msg = f"What would you like to know about the weather in {place_short} — temperature, rain, humidity, or wind?"
                    return (translator.from_english(msg, lang_code) if lang_code != "en" else msg), last_location
                if lang_code == "te":
                    return "దయచేసి నగరం లేదా గ్రామం పేరు మరియు మీరు తెలుసుకోవాలనుకునే వాతావరణ వివరాలు (వర్షం, ఉష్ణోగ్రత, తేమ) చెప్పండి.", last_location
                msg = "Could you clarify which city or village and what weather detail you want (temperature, rain, humidity, or wind)?"
                return (translator.from_english(msg, lang_code) if lang_code != "en" else msg), last_location
            return resp.unknown_reply(), last_location

    if bare_place:
        city = telugu.extract_city(user_input) if is_te else user_input.strip().strip(" .,?!")
        rest, from_fallback = "", True
    else:
        city, rest, from_fallback = _find_city_with_source(
            user_input, last_city, is_te=is_te
        )

    if not city:
        return resp.ask_city_reply(), last_location

    try:
        if last_location and (skip_disambig or city == last_city):
            location = last_location          # follow-up or user picked from choices
        else:
            if not skip_disambig and "," not in city:
                candidates = get_coordinate_candidates(city)
                if len(candidates) >= 2:
                    per_request.choices = candidates
                    msg = (f"'{city}' పేరుతో చాలా గ్రామాలు ఉన్నాయి — మీరు ఏది అడుగుతున్నారు?"
                           if is_te else f"Multiple places match '{city}'. Which one do you mean?")
                    return msg, last_location
            location = get_coordinates(city)
        if not location:
            if bare_place:
                return resp.unknown_reply(), last_location
            if from_fallback:
                # Fallback word wasn't a real city (e.g. "will it rain badly"):
                # reuse the saved location or ask which city.
                if last_location:
                    location = last_location
                    rest = nlp_text
                else:
                    return resp.ask_city_reply(), last_location
            else:
                return resp.not_found_reply(city), last_location
        weather = get_weather(location["latitude"], location["longitude"])
    except WeatherAPIError as error:
        return resp.error_reply(str(error)), last_location

    # Use just the short city/village name so spoken replies stay simple and natural
    place = (location.get("name") or location.get("full_name", "")).split(",")[0].strip() or location.get("full_name", "")
    request = parse_request(rest, weather)

    if request == "OUT":
        return resp.out_of_range_reply(), location
    if request == "PAST":
        return resp.past_reply(), location
    if request is None:
        request = [0]        # no day mentioned -> today

    reply = resp.build_reply(intent, weather, request, place)
    return reply, location


def _resolve_requested_lang(lang):
    effective_lang = translator.normalize_lang_code(lang)
    if effective_lang is None:
        try:
            from flask import has_request_context, request as flask_request
            if has_request_context():
                data = flask_request.get_json(silent=True) or {}
                if isinstance(data, dict) and data.get("lang"):
                    effective_lang = translator.normalize_lang_code(data["lang"])
        except ImportError:
            pass
    return effective_lang


def handle_message_with_lang(user_input, last_location=None, lang=None, skip_disambig=False):
    """Returns (reply_text, location_to_remember, lang_code, speech_lang).

    Supports English, native Telugu/Hindi/Tamil/Kannada/Malayalam replies, and
    automatic translation for any other spoken or typed language.
    """
    user_input = (user_input or "").strip()
    is_te = telugu.is_telugu(user_input)
    effective_lang = _resolve_requested_lang(lang)

    if is_te:
        detected_lang = "te"
    else:
        detected_lang = translator.detect_language(user_input, effective_lang)

    speech_lang = translator.speech_lang_tag(detected_lang)

    # 1) Telugu script input -> existing fast native Telugu parser + responder
    if is_te:
        reply, location = _handle_with_responder(user_input, last_location, responses_te, is_te=True, skip_disambig=skip_disambig)
        return reply, location, detected_lang, speech_lang

    # 1b) Romanized mixed-language input (Tenglish, Hinglish, Tanglish, Kanglish, Manglish)
    #     -> fast offline keyword + "<city> lo/mein/la/nalli/il" normalization!
    cm_lang = code_mix.detect_codemix(user_input)
    if cm_lang:
        reply_lang = cm_lang if (not effective_lang or effective_lang == "en") else effective_lang
        nlp_input = code_mix.normalize_codemix(user_input, cm_lang)
        speech_lang = translator.speech_lang_tag(reply_lang)
        if reply_lang == "te":
            reply, location = _handle_with_responder(nlp_input, last_location, responses_te, is_te=False, skip_disambig=skip_disambig)
            return reply, location, reply_lang, speech_lang
        if reply_lang in responses.TEXT:
            token = responses.set_lang_override(reply_lang)
            try:
                reply, location = _handle_with_responder(nlp_input, last_location, responses, is_te=False, skip_disambig=skip_disambig)
            finally:
                responses.reset_lang_override(token)
            return reply, location, reply_lang, speech_lang
        token = responses.set_lang_override("en")
        try:
            english_reply, location = _handle_with_responder(nlp_input, last_location, responses, is_te=False, skip_disambig=skip_disambig)
        finally:
            responses.reset_lang_override(token)
        if reply_lang == "en":
            return english_reply, location, "en", translator.speech_lang_tag("en")
        return translator.from_english(english_reply, reply_lang), location, reply_lang, speech_lang

    # 2) English input and English reply (also fix common city typos like "chittor" -> "Chittoor")
    if detected_lang == "en":
        en_input = code_mix.normalize_codemix(user_input, "en")
        token = responses.set_lang_override("en")
        try:
            reply, location = _handle_with_responder(en_input, last_location, responses, is_te=False, skip_disambig=skip_disambig)
        finally:
            responses.reset_lang_override(token)
        return reply, location, "en", translator.speech_lang_tag("en")

    # 3) Any other language: translate query -> English so NLP/intent/city/date parsing works
    nlp_input = translator.to_english(user_input, detected_lang)

    # Use native template when available (te, hi, ta, kn, ml); otherwise translate English reply
    if detected_lang == "te":
        reply, location = _handle_with_responder(nlp_input, last_location, responses_te, is_te=False, skip_disambig=skip_disambig)
        return reply, location, detected_lang, speech_lang

    if detected_lang in responses.TEXT:
        token = responses.set_lang_override(detected_lang)
        try:
            reply, location = _handle_with_responder(nlp_input, last_location, responses, is_te=False, skip_disambig=skip_disambig)
        finally:
            responses.reset_lang_override(token)
        return reply, location, detected_lang, speech_lang

    token = responses.set_lang_override("en")
    try:
        english_reply, location = _handle_with_responder(nlp_input, last_location, responses, is_te=False, skip_disambig=skip_disambig)
    finally:
        responses.reset_lang_override(token)

    reply = translator.from_english(english_reply, detected_lang)
    return reply, location, detected_lang, speech_lang


def handle_message(user_input, last_location=None, lang=None):
    """Returns (reply_text, location_to_remember).
    last_location is the dict from get_coordinates() (name, latitude,
    longitude, full_name) or None; it is reused for follow-ups."""
    reply, location, _, _ = handle_message_with_lang(user_input, last_location, lang=lang)
    return reply, location


def _place_from_coordinates(lat, lon):
    """Turn GPS coordinates into a readable place name (OpenStreetMap)."""
    try:
        data = request_json(
            "https://nominatim.openstreetmap.org/reverse",
            {"lat": lat, "lon": lon, "format": "jsonv2", "zoom": 14, "addressdetails": 1},
            headers={"User-Agent": "weather-chatbot-internship/1.0"},
        )
        addr = data.get("address", {}) if isinstance(data, dict) else {}
        # nearest small place first (village), then bigger ones
        name = (addr.get("village") or addr.get("hamlet") or addr.get("suburb")
                or addr.get("town") or addr.get("city") or addr.get("municipality")
                or addr.get("county") or addr.get("state_district") or "Your location")
        district = addr.get("state_district") or addr.get("county")
        pieces = [name, district, addr.get("state"), addr.get("country")]
        full_name = ", ".join(dict.fromkeys(x for x in pieces if x))
    except WeatherAPIError:
        name = full_name = "Your location"
    return _build_location(name, lat, lon, full_name)


def dashboard_data(location, weather):
    """Everything the dashboard panel needs, as plain JSON-friendly data."""
    cur = weather.get("current") or {}
    daily = weather.get("daily") or {}
    times = daily.get("time") or []

    def get(key, i):
        values = daily.get(key) or []
        return values[i] if i < len(values) else None

    def day(i):
        code = get("weather_code", i)
        return {
            "date": times[i],
            "code": code,
            "desc": get_weather_description(code) if code is not None else "Unknown weather condition",
            "tmax": get("temperature_2m_max", i),
            "tmin": get("temperature_2m_min", i),
            "pop": get("precipitation_probability_max", i),
        }

    days = [day(i) for i in range(min(7, len(times)))]
    today = days[0] if days else {}
    cur_code = cur.get("weather_code")
    return {
        "place": location.get("full_name", location["name"]),
        "latitude": location["latitude"],
        "longitude": location["longitude"],
        "time": cur.get("time"),                 # the place's own local time
        "utc_offset_seconds": weather.get("utc_offset_seconds"),
        "temp": cur.get("temperature_2m"),
        "humidity": cur.get("relative_humidity_2m"),
        "wind": cur.get("wind_speed_10m"),
        "code": cur_code,
        "desc": get_weather_description(cur_code) if cur_code is not None else "Unknown weather condition",
        "high": today.get("tmax"),
        "low": today.get("tmin"),
        "rain_chance": today.get("pop"),
        "daily": days,
    }
