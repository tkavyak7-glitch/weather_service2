"""Support for Romanized & mixed-language Indian queries.

Handles everyday code-mixed input like:
  - Tenglish: "ee roju chittor lo weather", "repu tirupati lo varsham padutunda"
  - Hinglish: "aaj delhi mein mausam kaisa hai", "kal mumbai me barish hogi kya"
  - Tanglish: "innaiku chennai la mazhai varuma", "naalai madurai la veyil"
  - Kanglish: "ivattu bengaluru nalli male barutta"
  - Manglish: "innu kochi il mazha undo"
"""

import re

# Common spelling variants / nicknames for Indian cities
CITY_ALIASES = {
    "chittor": "Chittoor",
    "chittoor": "Chittoor",
    "chithoor": "Chittoor",
    "tirupathi": "Tirupati",
    "thirupathi": "Tirupati",
    "tirupatti": "Tirupati",
    "hydrabad": "Hyderabad",
    "hyderbad": "Hyderabad",
    "hyderabd": "Hyderabad",
    "hyd": "Hyderabad",
    "secunderabad": "Secunderabad",
    "sikandarabad": "Secunderabad",
    "bangalore": "Bengaluru",
    "banglore": "Bengaluru",
    "bangluru": "Bengaluru",
    "bengalore": "Bengaluru",
    "benglore": "Bengaluru",
    "benguluru": "Bengaluru",
    "bengulur": "Bengaluru",
    "blr": "Bengaluru",
    "dehli": "Delhi",
    "dilli": "Delhi",
    "mumbi": "Mumbai",
    "kolkatta": "Kolkata",
    "luckno": "Lucknow",
    "jaipoor": "Jaipur",
    "puna": "Pune",
    "vizag": "Visakhapatnam",
    "vishakapatnam": "Visakhapatnam",
    "vishakapatanam": "Visakhapatnam",
    "warangall": "Warangal",
    "kothakot": "Kothakota",
    "chenai": "Chennai",
    "madras": "Chennai",
    "bombay": "Mumbai",
    "calcutta": "Kolkata",
    "cochin": "Kochi",
    "trivandrum": "Thiruvananthapuram",
    "pondicherry": "Puducherry",
    "baroda": "Vadodara",
    "poona": "Pune",
    "gauhati": "Guwahati",
    "benaras": "Varanasi",
    "gurgaon": "Gurugram",
    "allahabad": "Prayagraj",
    "kothakota": "Kothakota",
    "nellor": "Nellore",
    "kurnol": "Kurnool",
    "ananthapur": "Anantapur",
    "anantapur": "Anantapur",
    "kadapa": "Kadapa",
    "cuddapah": "Kadapa",
    "guntur": "Guntur",
    "vijayawada": "Vijayawada",
    "vijaywada": "Vijayawada",
    "ongol": "Ongole",
    "rajahmundry": "Rajahmundry",
    "kakinada": "Kakinada",
    "coimbator": "Coimbatore",
    "madurai": "Madurai",
    "mysore": "Mysuru",
}

# Strong unambiguous marker words / phrases for each Romanized Indian language
_MARKERS = {
    "te": (
        r"\bee\s*roju\b", r"\beeroju\b", r"\bivala\b", r"\bivvala\b", r"\bivaala\b",
        r"\brepu\b", r"\brepati\b", r"\bellundi\b", r"\byellundi\b",
        r"\bvarsham\b", r"\bvaana\b", r"\bgodugu\b", r"\bbattalu\b", r"\bvaatavaranam\b",
        r"\bvatavaranam\b", r"\bela\s*undi\b", r"\bpadutunda\b", r"\bpaduthunda\b",
        r"\buntundi\b", r"\bundi\b", r"\bunda\b", r"\bchali\b", r"\benda\b",
        r"\bvedi\b", r"\bgaali\b", r"\bcheppu\b", r"\bnamaskaram\b", r"\bnamaste\b",
        r"\burumulu?\b", r"\bpidugu\b", r"\bukkaga\b", r"\bchematalu\b", r"\bmabbulu?\b",
        r"\bela\s+unnaru\b", r"\bbagunnara\b",
        r"\b[a-z]{3,}\s+lo\b", r"\bloni\b",
    ),
    "hi": (
        r"\baaj\b", r"\bkal\b", r"\bparson\b", r"\bparso\b",
        r"\bmausam\b", r"\bbarish\b", r"\bbaarish\b", r"\bchhata\b", r"\bchata\b",
        r"\bgarmi\b", r"\bthandi\b", r"\bthanda\b", r"\bhawa\b", r"\bkapde\b",
        r"\bgaraj\b", r"\btoofan\b", r"\bumas\b", r"\bchipchipa\b", r"\bbaadal\b", r"\bbadal\b",
        r"\bkaisa\b", r"\bkaisi\b", r"\bkaise\b", r"\bkya\s+haal\b",
        r"\bhogi\b", r"\bhoga\b", r"\bhai\b",
        r"\bkya\b", r"\bbatao\b", r"\bmein\b", r"\bme\b\s+(?:mausam|barish|baarish|weather|rain|temp)",
    ),
    "ta": (
        r"\binnaiku\b", r"\binru\b", r"\bnaalai\b", r"\bnaalaiku\b", r"\bnaalaikku\b",
        r"\bmarunaal\b", r"\bmazhai\b", r"\bmalai\b", r"\bkudai\b", r"\bveyil\b",
        r"\bvaanilai\b", r"\bvanilai\b", r"\bkaatru\b", r"\beppadi\b", r"\bvaruma\b",
        r"\bidi\b", r"\bminnal\b", r"\bpuyal\b", r"\bpuzhukkam\b", r"\beerapatham\b", r"\bmegam\b",
        r"\bpeyyuma\b", r"\birukku\b", r"\bvanakkam\b", r"\b[a-z]{3,}\s+la\b",
    ),
    "kn": (
        r"\bivattu\b", r"\bivathu\b", r"\bnaale\b", r"\bnaaleg\b", r"\bnaadiddu\b",
        r"\bmale\b", r"\bchatri\b", r"\bhavamana\b", r"\bhege\b", r"\bhegide\b", r"\bhegire\b", r"\bhegidda\b", r"\bide\b",
        r"\bgudugu\b", r"\bminchu\b", r"\bthevamsha\b", r"\bmoda\b",
        r"\bbarutta\b", r"\bbaruthe\b", r"\bnalli\b", r"\b[a-z]{3,}\s+(?:n|h)?alli\b", r"\bnamaskara\b",
    ),
    "ml": (
        r"\binnu\b", r"\bnaale\b", r"\bnaalathe\b", r"\bmazha\b", r"\bkuda\b",
        r"\bkalavastha\b", r"\bkaalavastha\b", r"\bundo\b", r"\bengane\b",
        r"\bidi\b", r"\bminnal\b", r"\beerppam\b", r"\bmegham\b",
        r"\bpeyumo\b", r"\bpeyyumo\b", r"\b[a-z]{4,}\s+il\b",
    ),
}

# Words that should NOT be treated as a city before postpositions like "lo"/"la"/"me"/"il"
_NON_CITY = {
    "ee", "e", "aa", "ee roju", "roju", "today", "tomorrow", "repu", "aaj", "kal",
    "innaiku", "naalai", "ivattu", "naale", "innu", "weather", "rain", "varsham",
    "barish", "mazhai", "mazha", "male", "mausam", "what", "how", "will", "there",
    "here", "my", "our", "this", "that", "ela", "kaisa", "eppadi", "hege", "engane",
    "in", "at", "for", "of", "the", "is", "it", "undi", "hai", "irukku", "ide",
    "dashboard", "dashbord", "city", "place", "village", "town", "temp", "temperature",
    "hot", "cold", "wind", "humidity", "wear", "umbrella", "godugu", "week", "days",
    "next", "morning", "evening", "night", "afternoon",
}

_POSTPOSITIONS = {
    "te": (r"\bloni\b", r"\blo\b"),
    "hi": (r"\bmein\b", r"\bme\b", r"\bmai\b"),
    "ta": (r"\blirundhu\b", r"\bla\b", r"\blai\b"),
    "kn": (r"\bnalli\b", r"\bhalli\b", r"\balli\b"),
    "ml": (r"\bil\b", r"\bilo\b"),
}

_WORD_MAP = {
    "te": (
        (r"\bee\s*roju\b|\beeroju\b|\bivala\b|\bivvala\b|\bivaala\b|\bnedu\b", " today "),
        (r"\brepu\b|\brepati\b", " tomorrow "),
        (r"\bellundi\b|\byellundi\b", " day after tomorrow "),
        (r"\bippudu\b", " now "),
        (r"\bvarsham\b|\bvarsam\b|\bvarshalu\b|\bvaana\b|\bjallu\b", " rain "),
        (r"\burumulu?\b|\bpidugu\b", " thunderstorm "),
        (r"\bmabbulu?\b", " cloudy "),
        (r"\bgodugu\b", " umbrella "),
        (r"\benda\b|\bvedi\b|\bukka\b", " hot "),
        (r"\bchali\b|\bchalla\b", " cold "),
        (r"\bgaali\b|\bgali\b", " wind "),
        (r"\bthema\b|\btema\b|\bukkaga\b|\bchematalu\b", " humidity "),
        (r"\bbattalu\b|\bdustulu\b|\bvesukovali\b|\bveskovali\b", " wear "),
        (r"\bvaatavaranam\b|\bvatavaranam\b", " weather "),
        (r"\bnamaskaram\b|\bnamaste\b", " hello "),
        (r"\bela\s+unnaru\b|\bbagunnara\b", " how are you "),
        (r"\bdhanyavadalu\b", " thanks "),
        (r"\bsahayam\b", " help "),
        (r"\b(?:padutunda|paduthunda|untunda|untundi|ela|undi|unda|cheppu|cheppandi|kavali|kavala|e|ee|ga)\b", " "),
    ),
    "hi": (
        (r"\baaj\b", " today "),
        (r"\bkal\b", " tomorrow "),
        (r"\bparso\b|\bparson\b", " day after tomorrow "),
        (r"\babhi\b", " now "),
        (r"\bbarish\b|\bbaarish\b|\bbaaris\b|\bbarsh\b", " rain "),
        (r"\bgaraj\b|\btoofan\b", " thunderstorm "),
        (r"\bbaadal\b|\bbadal\b", " cloudy "),
        (r"\bchhata\b|\bchata\b", " umbrella "),
        (r"\bgarmi\b|\bgaram\b", " hot "),
        (r"\bthandi\b|\bthanda\b|\bsardi\b", " cold "),
        (r"\bhawa\b|\bhava\b", " wind "),
        (r"\bnami\b|\bhumidity\b|\bumas\b|\bchipchipa\b", " humidity "),
        (r"\bkapde\b|\bpehne\b|\bpehen\b", " wear "),
        (r"\bmausam\b|\bmosam\b|\bmausm\b", " weather "),
        (r"\bnamaste\b", " hello "),
        (r"\bkaise\s+ho\b|\bkya\s+haal(?:\s+hai)?\b", " how are you "),
        (r"\b(?:kaisa|kaisi|hai|hogi|hoga|kya|batao|bataiye|kitni|kitna|rahega|rahegi|chahiye)\b", " "),
    ),
    "ta": (
        (r"\binnaiku\b|\binru\b", " today "),
        (r"\bnaalai\b|\bnaalaiku\b|\bnaalaikku\b", " tomorrow "),
        (r"\bmarunaal\b", " day after tomorrow "),
        (r"\bmazhai\b|\bmalai\b", " rain "),
        (r"\bidi\b|\bminnal\b|\bpuyal\b", " thunderstorm "),
        (r"\bmegam\b", " cloudy "),
        (r"\bpuzhukkam\b|\beerapatham\b", " humidity "),
        (r"\bkudai\b", " umbrella "),
        (r"\bveyil\b|\bsoodu\b", " hot "),
        (r"\bkulir\b", " cold "),
        (r"\bkaatru\b|\bkaathu\b", " wind "),
        (r"\bvaanilai\b|\bvanilai\b", " weather "),
        (r"\bvanakkam\b", " hello "),
        (r"\b(?:eppadi|varuma|peyyuma|irukku|irukkuma|sollu|venduma)\b", " "),
    ),
    "kn": (
        (r"\bivattu\b|\bivathu\b", " today "),
        (r"\bnaale\b|\bnaaleg\b", " tomorrow "),
        (r"\bnaadiddu\b", " day after tomorrow "),
        (r"\bmale\b", " rain "),
        (r"\bgudugu\b|\bminchu\b", " thunderstorm "),
        (r"\bmoda\b", " cloudy "),
        (r"\bthevamsha\b", " humidity "),
        (r"\bchatri\b", " umbrella "),
        (r"\bbisilu\b|\bseke\b", " hot "),
        (r"\bchali\b", " cold "),
        (r"\bgaali\b", " wind "),
        (r"\bhavamana\b", " weather "),
        (r"\bnamaskara\b", " hello "),
        (r"\b(?:hege|hegide|hegire|hegidda|ide|barutta|baruthe|heli|beka)\b", " "),
    ),
    "ml": (
        (r"\binnu\b", " today "),
        (r"\bnaale\b|\bnaalathe\b", " tomorrow "),
        (r"\bmazha\b", " rain "),
        (r"\bidi\b|\bminnal\b", " thunderstorm "),
        (r"\bmegham\b", " cloudy "),
        (r"\beerppam\b", " humidity "),
        (r"\bkuda\b", " umbrella "),
        (r"\bchoodu\b", " hot "),
        (r"\bthanuppu\b", " cold "),
        (r"\bkaattu\b", " wind "),
        (r"\bkalavastha\b|\bkaalavastha\b", " weather "),
        (r"\b(?:engane|undo|peyumo|peyyumo|parayoo|veno)\b", " "),
    ),
}

_COMPILED_MARKERS = {
    lang: [re.compile(p, re.IGNORECASE) for p in pats]
    for lang, pats in _MARKERS.items()
}


def detect_codemix(text):
    """Return 'te'/'hi'/'ta'/'kn'/'ml' if text looks like Romanized mixed-language input."""
    if not text or not any(ch.isascii() and ch.isalpha() for ch in text):
        return None
    # Skip if non-Latin script is already present (handled by script detector)
    if any(ord(ch) > 127 for ch in text):
        return None

    lowered = text.lower()
    # Avoid false positives on pure short English phrases like "la" / "me" / "hi"
    scores = {}
    for lang, patterns in _COMPILED_MARKERS.items():
        hits = sum(1 for pat in patterns if pat.search(lowered))
        if hits:
            scores[lang] = hits

    if not scores:
        return None

    best_lang, best_hits = max(scores.items(), key=lambda kv: kv[1])
    # Require a strong match so normal English sentences don't misfire
    if best_lang == "hi" and best_hits == 1 and re.search(r"\bme\b", lowered):
        if not any(pat.search(lowered) for pat in _COMPILED_MARKERS["hi"][:-1]):
            return None
    if best_lang == "te" and best_hits == 1 and re.search(r"\b(?:lo|undi|unda)\b", lowered):
        # "<city> lo weather" is unambiguously Tenglish when preceded by a non-English/place word
        m = re.search(r"\b([a-z]{3,})\s+lo\b", lowered)
        if not m or m.group(1) in _NON_CITY:
            return None
    if best_lang == "ta" and best_hits == 1 and re.search(r"\bla\b", lowered):
        m = re.search(r"\b([a-z]{3,})\s+la\b", lowered)
        if not m or m.group(1) in _NON_CITY:
            return None
    if best_lang == "kn" and best_hits == 1 and re.search(r"\b(?:n|h)?alli\b", lowered):
        m = re.search(r"\b([a-z]{3,})\s+(?:n|h)?alli\b", lowered)
        if not m or m.group(1) in _NON_CITY:
            return None
    if best_lang == "ml" and best_hits == 1 and re.search(r"\bil\b", lowered):
        m = re.search(r"\b([a-z]{4,})\s+il\b", lowered)
        if not m or m.group(1) in _NON_CITY:
            return None
    return best_lang


def fix_city_spelling(name):
    """Map common misspelled/nicknamed Indian city names to standard spelling."""
    if not name:
        return name
    key = re.sub(r"\s+", " ", name.strip().lower())
    return CITY_ALIASES.get(key, name)


def normalize_codemix(text, lang):
    """Convert Romanized mixed-language text into clean English keywords + 'in <City>'."""
    out = text
    # 1) Convert "<city> lo/mein/la/nalli/il" -> "in <City>" BEFORE stripping words
    for post_pat in _POSTPOSITIONS.get(lang, ()):
        def _repl(match):
            word = match.group(1)
            if word.lower() in _NON_CITY:
                return match.group(0)
            return f"in {fix_city_spelling(word)} "
        out = re.sub(rf"\b([A-Za-z][A-Za-z'-]{{2,}})\s+{post_pat}", _repl, out, flags=re.IGNORECASE)

    # 2) Fix standalone misspelled Indian city names anywhere in the sentence
    for alias, canonical in CITY_ALIASES.items():
        if re.search(rf"\b{re.escape(alias)}\b", out, flags=re.IGNORECASE):
            out = re.sub(rf"\b{re.escape(alias)}\b", canonical, out, flags=re.IGNORECASE)

    # 3) Replace Romanized day/weather/question keywords with English equivalents
    for pat, replacement in _WORD_MAP.get(lang, ()):
        out = re.sub(pat, replacement, out, flags=re.IGNORECASE)

    return re.sub(r"\s+", " ", out).strip()
