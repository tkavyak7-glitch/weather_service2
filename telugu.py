"""Understand Telugu questions by turning Telugu words into the English
keywords the rest of the chatbot already understands."""

import re

_TELUGU = re.compile(r"[\u0C00-\u0C7F]")
_DIGITS = str.maketrans("౦౧౨౩౪౫౬౭౮౯", "0123456789")


def is_telugu(text):
    return bool(_TELUGU.search(text))


# (pattern, English replacement) - applied in this order
RULES = [
    # "in 3 days" / "after 3 days" / "next 3 days"
    (r"(\d+)\s*రోజుల?\s*తర్వాత", r" in \1 days "),
    (r"(\d+)\s*రోజుల్లో", r" in \1 days "),
    (r"(\d+)\s*రోజు(?:ల|లు)?", r" next \1 days "),
    # months
    (r"(?:వచ్చే|రాబోయే|రాబోవు)\s*నెల\S*", " next month "),
    # weekdays, weekend, week
    (r"సోమవార\S*", " monday "), (r"మంగళవార\S*", " tuesday "),
    (r"బుధవార\S*", " wednesday "), (r"గురువార\S*", " thursday "),
    (r"శుక్రవార\S*", " friday "), (r"శనివార\S*", " saturday "),
    (r"ఆదివార\S*", " sunday "), (r"వారాంత\S*", " weekend "),
    (r"వార(?:ం|ము|ాలు|ాల)", " week "),
    # days
    (r"ఎల్లుండ\S*", " day after tomorrow "),
    (r"రేప\S*", " tomorrow "),
    (r"నిన్న\S*", " yesterday "),
    (r"ఈ ?రోజు\S*|ఇవాళ\S*|ఇవాల్టి\S*|నేడు|నేటి\S*", " today "),
    (r"ఇప్పుడు\S*|ప్రస్తుత\S*", " now "),
    (r"వచ్చే|రాబోయే|రాబోవు", " next "),
    # weather topics
    (r"వర్ష\S*|వాన\S*|జల్లు\S*|తుఫాన\S*", " rain "),
    (r"గొడుగు\S*", " umbrella "),
    (r"ఉష్ణోగ్రత\S*|డిగ్రీ\S*", " temperature "),
    (r"ఎండ\S*|వేడి\S*|ఉక్క\S*", " hot "),
    (r"చలి\S*|చల్ల\S*", " cold "),
    (r"గాలి\S*|గాలులు\S*|పవన\S*", " wind "),
    (r"తేమ\S*|ఉక్కపోత\S*|చెమట\S*", " humidity "),
    (r"బట్ట\S*|దుస్తు\S*|వస్త్ర\S*|వేసుకో\S*|ధరించ\S*|జాకెట్\S*|స్వెటర్\S*", " wear "),
    (r"మేఘ\S*|మబ్బు\S*", " cloudy "),
    (r"పొగమంచు\S*", " fog "),
    (r"మంచు\S*", " snow "),
    (r"ఉరుము\S*|వడగండ్ల\S*|పిడుగు\S*", " thunderstorm "),
    (r"వాతావరణ\S*|సూచన\S*|క్లైమేట\S*|వెదర\S*|ఫోర్కాస్ట\S*", " weather "),
    (r"రెయిన\S*", " rain "),
    (r"టెంపరేచర\S*", " temperature "),
    # small talk
    (r"నమస్కార\S*|నమస్తే\S*|హలో\S*|హాయ్\S*|శుభోదయ\S*", " hello "),
    (r"ధన్యవాద\S*|థాంక్స్\S*|కృతజ్ఞత\S*", " thanks "),
    (r"(?<!\S)బై(?!\S)|వీడ్కోలు\S*", " bye "),
    (r"సాయం(?!త్ర)\S*|సహాయ\S*|ఏమి చేయగలవు|ఏం చేయగలవు|నీ పేరు|మీ పేరు", " help "),
    (r"నిజమ\S*|అవునా", " really "),
    (r"(?<!\S)(?:సరే|ఓకే|ఒకే)(?!\S)", " ok "),
]
_COMPILED = [(re.compile(p), r) for p, r in RULES]
_KEYWORD_RE = re.compile("|".join(p for p, _ in RULES))


def normalize(text):
    """'తిరుపతిలో రేపు వర్షం పడుతుందా' -> ' ... tomorrow rain ...' (English keywords)."""
    text = text.translate(_DIGITS)
    for pattern, replacement in _COMPILED:
        text = pattern.sub(replacement, text)
    return re.sub(r"\s+", " ", text).strip()


# ---------------- city extraction ----------------
_STOP_EXACT = {"ఈ", "ఆ", "ఏ", "ఏం", "ఏమి", "ఏమిటి", "ఏంటి", "అని", "నా", "మీ", "నీ", "ఎలా",
               "ఎంత", "ఉంది", "ఉందా", "ఇక్కడ", "అక్కడ", "ఇది", "అది", "మరియు", "కూడా",
               "లో", "లోని", "కు", "కి", "ను", "ని", "తర్వాత", "నెల", "ఇంకా", "మరి", "గురించి",
               "వాట్", "వాట్స్", "ఇస్", "ఇట్", "ఇన్", "ద", "ది", "ఎట్", "ఫర్", "ఆఫ్", "టు",
               "విల్", "హౌ", "వేర్", "వెన్", "వై", "టెల్", "ప్లీజ్", "అబౌట్", "కెన్", "యు",
               "షో", "గివ్", "చెక్", "క్లైమేట్", "వెదర్", "టుడే", "టుమారో", "నౌ", "దిస్",
               "దట్", "మొదలు", "అండ్", "ఆర్", "బీ", "మై", "యువర్", "అవర్"}
_STOP_STEMS = ("రోజు", "ఉదయ", "మధ్యాహ్న", "సాయంత్ర", "రాత్రి", "ఇందులో", "అందులో",
               "ఉంట", "ఉండవ", "ఉంటుం", "పడుత", "పడే", "చెప్ప", "నాకు", "నేను", "నువ్వు",
               "మీరు", "కావా", "అవుత", "గురించి", "ఎప్పుడు", "తెలుప", "తెలియ", "చూప",
               "చూడ", "ఇవ్వ", "కొంచెం", "చాలా", "ఉన్న", "ఎక్కడ", "ఇక్కడ", "అక్కడ", "కావ",
               "తర్వాత")
_EN_STOP = {"weather", "rain", "tomorrow", "today", "in", "at", "for", "the", "what", "is",
            "will", "it", "forecast", "temperature", "hot", "cold", "umbrella", "wind",
            "humidity", "wear", "should", "how", "tell", "me", "please", "help", "hi",
            "hello", "hey", "thanks", "bye", "of", "and", "on", "to", "next", "days",
            "day", "lo", "month"}
_LOCATIVE = ("లోని", "లో")
_OTHER_SUFFIX = ("కు", "కి", "ను", "ని")


def _clean(token):
    return token.strip(" .,?!'\"():;-–")


def extract_city(text):
    """Returns a place name found in a Telugu (or mixed) sentence, or None."""
    text = text.translate(_DIGITS)
    items = []                       # (base word, has "లో" suffix, is candidate)
    for raw in text.split():
        tok = _clean(raw)
        if not tok:
            continue
        if re.fullmatch(r"[A-Za-z][A-Za-z.'-]*", tok):          # English word
            items.append((tok, False, tok.lower() not in _EN_STOP))
            continue
        if tok.isdigit() or _KEYWORD_RE.search(tok):
            items.append((tok, False, False))
            continue
        base, loc = tok, False
        for suf in _LOCATIVE:
            if tok.endswith(suf) and len(tok) - len(suf) >= 2:
                base, loc = tok[:-len(suf)], True
                break
        else:
            for suf in _OTHER_SUFFIX:
                if tok.endswith(suf) and len(tok) - len(suf) >= 3:
                    base = tok[:-len(suf)]
                    break
        stop = (tok in _STOP_EXACT or base in _STOP_EXACT
                or tok.startswith(_STOP_STEMS) or base.startswith(_STOP_STEMS))
        if _KEYWORD_RE.search(base):
            stop = True
        items.append((base, loc, not stop))

    def group(end):                  # up to 3 consecutive candidate words ending at `end`
        words, i = [], end
        while i >= 0 and items[i][2] and len(words) < 3:
            words.insert(0, items[i][0])
            i -= 1
        return " ".join(words)

    # 1) a word with the "in" ending (లో), e.g. తిరుపతిలో
    for i, (_, loc, cand) in enumerate(items):
        if loc and cand:
            return group(i).title()
    # 2) otherwise the first run of unknown words (English or Telugu)
    for i, (_, _, cand) in enumerate(items):
        if cand:
            j = i
            while j + 1 < len(items) and items[j + 1][2]:
                j += 1
            return group(j).title()
    return None
