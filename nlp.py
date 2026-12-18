"""Local English / Roman Hindi extraction for synthetic case walkthroughs."""
import json
import re
import unicodedata
from difflib import get_close_matches
from pathlib import Path

DATA = json.loads(Path(__file__).with_name("warning_signs.json").read_text(encoding="utf8"))
SIGNS = {row["id"]: row for row in DATA["signs"]}
LABELS = {key: row["title"] for key, row in SIGNS.items()}
LABELS.update({key: row[0] for key, row in DATA["topics"].items()})
LABELS.update(bleed="Bleeding", swelling="Swelling", temp="Fever or chills")

# Do not split on "par" because "chehre par sujan" is one phrase.
BREAK = re.compile(r"[,;!?\n]|\.(?!\d)|\b(?:but|lekin|magar|aur|and|also|bas)\b|(?<=nahi hai) par\b", re.I)
TIME = re.compile(r"\b(?:since (?:yesterday(?: morning| evening)?|last night|this morning|today|last week)|"
                  r"kal(?: raat| subah| shaam)? se|(?:aaj )?(?:subah|shaam|raat) se|"
                  r"(?:for )?(?:\d+|two|three|do|teen) (?:days?|hours?|minutes?|din|ghante|hafte)(?: se)?|"
                  r"today|yesterday|this morning|last night|aaj|abhi)\b", re.I)
TREND = re.compile(r"\b(?:getting worse|worsening|got worse|worse|more than yesterday|increasing|increased|"
                   r"badh (?:gaya|gayi|raha|rahi|gya)|badhta ja|badhti ja|jyada ho gaya)\b")
SEVERE = re.compile(r"\b(?:severe|unbearable|worst|intense|very bad|bahut tez|bahut zyada|tez|bahut dard)\b")
PERSIST = re.compile(r"\b(?:will not go away|won't go away|does not stop|has not gone away|"
                     r"persistent|constant|lagatar|kam nahi ho raha|ruk nahi raha)\b")
TEMP = re.compile(r"(?<![\d.])(\d{2,3}(?:\.\d+)?)\s*°?\s*(celsius|fahrenheit|c|f)\b", re.I)
BP = re.compile(r"\b(\d{2,3})\s*(?:/|over)\s*(\d{2,3})\b",re.I)


def normalize(text):
    text = unicodedata.normalize("NFKC", text).lower().replace("’", "'").replace("-", " ")
    text = text.replace("can't ", "cannot ").replace("can't", "cannot").replace("won't", "will not")
    text = re.sub(r"\b(?:nhi|nahin|nai)\b","nahi",text)
    text = re.sub(r"\b(?:bohot|bohat|bahot|bhut|bahoot)\b","bahut",text)
    text = re.sub(r"\b(?:jyada|zyada|zada)\b","zyada",text)
    text = re.sub(r"\b(?:sirr|sarr)\b","sar",text)
    text = re.sub(r"\b(sar|sir|pet) (?:me|mein) (?:thoda|halka|halka sa|thoda sa) (?:sa )?dard\b",r"\1 mein dard",text)
    return " ".join(text.split())


# Longest match within a concept prevents duplicate mentions like "high temperature".
LEXICON = {key: row["cues"] for key, row in SIGNS.items()}
LEXICON.update({key: row[1:] for key, row in DATA["topics"].items()})
PATTERNS = {}
SPELLINGS = {}
for key, cues in LEXICON.items():
    phrases = sorted({normalize(p).replace(" and ", " & ") for p in cues}, key=len, reverse=True)
    PATTERNS[key] = re.compile(r"(?<!\w)(?:" + "|".join(map(re.escape,phrases)) + r")(?!\w)")
    for phrase in phrases:
        if phrase.isalpha() and len(phrase) >= 5:
            SPELLINGS[phrase] = key


def is_denied(before, after):
    # Negation is scoped to the mention. Never discard an entire sentence containing "no".
    prefix = re.search(r"(?:^|\s)(?:no|without|denies|don't have|do not have|not having|no sign of|or no|no longer have)\s*$", before)
    suffix = re.match(r"^\s*(?:nahi(?: hai| tha| thi| ho raha| ho rahi)?|absent)(?:\s*$|\s+par\b)", after)
    # "no fever or chills" shares the negation. Restrict this to a short list.
    coordinated = re.search(r"\bno (?:fever|chills|headache|chest pain|bleeding|dizziness) or $", before)
    return bool(prefix or suffix or coordinated)


def extract(text):
    """Return structured mentions with supporting words, polarity and local timing."""
    mentions, readings, times = [], [], []
    text = re.sub("feeling hot and cold", "feeling hot & cold", text, flags=re.I)
    for segment in BREAK.split(text):
        clause = normalize(segment)
        if not clause:
            continue
        when = TIME.search(segment)
        onset = when.group() if when else ""
        if onset:
            times.append(onset)
        modifiers = []
        if TREND.search(clause) and not re.search(r"\b(?:not getting worse|not worse|nahi badh)\b",clause):
            modifiers.append("worsening")
        if SEVERE.search(clause):
            modifiers.append("severe")
        if PERSIST.search(clause):
            modifiers.append("persistent")
        occupied = []
        for key, pattern in PATTERNS.items():
            for match in pattern.finditer(clause):
                before, after = clause[:match.start()], clause[match.end():]
                denied = is_denied(before,after)
                # In 'no chest pain' the symptom is denied. In 'cannot breathe'
                # the negative word is part of the symptom itself.
                occupied.append(match.span())
                mentions.append(dict(id=key,label=LABELS[key],phrase=match.group(),
                                     polarity="denied" if denied else "reported",onset=onset,
                                     modifiers=modifiers, method="phrase"))
        # Character similarity suggests a spelling correction, never an all-clear.
        for match in re.finditer(r"\b[a-z]{5,30}\b", clause):
            if any(a <= match.start() < b for a,b in occupied):
                continue
            word = match.group()
            close = get_close_matches(word, SPELLINGS, n=1, cutoff=0.84)
            if not close or word == close[0]:
                continue
            key = SPELLINGS[close[0]]
            mentions.append(dict(id=key,label=LABELS[key],phrase=word,polarity="possible",
                                 onset=onset,modifiers=modifiers,method="spelling",suggestion=close[0]))
        for match in TEMP.finditer(clause):
            readings.append(dict(kind="temperature",value=float(match[1]),unit=match[2][0].upper(),raw=match.group()))
        for match in BP.finditer(clause):
            readings.append(dict(kind="bp",top=int(match[1]),bottom=int(match[2]),raw=match.group()))
        if not TEMP.search(clause) and re.search(r"\b(?:temp|temperature)\b",clause):
            reading = re.search(r"\b\d{2,3}(?:\.\d+)?\b",clause)
            if reading:
                readings.append(dict(kind="unknown_unit",raw=reading.group()))
    trend = bool(TREND.search(normalize(text))) and not re.search(r"not getting worse|not worse|nahi badh",normalize(text))
    return {"mentions":mentions,"readings":readings,"times":times,"worse":trend}
