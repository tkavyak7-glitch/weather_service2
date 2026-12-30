"""Language detection, offline keyword normalization, and translation helpers.

Ensures voice and text queries in any language are understood and answered in
the same language — even when external translation endpoints rate-limit (429).
"""

from functools import lru_cache
import re

import requests

import code_mix

try:
    from deep_translator import GoogleTranslator, MyMemoryTranslator
except ImportError:  # pragma: no cover - optional fallback if package is missing
    GoogleTranslator = None
    MyMemoryTranslator = None

# Supported language code -> (display name, SpeechRecognition/TTS BCP-47 tag)
SUPPORTED_LANGS = {
    "en": ("English", "en-IN"),
    "te": ("తెలుగు", "te-IN"),
    "hi": ("हिन्दी", "hi-IN"),
    "ta": ("தமிழ்", "ta-IN"),
    "kn": ("ಕನ್ನಡ", "kn-IN"),
    "ml": ("മലയാളം", "ml-IN"),
    "bn": ("বাংলা", "bn-IN"),
    "mr": ("मराठी", "mr-IN"),
    "gu": ("ગુજરાતી", "gu-IN"),
    "pa": ("ਪੰਜਾਬੀ", "pa-IN"),
    "ur": ("اردو", "ur-PK"),
    "es": ("Español", "es-ES"),
    "fr": ("Français", "fr-FR"),
    "de": ("Deutsch", "de-DE"),
    "pt": ("Português", "pt-BR"),
    "it": ("Italiano", "it-IT"),
    "ru": ("Русский", "ru-RU"),
    "ar": ("العربية", "ar-SA"),
    "ja": ("日本語", "ja-JP"),
    "ko": ("한국어", "ko-KR"),
    "zh": ("中文", "zh-CN"),
}

# Unicode script detectors (checked before dropdown fallback)
# Note: Devanagari is shared by Hindi and Marathi; Arabic by Arabic and Urdu.
_SCRIPT_CHECKS = (
    ("te", re.compile(r"[\u0C00-\u0C7F]")),  # Telugu
    ("ta", re.compile(r"[\u0B80-\u0BFF]")),  # Tamil
    ("kn", re.compile(r"[\u0C80-\u0CFF]")),  # Kannada
    ("ml", re.compile(r"[\u0D00-\u0D7F]")),  # Malayalam
    ("bn", re.compile(r"[\u0980-\u09FF]")),  # Bengali
    ("gu", re.compile(r"[\u0A80-\u0AFF]")),  # Gujarati
    ("pa", re.compile(r"[\u0A00-\u0A7F]")),  # Gurmukhi (Punjabi)
    ("or", re.compile(r"[\u0B00-\u0B7F]")),  # Odia
    ("si", re.compile(r"[\u0D80-\u0DFF]")),  # Sinhala
    ("hi", re.compile(r"[\u0900-\u097F]")),  # Devanagari (Hindi / Marathi)
    ("ar", re.compile(r"[\u0600-\u06FF]")),  # Arabic / Urdu
    ("he", re.compile(r"[\u0590-\u05FF]")),  # Hebrew
    ("el", re.compile(r"[\u0370-\u03FF]")),  # Greek
    ("uk", re.compile(r"[єіїґЄІЇҐ]")),      # Ukrainian-specific Cyrillic
    ("ru", re.compile(r"[\u0400-\u04FF]")),  # Cyrillic
    ("th", re.compile(r"[\u0E00-\u0E7F]")),  # Thai
    ("lo", re.compile(r"[\u0E80-\u0EFF]")),  # Lao
    ("my", re.compile(r"[\u1000-\u109F]")),  # Myanmar
    ("km", re.compile(r"[\u1780-\u17FF]")),  # Khmer
    ("ka", re.compile(r"[\u10A0-\u10FF]")),  # Georgian
    ("hy", re.compile(r"[\u0530-\u058F]")),  # Armenian
    ("am", re.compile(r"[\u1200-\u137F]")),  # Ethiopic / Amharic
    ("ko", re.compile(r"[\uAC00-\uD7AF]")),  # Hangul
    ("ja", re.compile(r"[\u3040-\u30FF]")),  # Hiragana / Katakana
    ("zh", re.compile(r"[\u4E00-\u9FFF]")),  # CJK
)

# Additional BCP-47 speech tags for languages beyond SUPPORTED_LANGS dropdown
_EXTRA_SPEECH_TAGS = {
    "nl": "nl-NL", "tr": "tr-TR", "pl": "pl-PL", "vi": "vi-VN", "th": "th-TH",
    "id": "id-ID", "el": "el-GR", "he": "he-IL", "uk": "uk-UA", "sv": "sv-SE",
    "ro": "ro-RO", "cs": "cs-CZ", "hu": "hu-HU", "da": "da-DK", "fi": "fi-FI",
    "no": "nb-NO", "nb": "nb-NO", "ne": "ne-NP", "si": "si-LK", "sw": "sw-KE",
    "ms": "ms-MY", "tl": "fil-PH", "fil": "fil-PH", "fa": "fa-IR", "or": "or-IN",
}

# Common Latin-script weather/greeting words for fast offline auto-detection
_LATIN_HINTS = {
    "pt": ("chuva", "chover", "amanhã", "amanha", "guarda-chuva", "umidade", "obrigado", "obrigada", "olá", "hoje", "bom dia", "boa tarde", "boa noite"),
    "es": ("tiempo", "clima", "lluvia", "llover", "lloverá", "mañana", "paraguas", "viento", "humedad", "gracias", "buenos", "buenas", "hola", "como estas", "cómo estás", "que tal"),
    "fr": ("météo", "meteo", "pluie", "pleuvoir", "pleut", "demain", "température", "parapluie", "humidité", "bonjour", "salut", "merci", "quel temps"),
    "de": ("wetter", "regnen", "regenschirm", "luftfeuchtigkeit", "danke", "heute", "schnee", "guten tag", "guten morgen", "wie geht"),
    "it": ("pioggia", "piovere", "domani", "ombrello", "umidità", "ciao", "grazie", "oggi", "buongiorno", "buonasera", "come stai"),
    "nl": ("weer", "vandaag", "paraplu", "luchtvochtigheid", "dank", "alsjeblieft", "goedemorgen"),
    "tr": ("hava", "yağmur", "yagmur", "yarın", "yarin", "sıcaklık", "şemsiye", "merhaba", "teşekkür"),
    "pl": ("pogoda", "deszcz", "jutro", "parasol", "cześć", "dziękuję"),
    "id": ("cuaca", "hujan", "besok", "suhu", "payung", "terima", "selamat pagi"),
    "vi": ("thời", "tiết", "mưa", "nhiệt", "cảm", "xin chào"),
    "sv": ("väder", "imorgon", "paraply", "tack"),
    "ro": ("vremea", "ploaie", "mâine", "umbrelă", "mulțumesc"),
}

_TRANSLATOR_CODES = {
    "zh": "zh-CN",
}

_EMOJI_RE = re.compile(r"[\U0001F300-\U0001FAFF\U00002600-\U000027BF\uFE0F]")

# Offline weather/day/small-talk keyword fallbacks so hi/ta/kn/ml/es/fr/de work
# even if online translation APIs return HTTP 429 or are unreachable.
_OFFLINE_REPLACEMENTS = (
    # Hindi / Marathi (Devanagari)
    ("तिरुपति", " Tirupati "), ("तिरूपती", " Tirupati "), ("चेन्नई", " Chennai "),
    ("हैदराबाद", " Hyderabad "), ("बेंगलुरु", " Bangalore "), ("मुंबई", " Mumbai "),
    ("दिल्ली", " Delhi "), ("कोलकाता", " Kolkata "), ("पुणे", " Pune "), ("पुण्यात", " in Pune "),
    ("कल", " tomorrow "), ("उद्या", " tomorrow "), ("परसों", " day after tomorrow "),
    ("आज", " today "), ("बारिश", " rain "), ("पाऊस", " rain "), ("वर्षा", " rain "),
    ("छाता", " umbrella "), ("तापमान", " temperature "), ("हवा", " wind "),
    ("नमी", " humidity "), ("आर्द्रता", " humidity "), ("मौसम", " weather "),
    ("कपड़े", " wear "), ("पहन", " wear "), ("नमस्ते", " hello "), ("धन्यवाद", " thanks "),
    ("गरम", " hot "), ("गर्मी", " hot "), ("गर्म", " hot "),
    ("ठंड", " cold "), ("ठंडी", " cold "), ("ठंडा", " cold "),
    ("धूप", " sunny "), ("बादल", " cloudy "), ("कोहरा", " fog "),
    ("बर्फ", " snow "), ("आंधी", " storm "), ("तूफान", " storm "),
    # Tamil
    ("திருப்பதி", " Tirupati "), ("சென்னை", " Chennai "), ("ஹைதராபாத்", " Hyderabad "),
    ("பெங்களூரு", " Bangalore "), ("மும்பை", " Mumbai "), ("டெல்லி", " Delhi "),
    ("கொல்கத்தா", " Kolkata "), ("நாளை மறுநாள்", " day after tomorrow "),
    ("நாளை", " tomorrow "), ("இன்று", " today "), ("மழை", " rain "),
    ("குடை", " umbrella "), ("வெப்பநிலை", " temperature "), ("காற்று", " wind "),
    ("ஈரப்பதம்", " humidity "), ("வானிலை", " weather "), ("ஆடை", " wear "),
    ("வணக்கம்", " hello "), ("நன்றி", " thanks "),
    ("வெயில்", " hot "), ("சூடு", " hot "), ("குளிர்", " cold "),
    ("மேகம்", " cloudy "), ("பனி", " fog "), ("புயல்", " storm "),
    # Kannada
    ("ತಿರುಪತಿ", " Tirupati "), ("ಚೆನ್ನೈ", " Chennai "), ("ಹೈದರಾಬಾದ್", " Hyderabad "),
    ("ಬೆಂಗಳೂರು", " Bangalore "), ("ಮುಂಬೈ", " Mumbai "), ("ದೆಹಲಿ", " Delhi "),
    ("ನಾಡಿದ್ದು", " day after tomorrow "), ("ನಾಳೆ", " tomorrow "), ("ಇಂದು", " today "),
    ("ಮಳೆ", " rain "), ("ಛತ್ರಿ", " umbrella "), ("ತಾಪಮಾನ", " temperature "),
    ("ಗಾಳಿ", " wind "), ("ತೇವಾಂಶ", " humidity "), ("ಹವಾಮಾನ", " weather "),
    ("ಬಟ್ಟೆ", " wear "), ("ನಮಸ್ಕಾರ", " hello "), ("ಧನ್ಯವಾದ", " thanks "),
    ("ಬಿಸಿಲು", " hot "), ("ಚಳಿ", " cold "), ("ಮೋಡ", " cloudy "), ("ಮಂಜು", " fog "),
    # Malayalam
    ("തിരുപ്പതി", " Tirupati "), ("ചെന്നൈ", " Chennai "), ("ഹൈദരാബാദ്", " Hyderabad "),
    ("ബെംഗളൂരു", " Bangalore "), ("മുംബൈ", " Mumbai "), ("ഡൽഹി", " Delhi "),
    ("കൊച്ചി", " Kochi "), ("മറ്റന്നാൾ", " day after tomorrow "),
    ("നാളെ", " tomorrow "), ("ഇന്ന്", " today "), ("മഴ", " rain "),
    ("കുട", " umbrella "), ("താപനില", " temperature "), ("കാറ്റ്", " wind "),
    ("ഈർപ്പം", " humidity "), ("കാലാവസ്ഥ", " weather "), ("വസ്ത്രം", " wear "),
    ("നമസ്കാരം", " hello "), ("നന്ദി", " thanks "),
    ("ചൂട്", " hot "), ("തണുപ്പ്", " cold "), ("മേഘം", " cloudy "), ("മഞ്ഞ്", " fog "),
    # Bengali
    ("কলকাতা", " Kolkata "), ("মুম্বাই", " Mumbai "), ("দিল্লি", " Delhi "),
    ("আগামীকাল", " tomorrow "), ("কাল", " tomorrow "), ("আজ", " today "),
    ("বৃষ্টি", " rain "), ("তাপমাত্রা", " temperature "), ("বাতাস", " wind "),
    ("আর্দ্রতা", " humidity "), ("আবহাওয়া", " weather "), ("নমস্কার", " hello "),
    # Telugu
    ("నమస్కారం", " hello "), ("హలో", " hello "), ("ధన్యవాదాలు", " thanks "),
    # Spanish / French / German / Portuguese / Italian
    ("buenos dias", " hello "), ("buenos días", " hello "), ("buenas tardes", " hello "),
    ("buenas noches", " hello "), ("como estas", " how are you "), ("cómo estás", " how are you "),
    ("hola", " hello "), ("gracias", " thanks "),
    ("lloverá", " rain "), ("llover", " rain "), ("lluvia", " rain "),
    ("mañana", " tomorrow "), ("hoy", " today "), ("temperatura", " temperature "),
    ("viento", " wind "), ("humedad", " humidity "), ("clima", " weather "),
    ("en", " in "), ("à", " in "),
    ("tiempo", " weather "), ("paraguas", " umbrella "),
    ("calor", " hot "), ("frío", " cold "), ("frio", " cold "),
    ("soleado", " sunny "), ("nublado", " cloudy "), ("nieve", " snow "), ("tormenta", " storm "),
    ("bonjour", " hello "), ("salut", " hello "), ("merci", " thanks "),
    ("pleut-il", " rain "), ("pleuvoir", " rain "), ("pluie", " rain "),
    ("demain", " tomorrow "), ("aujourd'hui", " today "), ("température", " temperature "),
    ("vent", " wind "), ("humidité", " humidity "), ("météo", " weather "),
    ("meteo", " weather "), ("parapluie", " umbrella "),
    ("chaud", " hot "), ("froid", " cold "), ("soleil", " sunny "),
    ("nuageux", " cloudy "), ("neige", " snow "), ("orage", " storm "),
    ("guten tag", " hello "), ("guten morgen", " hello "), ("wie gehts", " how are you "),
    ("wie geht's", " how are you "), ("danke", " thanks "),
    ("regnen", " rain "), ("regen", " rain "), ("morgen", " tomorrow "),
    ("heute", " today "), ("temperatur", " temperature "), ("luftfeuchtigkeit", " humidity "),
    ("wetter", " weather "), ("regenschirm", " umbrella "),
    ("heiß", " hot "), ("kalt", " cold "), ("sonnig", " sunny "),
    ("bewölkt", " cloudy "), ("schnee", " snow "), ("sturm", " storm "),
    ("bom dia", " hello "), ("boa tarde", " hello "), ("obrigado", " thanks "), ("obrigada", " thanks "),
    ("chuva", " rain "), ("chover", " rain "), ("amanhã", " tomorrow "), ("amanha", " tomorrow "),
    ("hoje", " today "), ("quente", " hot "), ("umidade", " humidity "),
    ("buongiorno", " hello "), ("buonasera", " hello "), ("ciao", " hello "), ("grazie", " thanks "),
    ("pioggia", " rain "), ("piovere", " rain "), ("domani", " tomorrow "), ("oggi", " today "),
    ("caldo", " hot "), ("freddo", " cold "), ("umidità", " humidity "),
)


def normalize_lang_code(lang):
    """Normalize 'hi-IN' / 'HI' / 'zh-CN' -> base code ('hi', 'zh', etc.) or None."""
    if not lang:
        return None
    cleaned = str(lang).strip().replace("_", "-").lower()
    if not cleaned or cleaned == "auto":
        return None
    return cleaned.split("-", 1)[0][:2]


def speech_lang_tag(lang_code):
    """Return the proper BCP-47 speech tag for a base language code."""
    code = normalize_lang_code(lang_code) or "en"
    if code in SUPPORTED_LANGS:
        return SUPPORTED_LANGS[code][1]
    if code in _EXTRA_SPEECH_TAGS:
        return _EXTRA_SPEECH_TAGS[code]
    return f"{code}-{code.upper()}" if len(code) == 2 else "en-IN"


def detect_script_lang(text, requested_lang=None):
    """Detect language from Unicode script, respecting shared scripts (hi/mr, ar/ur)."""
    req = normalize_lang_code(requested_lang)
    for code, pattern in _SCRIPT_CHECKS:
        if pattern.search(text or ""):
            if code == "hi" and req == "mr":
                return "mr"
            if code == "ar" and req == "ur":
                return "ur"
            return code
    return None


_ENGLISH_WORDS = {
    "weather", "rain", "raining", "rainy", "umbrella", "temperature", "temp",
    "wind", "windy", "humidity", "humid", "forecast", "today", "tomorrow",
    "yesterday", "weekend", "wear", "clothes", "jacket", "hot", "cold",
    "warm", "cool", "sunny", "cloudy", "snow", "storm", "hello", "hi", "hey",
    "bye", "goodbye", "thanks", "thank", "help", "where", "what", "which",
    "will", "how", "is", "are", "in", "at", "for", "the", "my", "please",
    "speak", "aloud", "day", "days", "week", "next", "now", "tonight",
}


def _looks_clearly_english(text):
    """True for ASCII inputs that contain known English words."""
    if not text or not text.isascii():
        return False
    tokens = re.findall(r"[a-z]+", text.lower())
    if not tokens:
        return True
    return any(t in _ENGLISH_WORDS for t in tokens)


@lru_cache(maxsize=256)
def _google_translate_gtx(text, src_code="auto", dst_code="en"):
    """Detect source language and translate via translate.googleapis.com."""
    if not text or not text.strip():
        return None, None
    try:
        res = requests.get(
            "https://translate.googleapis.com/translate_a/single",
            params={"client": "gtx", "sl": src_code, "tl": dst_code, "dt": "t", "q": text},
            timeout=5,
        )
        res.raise_for_status()
        data = res.json()
        if not isinstance(data, list):
            return None, None
        translated = ""
        if data and isinstance(data[0], list):
            translated = "".join(str(seg[0]) for seg in data[0] if isinstance(seg, list) and seg and seg[0])
        detected = data[2] if len(data) > 2 and isinstance(data[2], str) else None
        return normalize_lang_code(detected), (translated.strip() or None)
    except Exception:
        return None, None


def _google_auto_translate(text):
    """Detect source language and translate to English in one request."""
    return _google_translate_gtx(text, "auto", "en")


def detect_language(text, requested_lang=None):
    """Determine the best reply language code for a user message."""
    script_lang = detect_script_lang(text, requested_lang)
    if script_lang:
        return script_lang

    req = normalize_lang_code(requested_lang)
    if req and req != "en":
        return req

    lowered = (text or "").lower()
    for code, words in _LATIN_HINTS.items():
        if any(re.search(rf"\b{re.escape(w)}\b", lowered) for w in words):
            return code

    cm_lang = code_mix.detect_codemix(text)
    if cm_lang:
        return cm_lang

    if _looks_clearly_english(text):
        return "en"

    auto_lang, translated = _google_auto_translate(text)
    if auto_lang and auto_lang != "en" and translated and translated.lower() != text.strip().lower():
        return auto_lang

    return "en"


def _gt_code(lang_code):
    return _TRANSLATOR_CODES.get(lang_code, lang_code)


def _offline_to_english(text):
    """Replace common non-English weather/city/day terms with English keywords."""
    out = text
    lowered = out.lower()
    # Keep original casing for unknown English city words when replacing Latin phrases
    for src, dst in _OFFLINE_REPLACEMENTS:
        if src.isascii():
            out = re.sub(rf"\b{re.escape(src)}\b", dst, out, flags=re.IGNORECASE)
        elif src in out:
            out = out.replace(src, dst)
        elif src in lowered:
            out = re.sub(re.escape(src), dst, out, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", out).strip()


def _mm_tag(lang_code):
    if lang_code == "en":
        return "en-GB"
    return speech_lang_tag(lang_code)


def _translate_online(text, src_code, dst_code):
    """Try Google GTX endpoint, deep_translator GoogleTranslator, then MyMemoryTranslator."""
    _, gtx_res = _google_translate_gtx(text, _gt_code(src_code), _gt_code(dst_code))
    if gtx_res and gtx_res.strip():
        return gtx_res.strip()
    if GoogleTranslator:
        try:
            res = GoogleTranslator(source=_gt_code(src_code), target=_gt_code(dst_code)).translate(text)
            if res and res.strip():
                return res.strip()
        except Exception:
            pass
    if MyMemoryTranslator and src_code != "auto":
        try:
            res = MyMemoryTranslator(source=_mm_tag(src_code), target=_mm_tag(dst_code)).translate(text)
            if res and res.strip() and "MYMEMORY WARNING" not in res.upper():
                return res.strip()
        except Exception:
            pass
    return None


def to_english(text, source_lang=None):
    """Translate a non-English message to English for intent/city/date parsing."""
    if not text:
        return text
    src = normalize_lang_code(source_lang) or "auto"
    if src == "en":
        return text

    online = _translate_online(text, src, "en")
    if online and online.strip().lower() != text.strip().lower():
        return online

    if src != "auto":
        _, auto_en = _google_auto_translate(text)
        if auto_en and auto_en.strip().lower() != text.strip().lower():
            return auto_en

    # Reliable offline fallback when Google/MyMemory are rate-limited or offline
    return _offline_to_english(text)


def from_english(text, target_lang):
    """Translate an English reply into the target language, preserving fallback on error."""
    code = normalize_lang_code(target_lang)
    if not text or not code or code == "en":
        return text
    clean = _EMOJI_RE.sub("", text)
    lines = clean.splitlines()
    translated_lines = []
    any_changed = False
    for line in lines:
        stripped = line.strip()
        if not stripped:
            translated_lines.append("")
            continue
        part = _translate_online(stripped, "en", code)
        if part:
            translated_lines.append(part)
            if part.lower() != stripped.lower():
                any_changed = True
        else:
            translated_lines.append(stripped)
    return "\n".join(translated_lines) if any_changed else text
