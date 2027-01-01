"""Web server for the weather dashboard and chatbot in templates/index.html."""
from concurrent.futures import ThreadPoolExecutor, as_completed
import io
import math
import os
import re
import uuid
import wave
from array import array
from pathlib import Path

import requests
from flask import Flask, Response, jsonify, request, send_from_directory, session

import database
from chatbot import _place_from_coordinates, dashboard_data, handle_message_with_lang
from weather_service import (WeatherAPIError, _build_location, get_coordinates, get_weather,
                             per_request, place_key)

try:
    import speech_recognition as sr
except ImportError:  # pragma: no cover
    sr = None

try:
    from gtts import gTTS
except ImportError:  # pragma: no cover
    gTTS = None

_EMOJI_RE = re.compile(r"[\U0001F300-\U0001FAFF\U00002600-\U000027BF\uFE0F]")
_GTTS_MAP = {"zh": "zh-CN", "he": "iw", "nb": "no", "fil": "tl"}

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "weather-chatbot-local")
TEMPLATES = Path(__file__).resolve().parent / "templates"
database.init_db()


def _session_id():
    sid = session.get("sid")
    if not sid:
        sid = uuid.uuid4().hex
        session["sid"] = sid
    return sid


def _json_body():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def _saved_location(data):
    """Prefer the previously mentioned chat city; fall back to the dashboard city."""
    loc = session.get("location")
    if not isinstance(loc, dict):
        loc = data.get("location")
    if not isinstance(loc, dict):
        return None
    try:
        lat = float(loc["latitude"])
        lon = float(loc["longitude"])
    except (KeyError, TypeError, ValueError):
        return None
    full_name = str(loc.get("full_name") or loc.get("name") or "").strip()
    if not full_name:
        return None
    name = str(loc.get("name") or full_name.split(",")[0]).strip() or full_name
    return _build_location(name, lat, lon, full_name)


def _remember(location):
    if location:
        session["location"] = location
    else:
        session.pop("location", None)


@app.route("/")
def home():
    return send_from_directory(TEMPLATES, "index.html")


@app.post("/api/chat")
def api_chat():
    data = _json_body()
    message = str(data.get("message", "")).strip()
    if not message:
        return jsonify(reply="Type a weather question to get started.", lang="en", speech_lang="en-IN")
    lang = str(data.get("lang", "")).strip() or None
    per_request.missed, per_request.supplied, per_request.choices = None, {}, None
    for item in (data.get("weather") or [])[:3]:
        try:
            per_request.supplied[place_key(item["lat"], item["lon"])] = dict(item["data"])
        except (KeyError, TypeError, ValueError):
            pass
    selected_loc = data.get("selected_location")
    if isinstance(selected_loc, dict):
        try:
            full_name = str(selected_loc["full_name"]).strip()
            selected_loc = _build_location(
                str(selected_loc.get("name") or full_name.split(",")[0]).strip(),
                float(selected_loc["latitude"]),
                float(selected_loc["longitude"]),
                full_name,
            )
        except (KeyError, TypeError, ValueError):
            selected_loc = None
    else:
        selected_loc = None
    reply, location, reply_lang, speech_lang = handle_message_with_lang(
        message, selected_loc or _saved_location(data), lang=lang, skip_disambig=bool(selected_loc)
    )
    if per_request.missed:           # ask the browser to download the weather, then retry
        return jsonify(need=per_request.missed)
    if getattr(per_request, "choices", None):
        return jsonify(reply=reply, location=location, lang=reply_lang,
                       speech_lang=speech_lang, choices=per_request.choices,
                       original_message=message)
    _remember(location)
    try:
        city_name = (location.get("full_name") or location.get("name")) if isinstance(location, dict) else None
        database.save_chat(message, reply, lang=reply_lang, city=city_name, session_id=_session_id())
    except Exception:
        pass
    return jsonify(reply=reply, location=location, lang=reply_lang, speech_lang=speech_lang)


@app.get("/api/history")
def api_history():
    try:
        history = database.get_history(session_id=_session_id(), limit=50)
    except Exception:
        history = []
    return jsonify(history=history)


@app.post("/api/reset")
def api_reset():
    session.pop("location", None)
    session["sid"] = uuid.uuid4().hex
    return jsonify(ok=True)


_AUTO_STT_LANGS = (
    "en-IN", "te-IN", "hi-IN", "ta-IN", "kn-IN", "ml-IN",
    "bn-IN", "mr-IN", "gu-IN", "pa-IN", "ur-PK",
    "es-ES", "fr-FR", "de-DE", "pt-BR", "it-IT",
    "ru-RU", "ar-SA", "ja-JP", "ko-KR", "zh-CN",
)


def _recognize_with_confidence(wav_bytes, lang_tag):
    """Run Google STT for one locale and return (lang_tag, transcript, confidence)."""
    recognizer = sr.Recognizer()
    with sr.AudioFile(io.BytesIO(wav_bytes)) as source:
        audio_data = recognizer.record(source)
    try:
        result = recognizer.recognize_google(audio_data, language=lang_tag, show_all=True)
    except sr.UnknownValueError:
        return lang_tag, "", 0.0
    if isinstance(result, dict):
        alts = result.get("alternative") or []
        if alts and isinstance(alts[0], dict):
            transcript = str(alts[0].get("transcript", "")).strip()
            confidence = float(alts[0].get("confidence") or 0.0)
            # Some locales omit confidence when returning a single match
            if transcript and confidence == 0.0:
                confidence = 0.55
            return lang_tag, transcript, confidence
    if isinstance(result, str) and result.strip():
        return lang_tag, result.strip(), 0.75
    return lang_tag, "", 0.0


# Whisper (hosted by Groq) detects the spoken language by itself
_WHISPER_LANGS = {
    "english": "en", "telugu": "te", "hindi": "hi", "tamil": "ta", "kannada": "kn",
    "malayalam": "ml", "bengali": "bn", "marathi": "mr", "gujarati": "gu", "punjabi": "pa",
    "urdu": "ur", "spanish": "es", "french": "fr", "german": "de", "portuguese": "pt",
    "italian": "it", "russian": "ru", "arabic": "ar", "japanese": "ja", "korean": "ko",
    "chinese": "zh", "dutch": "nl", "turkish": "tr", "polish": "pl", "vietnamese": "vi",
    "thai": "th", "indonesian": "id", "greek": "el", "hebrew": "he", "ukrainian": "uk",
    "swedish": "sv", "romanian": "ro", "czech": "cs", "hungarian": "hu", "danish": "da",
    "finnish": "fi", "norwegian": "no", "nepali": "ne", "sinhala": "si", "swahili": "sw",
    "malay": "ms", "tagalog": "tl", "filipino": "tl", "persian": "fa", "farsi": "fa",
    "odia": "or", "oriya": "or", "amharic": "am", "georgian": "ka", "armenian": "hy",
    "khmer": "km", "lao": "lo", "myanmar": "my", "burmese": "my",
}


def _whisper_stt(wav_bytes, key):
    """Return (language_code, text). One request, no language hint."""
    res = requests.post(
        "https://api.groq.com/openai/v1/audio/transcriptions",
        headers={"Authorization": f"Bearer {key}"},
        files={"file": ("speech.wav", wav_bytes, "audio/wav")},
        data={
            "model": "whisper-large-v3",
            "response_format": "verbose_json",
            "temperature": "0",
            "prompt": "Weather question in English, Telugu, or Hindi. Cities: Hyderabad, Tirupati, Chittoor, Bengaluru, Chennai, Delhi, Mumbai, Vijayawada, Visakhapatnam, Kothakota. Terms: weather, rain, temperature, humidity, wind, forecast, వర్షం, వాతావరణం, ఉష్ణోగ్రత, తేమ, मौसम, बारिश, तापमान.",
        },
        timeout=20,
    )
    res.raise_for_status()
    data = res.json()
    name = str(data.get("language", "")).lower()
    return _WHISPER_LANGS.get(name, name if len(name) == 2 else "en"), str(data.get("text", "")).strip()


def _auto_detect_stt(wav_bytes):
    """Probe top locales in parallel and pick the best spoken transcript."""
    best_lang, best_text, best_score = "", "", -1.0
    errors = []
    with ThreadPoolExecutor(max_workers=min(14, len(_AUTO_STT_LANGS))) as pool:
        futures = [pool.submit(_recognize_with_confidence, wav_bytes, tag) for tag in _AUTO_STT_LANGS]
        for fut in as_completed(futures):
            try:
                tag, text, conf = fut.result()
            except sr.RequestError as exc:
                errors.append(str(exc))
                continue
            except Exception:
                continue
            if not text:
                continue
            score = conf
            if score > best_score:
                best_lang, best_text, best_score = tag, text, score
    if best_text and best_score >= 0.45:
        return best_lang, best_text, None
    if errors and len(errors) == len(_AUTO_STT_LANGS):
        return "", "", f"Speech recognition service unavailable: {errors[0]}"
    return "", "", None


def _prepare_audio(raw):
    """Make short words like "hi" easier to hear: raise the volume and add silence around them.

    Returns (wav_bytes, peak). peak is None if the clip is not 16-bit mono WAV.
    """
    try:
        with wave.open(io.BytesIO(raw)) as wav:
            if wav.getsampwidth() != 2 or wav.getnchannels() != 1:
                return raw, None
            rate = wav.getframerate()
            samples = array("h", wav.readframes(wav.getnframes()))
    except (wave.Error, EOFError, ValueError):
        return raw, None
    peak = max((abs(v) for v in samples), default=0)
    if peak:
        gain = min(8.0, max(1.0, 29000 / peak))
        samples = array("h", (max(-32768, min(32767, int(v * gain))) for v in samples))
    pad = array("h", [0]) * (rate // 2)  # half a second of silence
    out = io.BytesIO()
    with wave.open(out, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes((pad + samples + pad).tobytes())
    return out.getvalue(), peak


@app.post("/api/stt")
def api_stt():
    """Server-side speech-to-text with automatic language detection when lang='auto'."""
    if sr is None:
        return jsonify(error="Server speech recognition is not installed (pip install SpeechRecognition)."), 503
    audio_file = request.files.get("audio")
    if not audio_file:
        return jsonify(error="No audio clip received."), 400
    raw = audio_file.read()
    if len(raw) < 100:
        return jsonify(error="Recorded audio was empty. Speak closer to the mic and try again."), 400
    if len(raw) > 8 * 1024 * 1024:
        return jsonify(error="Audio clip is too long. Please keep it under 15 seconds."), 400

    raw, peak = _prepare_audio(raw)
    print(f"[mic] loudness {peak} of 32767")
    if peak is not None and peak < 300:
        return jsonify(error="I hear almost no sound. Check that the right mic is selected and not muted."), 422

    raw_lang = str(request.form.get("lang") or "auto").strip()
    if not raw_lang or raw_lang.lower() == "auto":
        key = os.environ.get("GROQ_API_KEY")
        if key:
            try:
                code, text = _whisper_stt(raw, key)
                if text:
                    print(f"[mic] Whisper heard '{code}'")
                    return jsonify(text=text, lang=code, detected_lang=code)
            except (requests.RequestException, ValueError) as exc:
                print(f"[mic] Whisper failed: {exc}")   # fall back to the old method
        best_lang, text, err = _auto_detect_stt(raw)
        if err:
            return jsonify(error=err), 502
        if not text:
            return jsonify(error="I couldn't catch that. Please tap 🎤 and speak clearly."), 422
        return jsonify(text=text, lang=best_lang, detected_lang=best_lang.split("-")[0].lower())

    recognizer = sr.Recognizer()
    try:
        with sr.AudioFile(io.BytesIO(raw)) as source:
            audio_data = recognizer.record(source)
        text = recognizer.recognize_google(audio_data, language=raw_lang)
        return jsonify(
            text=text.strip(),
            lang=raw_lang,
            detected_lang=raw_lang.split("-")[0].lower(),
        )
    except sr.UnknownValueError:
        return jsonify(error="I couldn't catch that. Please tap 🎤 and speak clearly."), 422
    except sr.RequestError as exc:
        return jsonify(error=f"Speech recognition service unavailable: {exc}"), 502
    except Exception as exc:
        return jsonify(error=f"Could not read audio clip: {exc}"), 400


@app.route("/api/tts", methods=["GET", "POST"])
def api_tts():
    """Generate real spoken MP3 audio in the exact reply language (works even if OS lacks the voice)."""
    if gTTS is None:
        return jsonify(error="gTTS is not installed (pip install gTTS)."), 503
    if request.method == "POST":
        data = _json_body()
        text = str(data.get("text", "")).strip()
        raw_lang = str(data.get("lang", "en")).strip()
    else:
        text = str(request.args.get("text", "")).strip()
        raw_lang = str(request.args.get("lang", "en")).strip()
    if not text:
        return jsonify(error="Text is required."), 400

    clean = _EMOJI_RE.sub("", text)
    clean = clean.replace("•", " ").replace("–", " ").replace("—", " ")
    clean = re.sub(r"\s+", " ", clean).strip()[:500]
    base = raw_lang.replace("_", "-").split("-", 1)[0].lower() or "en"
    tts_lang = _GTTS_MAP.get(base, base)
    if base == "en":
        clean = (clean.replace("°C", " degrees").replace("°F", " degrees")
                 .replace("°", " degrees").replace("km/h", " kilometres per hour")
                 .replace("%", " percent"))
    elif base == "te":
        clean = clean.replace("°C", " డిగ్రీలు").replace("కి.మీ.", " కిలోమీటర్లు")
    elif base == "hi":
        clean = clean.replace("°C", " डिग्री").replace("किमी", " किलोमीटर")
    elif base == "ta":
        clean = clean.replace("°C", " டிகிரி").replace("கி.மீ.", " கிலோமீட்டர்")
    elif base == "kn":
        clean = clean.replace("°C", " ಡಿಗ್ರಿ").replace("ಕಿ.ಮೀ.", " ಕಿಲೋಮೀಟರ್")
    elif base == "ml":
        clean = clean.replace("°C", " ഡിഗ്രി").replace("കി.മീ.", " കിലോമീറ്റർ")

    buf = io.BytesIO()
    try:
        gTTS(text=clean, lang=tts_lang, slow=False).write_to_fp(buf)
    except Exception as exc:
        return jsonify(error=f"Voice generation failed for '{tts_lang}': {exc}"), 502
    buf.seek(0)
    return Response(buf.getvalue(), mimetype="audio/mpeg", headers={"Cache-Control": "no-store"})


@app.post("/api/weather")
def api_weather():
    data = _json_body()
    try:
        lat, lon = data.get("lat"), data.get("lon")
        if lat is not None and lon is not None:
            lat, lon = float(lat), float(lon)
            if not (math.isfinite(lat) and math.isfinite(lon)
                    and -90 <= lat <= 90 and -180 <= lon <= 180):
                return jsonify(error="That location is not valid."), 400
            place = str(data.get("place") or "").strip()
            if place:
                location = _build_location(place.split(",")[0].strip() or place, lat, lon, place)
            else:
                location = _place_from_coordinates(lat, lon)
        else:
            city = str(data.get("city", "")).strip()
            if not city:
                return jsonify(error="Enter a city name."), 400
            location = get_coordinates(city)
            if not location:
                return jsonify(error=f"I couldn't find '{city}'. Check the spelling, or add the district."), 404
        weather = get_weather(location["latitude"], location["longitude"])
        _remember(location)
        return jsonify(dashboard_data(location, weather))
    except WeatherAPIError as error:
        return jsonify(error=str(error)), 502
    except (TypeError, ValueError):
        return jsonify(error="That location is not valid."), 400


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)   # lets your phone on the same Wi-Fi connect
