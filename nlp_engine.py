import difflib
import re

import nltk

from weather_service import normalize_text


# ---------------------------------------------------------------
# 1. Tokenizing
# ---------------------------------------------------------------
def tokenize_text(text):
    try:
        return nltk.word_tokenize(text.lower())
    except LookupError:
        # NLTK data missing -> download once, or fall back to a simple split
        try:
            nltk.download("punkt", quiet=True)
            nltk.download("punkt_tab", quiet=True)
            return nltk.word_tokenize(text.lower())
        except Exception:
            return re.findall(r"[a-z0-9']+", text.lower())


# ---------------------------------------------------------------
# 2. Intents
#    weather intents : rain, clothing, temperature, wind, humidity, weather
#    chat intents    : greeting, goodbye, thanks, help
#    anything else   : unknown (the bot gives a friendly default reply)
# ---------------------------------------------------------------
INTENT_KEYWORDS = {
    "rain": {"rain", "raining", "rainy", "rains", "umbrella", "drizzle",
             "shower", "showers", "storm", "stormy", "thunderstorm",
             "thunder", "lightning", "monsoon", "wet", "pour", "pouring",
             "downpour", "precipitation", "cyclone", "hailstorm"},
    "clothing": {"wear", "wearing", "jacket", "sweater", "clothes",
                 "clothing", "coat", "dress", "outfit", "raincoat",
                 "hoodie", "scarf", "gloves", "shorts"},
    "temperature": {"temperature", "temp", "hot", "cold", "warm", "cool",
                    "heat", "heatwave", "chilly", "chills", "chill",
                    "freezing", "icy", "frost", "hotter", "colder", "warmer",
                    "cooler", "degrees", "degree", "celsius", "fahrenheit"},
    "wind": {"wind", "winds", "windy", "breeze", "breezy", "gust", "gusts",
             "gusty", "gale"},
    "humidity": {"humidity", "humid", "moist", "damp", "muggy", "sticky"},
    "weather": {"weather", "forecast", "forecasts", "climate", "sunny",
                "cloudy", "cloud", "clouds", "sky", "outlook", "condition",
                "conditions", "snow", "snowy", "snowing", "snowfall",
                "fog", "foggy", "mist", "misty", "hail", "overcast",
                "clear", "sunshine", "sun"},
    "goodbye": {"bye", "byee", "byeee", "goodbye", "exit", "quit", "cya",
                "tata", "gn"},
    "thanks": {"thanks", "thank", "thx", "thankyou", "thanku", "thanx", "ty",
               "tyvm", "tysm", "tq", "appreciate"},
    "greeting": {"hi", "hii", "hiii", "hlo", "hlw", "helo", "hellow", "hello",
                 "hey", "heyy", "hy", "hai", "hola", "namaste", "howdy",
                 "greetings", "yo", "sup", "wassup", "whatsup", "watsup",
                 "gm", "ga", "ge", "hru", "hwru"},
    "help": {"help", "commands", "options"},
    "ack": {"ok", "okay", "okey", "okk", "okkk", "okie", "k", "kk", "alright",
            "fine", "nice", "great", "awesome", "understood", "noted", "super"},
}

# Weather questions are checked first; chat intents afterwards
INTENT_PRIORITY = ["rain", "clothing", "temperature", "wind", "humidity",
                   "weather", "goodbye", "thanks", "greeting", "help", "ack"]

PHRASES = {
    "goodbye": r"\bgood ?night\b|\bsee you\b|\btake care\b",
    "thanks": r"\bthank you\b",
    "greeting": r"\bgood (?:morning|afternoon|evening)\b|\bhow are you\b|\bwhat'?s up\b",
    "help": r"\bwho are you\b|\bwhat are you\b|\byour name\b|"
            r"\bwhat can you do\b|\bhow can you help\b|\bcan you help\b|"
            r"\bhow do you work\b",
    "location_info": r"\bwhere (?:is|are|am)\b|\bwhere\b.*\b(?:city|place|location|town|village|dashbo?ard|screen|it)\b|"
                     r"\bwhich (?:city|place|location|town|village)\b|"
                     r"\bwhat (?:city|place|location|town|village)\b|"
                     r"\b(?:my|current|this) (?:city|place|location|town|village)\b|"
                     r"\bdashbo?ard\b.*\b(?:city|place|location|where)\b|"
                     r"\b(?:city|place|location)\b.*\bdashbo?ard\b",
    "rain": r"\b(?:gonna|going to|will it|chance of|likely to|might|may)\s+(?:be\s+)?rain|\bneed (?:an? )?(?:umbrella|raincoat)\b|\bshould i (?:carry|take|bring) (?:an? )?(?:umbrella|raincoat)\b|\bget wet\b|\brainy outside\b",
    "clothing": r"\b(?:what|should i|do i need to|can i)\s+(?:wear|put on|carry|bring)\b|\bneed (?:a )?(?:jacket|sweater|coat|hoodie|scarf)\b|\bdress for\b",
    "temperature": r"\b(?:how (?:hot|cold|warm|cool)|feels? like|too hot|too cold|very hot|very cold|degrees)\b",
    "weather": r"\b(?:how(?:'s| is) it outside|what(?:'s| is) it like outside|weather outside|outside right now|tell me more|more details|full forecast|complete forecast|details about)\b",
    "confirm": r"\b(?:is (?:it|that|this) (?:true|real|right|correct|accurate|fake|false))\b|"
               r"\b(?:are you sure|you sure|for real|tell the truth|are you lying|can i trust)\b|"
               r"^(?:really|seriously|true|sure|nijam|nijama|nijamena|sach|sachi|sachchi)$",
    "ack": r"^(?:ok+|okay+|got it|sounds good|all good|no problem|fair enough|sari|sare|theek hai|accha|acha|good)$",
}

# Ordinary English words that look like our keywords and must NOT be "fixed"
PROTECTED_WORDS = {"could", "would", "should", "called", "heart", "hearts",
                   "train", "brain", "grain", "drain", "coast", "loud",
                   "whether", "weird", "hello", "helps", "held", "wine",
                   "find", "kind", "window", "winter", "will", "main", "pain",
                   "gain", "vain", "fair", "hair", "pair", "chair", "heat"}

_ALL_KEYWORDS = sorted({w for words in INTENT_KEYWORDS.values() for w in words})
_FUZZY_KEYWORDS = [w for w in _ALL_KEYWORDS if len(w) >= 4]


def _normalize_slang_greeting(word):
    """Map elongated/chat greetings like 'hlooo', 'hiiii', 'hellooo', 'heyyy'."""
    if re.fullmatch(r"h+i+|h+a+i{2,}", word):
        return "hi"
    if re.fullmatch(r"h+e+l+o+w*|h+l+o+|h+l+w+", word):
        return "hello"
    if re.fullmatch(r"h+e+y+", word):
        return "hey"
    if re.fullmatch(r"b+y+e+", word):
        return "bye"
    return word


def _correct_spelling(word):
    """Fix small typos: 'wether' -> 'weather', 'rainn' -> 'rain', 'humdity' -> 'humidity'."""
    word = _normalize_slang_greeting(word)
    if len(word) < 4 or word in _ALL_KEYWORDS or word in PROTECTED_WORDS:
        return word
    cutoff = 0.72 if len(word) >= 6 else 0.78
    match = difflib.get_close_matches(word, _FUZZY_KEYWORDS, n=1, cutoff=cutoff)
    return match[0] if match else word


def detect_intent(text):

    tokens = [t for t in tokenize_text(text) if re.fullmatch(r"[a-z']+", t)]
    tokens = [_correct_spelling(t) for t in tokens]

    for intent in INTENT_PRIORITY:
        if any(token in INTENT_KEYWORDS[intent] for token in tokens):
            return intent

    lowered = " ".join(tokens)
    for intent in ("rain", "clothing", "temperature", "weather", "goodbye", "thanks", "greeting", "help", "location_info", "confirm", "ack"):
        if re.search(PHRASES[intent], lowered):
            return intent

    return "unknown"


# ---------------------------------------------------------------
# 3. City / village extraction
# ---------------------------------------------------------------
# Words that end the place name, e.g. "in tirupati tomorrow" -> "Tirupati"
STOP_WORDS = {
    "today", "tomorrow", "tonight", "tonite", "yesterday", "overmorrow", "now",
    "next", "coming", "upcoming", "following", "last", "past", "ago", "this",
    "that", "these", "those", "the", "a", "an", "my", "our", "your", "please",
    "week", "weeks", "weekly", "weekend", "month", "months", "days", "day",
    "morning", "afternoon", "evening", "night", "midnight", "noon", "from",
    "after", "on", "in", "at", "for", "near", "of", "to", "by", "about",
    "and", "or", "but", "with", "will", "is", "it", "be", "am", "was", "were",
    "can", "could", "would", "should", "tell", "show", "give", "get", "check",
    "find", "know", "want", "need", "carry", "bring", "take", "me", "us", "i",
    "we", "you", "what", "whats", "how", "hows", "where", "when", "why",
    "which", "who", "going", "do", "does", "did", "have", "has", "had",
    "there", "here", "any", "some", "if", "are", "like", "looks", "look",
    "much", "very", "too", "so", "really", "just", "only", "chance", "expected",
    "likely", "possible", "heavy", "light", "moderate", "right", "current",
    "currently", "long", "range", "full", "whole", "all", "few", "several",
    "rain", "raining", "rainy", "rains", "umbrella", "drizzle", "shower",
    "showers", "storm", "stormy", "thunderstorm", "monsoon", "wet", "snow",
    "snowy", "snowing", "snowfall", "fog", "foggy", "mist", "misty", "hail",
    "weather", "forecast", "forecasts", "climate", "outlook", "condition",
    "conditions", "sunny", "sunshine", "sun", "cloudy", "cloud", "clouds",
    "sky", "overcast", "clear", "temperature", "temp", "hot", "hotter", "cold",
    "colder", "warm", "warmer", "cool", "cooler", "heat", "chilly", "chills",
    "freezing", "degree", "degrees", "celsius", "fahrenheit", "wind", "winds",
    "windy", "breeze", "breezy", "gust", "gusts", "gusty", "speed", "humidity",
    "humid", "moist", "damp", "muggy", "sticky", "wear", "wearing", "jacket",
    "sweater", "clothes", "clothing", "coat", "dress", "outfit", "raincoat",
    "hoodie", "scarf", "gloves", "shorts", "hi", "hii", "hiii", "hlo", "hlw",
    "helo", "hellow", "hello", "hey", "heyy", "hy", "hai", "hola", "namaste",
    "howdy", "yo", "sup", "wassup", "whatsup", "watsup", "gm", "ga", "ge",
    "gn", "hru", "hwru", "bye", "byee", "goodbye", "thanks", "thank", "thx",
    "thanx", "thanku", "ty", "tyvm", "tysm", "tq", "help", "good", "bad",
    "ok", "okay", "hmm", "hm", "hmmm",
    "yes", "no", "nope", "yep", "yeah", "sure", "fine", "great", "nice", "sorry",
    "haha", "lol", "monday", "tuesday", "wednesday", "thursday", "friday",
    "saturday", "sunday", "time", "date", "tmrw", "tmr", "tomo", "2day", "2nite",
    "gonna", "wanna", "feels", "feel", "outside", "more", "details", "detail",
    "full", "complete", "again", "please", "pls", "plz", "plan", "planning",
    "bring", "carry", "need", "safe", "walk", "walking", "drive", "driving",
}


def _strip_possessive(word):
    return re.sub(r"'s$", "", word, flags=re.IGNORECASE)


def extract_city(text):

    # Try every "in/at/for/near/of", so "at night in Delhi" still finds Delhi
    matches = re.finditer(
        r"\b(?:in|at|for|near|of)\s+(?=([a-zA-Z][a-zA-Z\s,.'-]*))",
        text,
        re.IGNORECASE
    )

    for match in matches:
        words = []

        for word in match.group(1).split():
            stripped = word.strip(".?!'")
            is_possessive = bool(re.search(r"'s$", stripped, flags=re.IGNORECASE))
            cleaned = _strip_possessive(stripped)
            plain = cleaned.strip(",").lower()

            # normalize_text turns "tmrw" / "tommorrow" into "tomorrow"
            if not plain or normalize_text(plain) in STOP_WORDS or plain in STOP_WORDS:
                break

            words.append(cleaned)
            if is_possessive:
                break

        city = " ".join(words).rstrip(", ")

        if city:
            return city.title()

    return None


def extract_city_fallback(text):
    """Find a place name when there is no preposition, e.g. 'Tirupati weather'
    or 'Chennai rain tomorrow' or 'Kothapalli, Chittoor weather'."""
    words = []
    for raw in text.split():
        cleaned = _strip_possessive(raw.strip(".?!'\"():;"))
        plain = cleaned.strip(",").lower()
        if not plain or not re.fullmatch(r"[a-z][a-z.'-]*", plain):
            continue
        norm = normalize_text(plain)
        if plain in STOP_WORDS or (norm and norm in STOP_WORDS):
            continue
        if _correct_spelling(plain) != plain and _correct_spelling(plain) in _ALL_KEYWORDS:
            continue
        words.append(cleaned)

    candidate = " ".join(words).rstrip(", ").strip()
    if not candidate or len(words) > 4:
        return None
    return candidate.title()


if __name__ == "__main__":

    user_input = input("Ask something: ")

    print("Tokens:", tokenize_text(user_input))

    print("Intent:", detect_intent(user_input))

    print("City:", extract_city(user_input))
