import difflib
import re
import threading
import time
from datetime import datetime

import requests


# 1. Convert weather codes into descriptions
WEATHER_CODES = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    56: "Light freezing drizzle",
    57: "Dense freezing drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    66: "Light freezing rain",
    67: "Heavy freezing rain",
    71: "Slight snowfall",
    73: "Moderate snowfall",
    75: "Heavy snowfall",
    77: "Snow grains",
    80: "Slight rain showers",
    81: "Moderate rain showers",
    82: "Violent rain showers",
    85: "Slight snow showers",
    86: "Heavy snow showers",
    95: "Thunderstorm",
    96: "Thunderstorm with hail",
    99: "Thunderstorm with heavy hail",
}


def get_weather_description(code):
    return WEATHER_CODES.get(code, "Unknown weather condition")


class WeatherAPIError(Exception):
    """Raised when the weather service cannot be reached."""


def request_json(url, params, retries=3, timeout=20, headers=None):
    """GET a URL and return JSON. Retries on slow/failed connections
    instead of crashing the whole program."""
    last_error = None
    for attempt in range(retries):
        try:
            response = requests.get(url, params=params, headers=headers,
                                    timeout=timeout)
            response.raise_for_status()
            return response.json()
        except (requests.exceptions.ConnectionError,
                requests.exceptions.Timeout) as error:
            last_error = error
            if attempt < retries - 1:
                time.sleep(1.5)          # wait a little, then try again
        except requests.exceptions.RequestException as error:
            raise WeatherAPIError(f"Weather service error: {error}")
    raise WeatherAPIError(
        "Could not connect to the weather service (connection timed out). "
        "Please check your internet connection, turn off VPN/proxy if you use "
        "one, and try again.")


# 2. Get coordinates of a city, town OR village
def _build_location(name, latitude, longitude, full_name):
    return {"name": name, "latitude": latitude,
            "longitude": longitude, "full_name": full_name}


def _score(result, hints, name):
    """Pick the best match when many places share a name (common for villages)."""
    area = " ".join(str(result.get(k, "")) for k in
                    ("admin1", "admin2", "admin3", "admin4", "country")).lower()
    score = 0
    for h in hints:
        if not h:
            continue
        if len(h) <= 2:
            if re.search(rf"\b{re.escape(h)}\b", area):
                score += 10
        elif h in area:
            score += 10                                     # district/state matches
    if result.get("name", "").lower() == name.lower():
        score += 5                                          # exact name
    score += min(result.get("population") or 0, 10_000_000) / 10_000_000
    return score


def _nominatim_variants(place):
    """Generate spacing variants for dotted initials like 'S.Bandapalli' <-> 'S. Bandapalli'."""
    variants = [place]
    spaced = re.sub(r"\b([A-Za-z])\.(?=[A-Za-z])", r"\1. ", place)
    if spaced != place:
        variants.append(spaced)
    no_dot = re.sub(r"\b([A-Za-z])\.\s*", r"\1 ", place)
    no_dot = re.sub(r"\s+", " ", no_dot).strip()
    if no_dot not in variants:
        variants.append(no_dot)
    return variants


def _format_nominatim_place(item, fallback):
    addr = item.get("address") or {}
    name = item.get("name") or item.get("display_name", fallback).split(",")[0].strip()
    mandal_raw = addr.get("county") or addr.get("suburb") or addr.get("town") or addr.get("city_district") or ""
    if mandal_raw and mandal_raw.lower() != name.lower():
        low = mandal_raw.lower()
        mandal = mandal_raw if ("mandal" in low or "taluk" in low) else f"{mandal_raw} Mandal"
    else:
        mandal = ""
    dist_raw = addr.get("state_district") or ""
    district = (re.sub(r"\s+district$", "", dist_raw, flags=re.IGNORECASE) + " District") if dist_raw else ""
    pieces = [name, mandal, district, addr.get("state")]
    full_name = ", ".join(dict.fromkeys(x for x in pieces if x)) or item.get("display_name", fallback)
    return _build_location(name, float(item["lat"]), float(item["lon"]), full_name)


def _search_nominatim(place):
    """Backup search in OpenStreetMap - it knows many small villages and
    hamlets that the main geocoder does not."""
    for query in _nominatim_variants(place):
        try:
            data = request_json(
                "https://nominatim.openstreetmap.org/search",
                {"q": query, "format": "jsonv2", "addressdetails": 1, "accept-language": "en", "limit": 1},
                headers={"User-Agent": "weather-chatbot-internship/1.0"},
            )
        except WeatherAPIError:
            return None
        if data:
            return _format_nominatim_place(data[0], place)
    return None


def _geocode(name, hints, require_hint=False):
    """Search the main geocoder; returns a location dict or None."""
    url = "https://geocoding-api.open-meteo.com/v1/search"
    params = {"name": name, "count": 10, "language": "en", "format": "json"}
    results = request_json(url, params).get("results") or []
    if not results:
        return None

    best = max(results, key=lambda r: _score(r, hints, name))
    if require_hint and _score(best, hints, name) < 10:
        return None                      # no district/state match -> don't guess

    best_name = str(best.get("name") or "").lower()
    low_name = name.lower()
    if low_name not in best_name and best_name not in low_name:
        if difflib.SequenceMatcher(None, low_name, best_name).ratio() < 0.65:
            return None

    pieces = [best["name"], best.get("admin2"), best.get("admin1"),
              best.get("country")]
    full_name = ", ".join(dict.fromkeys(x for x in pieces if x))
    return _build_location(best["name"], best["latitude"],
                           best["longitude"], full_name)


def get_coordinates(place):
    """place can be a city, town or village. For villages with common names,
    add the district/state: 'Kothapalli, Chittoor' or 'Kothapalli Chittoor'."""
    parts = [p.strip() for p in place.split(",") if p.strip()]
    if not parts:
        return None
    name, hints = parts[0], [p.lower() for p in parts[1:]]

    # Normalize common Indian city spellings/former names (e.g. "Banglore"/"Bangalore" -> "Bengaluru")
    # unless the caller explicitly passed a different location hint (e.g. "Bangalore, Pakistan").
    if not hints:
        from code_mix import fix_city_spelling
        name = fix_city_spelling(name)
        place = name

    # 1. Search with the name as typed. If the user supplied a district/state
    #    after a comma (e.g. "Kothapalli, Chittoor"), require that hint to match
    #    so we don't return a different village with the same name.
    location = _geocode(name, hints, require_hint=bool(hints))
    if location:
        return location

    # 2. "kothapalli chittoor" (no comma): first word(s) = village,
    #    the rest = district/state hint. Only accepted if the hint matches.
    words = name.split()
    for k in range(len(words) - 1, 0, -1):
        location = _geocode(" ".join(words[:k]),
                            [w.lower() for w in words[k:]] + hints,
                            require_hint=True)
        if location:
            return location

    # 3. Still not found (typical for small villages) -> OpenStreetMap
    return _search_nominatim(place)


def get_coordinate_candidates(place, limit=5):
    """Return distinct matching locations as 'Village, Mandal, District, State'
    when a village name is ambiguous (skips huge unambiguous cities)."""
    if not place or "," in place:
        return []
    clean = place.strip()
    if len(clean) < 2:
        return []
    try:
        om_results = request_json(
            "https://geocoding-api.open-meteo.com/v1/search",
            {"name": clean, "count": 6, "language": "en", "format": "json"},
        ).get("results") or []
    except WeatherAPIError:
        om_results = []
    # Don't interrupt clear major cities (e.g. Hyderabad, Bengaluru, Chennai, Tirupati)
    low = clean.lower()
    for r in om_results:
        rname = str(r.get("name") or "").lower()
        if (rname == low or low in rname) and (r.get("population") or 0) >= 200_000:
            return []

    seen = {}
    for query in _nominatim_variants(clean):
        try:
            data = request_json(
                "https://nominatim.openstreetmap.org/search",
                {"q": query, "format": "jsonv2", "addressdetails": 1,
                 "countrycodes": "in", "accept-language": "en", "limit": 8},
                headers={"User-Agent": "weather-chatbot-internship/1.0"},
            )
        except WeatherAPIError:
            break
        for item in (data or []):
            if item.get("class") not in ("place", "boundary"):
                continue
            loc = _format_nominatim_place(item, clean)
            key = loc["full_name"].lower()
            if key not in seen:
                seen[key] = loc
            if len(seen) >= limit:
                return list(seen.values())
        if seen:
            break
    return list(seen.values()) if len(seen) >= 2 else []


# 3. Get weather information (today + up to 15 more days)
# If the server is refused (429), the visitor's browser downloads the data instead.
per_request = threading.local()      # .supplied = data sent by the browser, .missed = URL we need
_cache = {}                          # (lat, lon) -> (time, data)


def place_key(latitude, longitude):
    return (round(float(latitude), 3), round(float(longitude), 3))


def get_weather(latitude, longitude):
    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": latitude,
        "longitude": longitude,
        "current": ",".join([
            "temperature_2m",
            "relative_humidity_2m",
            "precipitation",
            "wind_speed_10m",
            "weather_code",
        ]),
        "daily": ",".join([
            "temperature_2m_max",
            "temperature_2m_min",
            "precipitation_probability_max",
            "wind_speed_10m_max",
            "weather_code",
        ]),
        "forecast_days": 16,   # API maximum; the "week" view shows the first 7
        "timezone": "auto",  # dates match the city's local time
    }

    key = place_key(latitude, longitude)
    supplied = getattr(per_request, "supplied", {})
    if key in supplied:
        return supplied[key]
    saved = _cache.get(key)
    if saved and time.time() - saved[0] < 600:
        return saved[1]
    try:
        data = request_json(url, params, retries=2, timeout=8)
    except WeatherAPIError:
        if saved and time.time() - saved[0] < 3600:
            return saved[1]
        per_request.missed = {"lat": latitude, "lon": longitude,
                              "url": requests.Request("GET", url, params=params).prepare().url}
        raise WeatherAPIError("The weather service is busy. Please try again in a minute.")
    _cache[key] = (time.time(), data)
    return data


# 4. Helpers to label days correctly
def day_label(index, date_str):
    """Return e.g. 'Tomorrow (Monday, 07 Dec 2026)'."""
    date = datetime.strptime(date_str, "%Y-%m-%d")
    pretty = date.strftime("%A, %d %b %Y")
    names = {0: "Today", 1: "Tomorrow", 2: "Day after tomorrow"}
    if index in names:
        return f"{names[index]} ({pretty})"
    return pretty


def show_day_forecast(weather, index):
    """Show the forecast for one day: 0 = today ... 6 = 6 days from now."""
    daily = weather["daily"]

    if index < 0 or index >= len(daily["time"]):
        print("Forecast is available only for the next 16 days.")
        return

    print("\n==========", day_label(index, daily["time"][index]), "==========")
    if index >= 7:
        print("(Long-range forecast - less accurate than the first 7 days)")
    print("Condition:", get_weather_description(daily["weather_code"][index]))
    print("Max Temperature:", daily["temperature_2m_max"][index], "°C")
    print("Min Temperature:", daily["temperature_2m_min"][index], "°C")
    print("Rain Probability:", daily["precipitation_probability_max"][index], "%")
    print("Max Wind Speed:", daily["wind_speed_10m_max"][index], "km/h")

    # For today, also show the live current conditions
    if index == 0:
        current = weather["current"]
        print("\n--- Right now ---")
        print("Temperature:", current["temperature_2m"], "°C")
        print("Humidity:", current["relative_humidity_2m"], "%")
        print("Wind Speed:", current["wind_speed_10m"], "km/h")
        print("Condition:", get_weather_description(current["weather_code"]))


def show_weekly_forecast(weather):
    print("\n========== 7 DAY FORECAST ==========")
    for i in range(min(7, len(weather["daily"]["time"]))):
        show_day_forecast(weather, i)


# 5. Understand what the user is asking for
KNOWN_WORDS = [
    "today", "tonight", "tomorrow", "overmorrow", "yesterday", "after",
    "week", "weekly", "weekend", "current", "upcoming", "coming",
    "monday", "tuesday", "wednesday", "thursday",
    "friday", "saturday", "sunday",
]

# Normal words that must NOT be "corrected" into one of the words above
PROTECTED_WORDS = {"later", "ahead", "forecast", "weather", "next", "from",
                   "days", "will", "what", "about", "after", "before",
                   "seek", "peek", "weak", "reek", "alter", "water",
                   "sunny", "sundar", "sunder", "monsoon", "could", "would",
                   "should", "whether", "heard", "heart", "need", "feel"}

# Common short forms / slang -> proper word
SLANG = {
    "tmrw": "tomorrow", "tmr": "tomorrow", "tomo": "tomorrow",
    "2morrow": "tomorrow", "2moro": "tomorrow", "2mrw": "tomorrow",
    "tom": "tomorrow", "tonite": "tonight", "2day": "today", "2nite": "tonight",
    "mon": "monday", "tue": "tuesday", "tues": "tuesday",
    "wed": "wednesday", "thu": "thursday", "thur": "thursday",
    "thurs": "thursday", "fri": "friday",
}

# "sun" and "sat" are only weekdays when not used as ordinary English words
# ("the sun is out", "I sat outside")
_NON_WEEKDAY_PREV = {
    "sun": {"the", "a", "no", "any", "hot", "bright", "afternoon", "morning",
            "evening", "summer", "winter", "direct", "in", "under", "much"},
    "sat": {"i", "we", "they", "he", "she", "you", "who", "just", "has", "have"},
}

NUMBER_WORDS = {
    "one": "1", "two": "2", "three": "3", "four": "4",
    "five": "5", "six": "6", "seven": "7", "eight": "8",
    "nine": "9", "ten": "10", "eleven": "11", "twelve": "12",
    "thirteen": "13", "fourteen": "14", "fifteen": "15", "sixteen": "16",
}

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday",
            "friday", "saturday", "sunday"]


def normalize_text(text):
    """Lowercase, expand slang, turn number words into digits and fix small
    spelling mistakes, e.g. 'tommorows weather' -> 'tomorrow weather'."""
    text = text.lower().strip()
    raw_words = re.findall(r"[a-z0-9]+", text)
    words = []
    for idx, word in enumerate(raw_words):
        prev = raw_words[idx - 1] if idx > 0 else ""
        if word == "sun" and prev not in _NON_WEEKDAY_PREV["sun"]:
            nxt = raw_words[idx + 1] if idx + 1 < len(raw_words) else ""
            if nxt not in {"out", "shine", "heat", "light", "down", "up", "is", "will"}:
                word = "sunday"
        elif word == "sat" and prev not in _NON_WEEKDAY_PREV["sat"]:
            word = "saturday"
        else:
            word = SLANG.get(word, word)
        word = NUMBER_WORDS.get(word, word)
        if len(word) >= 4 and word not in KNOWN_WORDS and word not in PROTECTED_WORDS:
            cutoff = 0.84 if len(word) <= 6 else 0.78
            match = difflib.get_close_matches(word, KNOWN_WORDS, n=1, cutoff=cutoff)
            if match:
                word = match[0]
        words.append(word)
    return " ".join(words)


def parse_request(text, weather):
    """
    Works out which day(s) the user means. Returns:
      - a list of day indexes (0 = today ... 6), e.g. [1] or [0, 1, 2],
      - "OUT"  if the day is beyond the 7-day forecast,
      - "PAST" if the user asked about a past day,
      - None   if the request was not understood.
    """
    text = normalize_text(text)
    dates = [datetime.strptime(d, "%Y-%m-%d") for d in weather["daily"]["time"]]
    total = len(dates)          # up to 16 days available
    week = min(7, total)        # "a week" = the first 7 days

    # Menu choices
    if text == "1":
        return [0]
    if text == "2":
        return [1]
    if text == "3":
        return list(range(week))

    # Past
    if (re.search(r"\byesterday\b", text)
            or re.search(r"\b\d+\s+(?:days?|weeks?|months?)\s+ago\b", text)
            or re.search(r"\b(?:days?|weeks?|months?)\s+ago\b", text)
            or re.search(r"\blast\s+(?:week|month|year|night|morning|monday|"
                         r"tuesday|wednesday|thursday|friday|saturday|sunday)\b", text)):
        return "PAST"

    # Out-of-range months / multi-week offsets
    if re.search(r"\b(?:next|following|coming)\s+month\b|\bin\s+\d+\s+months?\b", text):
        return "OUT"
    m = re.search(r"\b(?:in|after)\s+(\d+)\s+weeks?\b", text)
    if m:
        n = int(m.group(1)) * 7
        return [n] if n < total else "OUT"
    if re.search(r"\b(?:in|after)\s+a\s+week\b", text):
        return [7] if 7 < total else "OUT"

    # "in 3 days", "after 5 days", "4 days later", "2 days ahead"
    # (single day only for "in/after N days" and "N days later")
    m = (re.search(r"\b(?:in|after)\s+(\d+)\s+days?\b", text)
         or re.search(r"\b(\d+)\s+days?\s+(?:later|ahead)\b", text))
    if m:
        n = int(m.group(1))
        return [n] if n < total else "OUT"

    # "next 3 days", "coming 4 days", "3 day forecast", "for 5 days"
    # (range starting today: "7 days from today", "next 5 days", "for 3 days")
    m = (re.search(r"\b(?:next|coming|upcoming|following|for|within)\s+(\d+)\s+days?\b", text)
         or re.search(r"\b(\d+)\s+days?\s+(?:from|starting|since)\s+(?:today|now)\b", text)
         or re.search(r"\bfrom today\s+(?:to|till|until|upto|up to)\s+(\d+)\s+days?\b", text)
         or re.search(r"\b(\d+)\s+days?\s+(?:forecast|weather|outlook)\b", text))
    if m:
        n = max(1, min(int(m.group(1)), total))
        return list(range(n))

    # Weekend
    if "weekend" in text:
        idx = [i for i, d in enumerate(dates[:week]) if d.weekday() in (5, 6)]
        return idx or "OUT"

    # Specific days. "day after tomorrow" must be checked BEFORE "tomorrow"
    if re.search(r"\bday after\b|\bafter tomorrow\b|\bovermorrow\b", text):
        return [2] if 2 < total else "OUT"
    if "tomorrow" in text or re.search(r"\bnext day\b", text):
        return [1] if 1 < total else "OUT"
    if re.search(r"\b(today|tonight|now|current|currently|right now)\b", text):
        return [0]

    # Weekday names: "friday", "on monday", "next monday"
    for name in WEEKDAYS:
        if re.search(rf"\b{name}\b", text):
            idx = [i for i, d in enumerate(dates) if d.strftime("%A").lower() == name]
            if idx and idx[0] == 0 and "next" in text:
                idx = idx[1:]          # "next monday" said on a Monday = 7 days away
            return [idx[0]] if idx else "OUT"

    # Whole week
    if re.search(r"\bweek|\bweekly\b|\b7 ?-?days?\b|\bfull\s+(?:week|forecast)\b|"
                 r"\bwhole\s+week\b|\ball days\b|\bnext days\b|\bfew days\b|"
                 r"\bcoming days\b|\bupcoming days\b|\blong[- ]range\b", text):
        return list(range(week))

    # Weather-related words with no day mentioned -> assume today
    if re.search(r"weather|forecast|rain|temperature|temp|hot|cold|humid|"
                 r"wind|climate|umbrella|sunny|cloud|storm|snow|fog|sun\b", text):
        return [0]

    return None


def show_forecast(weather, request):
    if request == "OUT":
        print("I can only show the forecast for the next 16 days (today + 15 days).")
    elif request == "PAST":
        print("I can only show today's weather and upcoming days, not past days.")
    elif not request:
        print("Sorry, I did not understand. Try: today, tomorrow, day after "
              "tomorrow, in 4 days, next monday, weekend, next 3 days, "
              "or 7 day forecast.")
    elif len(request) > 1:
        print("\n========== FORECAST ==========")
        for i in request:
            show_day_forecast(weather, i)
    else:
        show_day_forecast(weather, request[0])


# 6. Pick a city out of a sentence, e.g. "weather of 7 days from today in tirupati"
TIME_WORDS = (r"today|tonight|tomorrow|overmorrow|yesterday|week|weeks|weekend|weekly|"
              r"days?|months?|now|next|coming|upcoming|following|forecast|forecasts|"
              r"weather|monday|tuesday|wednesday|thursday|friday|saturday|sunday|"
              r"morning|afternoon|evening|night|midnight|noon|after|from|later|ago|"
              r"last|please|and|or|on|in|at|for|of|to|with|the|this|that|these|those|"
              r"all|full|whole|rain|raining|rainy|rains|umbrella|drizzle|showers?|"
              r"storms?|thunderstorms?|monsoon|snow|snowy|fog|foggy|sunny|clouds?|"
              r"cloudy|temp|temperature|hot|cold|warm|cool|heat|chilly|wind|winds|"
              r"windy|breeze|humidity|humid|wear|wearing|clothes|clothing|jacket|"
              r"sweater|coat|climate|outlook|will|is|it|be|do|does|should|need|carry|"
              r"bring|take|can|could|would|tell|show|give|check|what|how|there|any|"
              r"if|are|me|my|us|you|your|our|about")
CITY_STOP_WORDS = {"the", "a", "an", "my", "this", "these", "those", "me", "us", "it",
                   "you", "your", "our", "all", "any", "some", "no", "last", "next",
                   "morning", "afternoon", "evening", "night", "noon", "midnight"}


def split_city(query):
    """Returns (query_without_city, city). city is None if no city is mentioned."""
    # Try every "in/at/for", so "at night in Delhi" or "for the next 3 days in Tirupati"
    # still finds the real city.
    for m in re.finditer(r"\b(?:in|at|for)\s+(?=([A-Za-z][A-Za-z .,'-]*))",
                         query, re.IGNORECASE):
        city_tokens = []
        for token in m.group(1).split():
            stripped = token.strip(".?!'")
            is_possessive = bool(re.search(r"'s$", stripped, flags=re.IGNORECASE))
            clean = re.sub(r"'s$", "", stripped, flags=re.IGNORECASE)
            word = clean.strip(",")
            if not word:
                break
            norm_word = normalize_text(word)
            if not norm_word or re.fullmatch(TIME_WORDS, norm_word):
                break
            city_tokens.append(clean)
            if is_possessive:
                break

        if not city_tokens or city_tokens[0].lower() in CITY_STOP_WORDS:
            continue

        city = " ".join(city_tokens).rstrip(", ")
        span_pattern = r"\b(?:in|at|for)\s+" + re.escape(city) + r"(?:'s)?\b"
        rest = re.sub(span_pattern, " ", query[m.start():], count=1, flags=re.IGNORECASE)
        rest = (query[:m.start()] + rest)
        rest = re.sub(r"\s+", " ", rest).strip()
        return rest, city

    return query, None


# Words that show a sentence is about weather / a day, even without the word "weather"
QUERY_WORDS = (r"today|tonight|tomorrow|overmorrow|yesterday|day after|week|weeks|"
               r"weekend|weekly|forecast|weather|rain|rainy|raining|umbrella|temperature|"
               r"temp|hot|cold|warm|cool|humidity|humid|wind|windy|wear|clothes|jacket|"
               r"sweater|sunny|cloud|cloudy|storm|snow|fog|drizzle|shower|month|ago|last|"
               r"monday|tuesday|wednesday|thursday|friday|saturday|sunday|\d+ days?")


def has_weather_or_day_word(text):
    """True for sentences like 'today in tirupati', 'next monday', 'in 3 days'."""
    return bool(re.search(rf"\b(?:{QUERY_WORDS})\b", normalize_text(text)))


# 7. Main program
def main():
    text = input("Enter city or village name: ").strip()

    # The user may type a whole sentence here, e.g.
    # "what is weather of 6 days from today in tirupati"
    rest, city_in_text = split_city(text)
    city = city_in_text or text
    first_query = rest if city_in_text else None

    try:
        location = get_coordinates(city)
        if not location:
            print("Place not found! Try adding the district, e.g. 'Kothapalli, Chittoor'.")
            return
        weather = get_weather(location["latitude"], location["longitude"])
    except WeatherAPIError as error:
        print(error)
        return

    print("Location:", location.get("full_name", location["name"]))

    if first_query:
        show_forecast(weather, parse_request(first_query, weather))

    print("\nAsk in your own words, for example:")
    print("  tomorrow's weather | day after tomorrow | 7 days from today")
    print("  next monday | weekend | next 3 days | 7 day forecast")
    print("  weather in Kothapalli, Chittoor tomorrow  (city or village)")
    print("Or type a number: 1 = Today, 2 = Tomorrow, 3 = 7-Day Forecast")
    print("Type 'exit' to quit.")

    while True:
        query = input("\nWhat forecast do you want? ")

        if query.lower().strip() in ("exit", "quit", "q", "bye"):
            break

        # Did the user mention a (new) city inside the sentence?
        rest, new_city = split_city(query)
        city_changed = False
        if new_city:
            try:
                new_location = get_coordinates(new_city)
                if new_location:
                    new_weather = get_weather(new_location["latitude"],
                                              new_location["longitude"])
                    location, weather = new_location, new_weather
                    city_changed = True
                else:
                    rest = query      # not a real city, treat as normal text
            except WeatherAPIError as error:
                print(error)
                continue

        if city_changed:
            print("Location:", location.get("full_name", location["name"]))

        request = parse_request(rest, weather)
        if request is None and city_changed:
            request = [0]             # only a city was given -> show today
        show_forecast(weather, request)


if __name__ == "__main__":
    main()
