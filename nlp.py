"""Local English, Hindi and Hinglish extraction for fictional cases."""
import json
import re
import unicodedata
from difflib import get_close_matches
from pathlib import Path

from hindi import canonicalize

DATA = json.loads(Path(__file__).with_name("warning_signs.json").read_text(encoding="utf8"))
SIGNS = {row["id"]: row for row in DATA["signs"]}
LABELS = {key: row["title"] for key, row in SIGNS.items()}
LABELS.update({key: row[0] for key, row in DATA["topics"].items()})
LABELS.update(bleed="Bleeding", swelling="Swelling", temp="Fever or chills")

# Do not split on "par" because "chehre par sujan" is one phrase.
BREAK = re.compile(r"[,;!?\n]|\.(?!\d)|\b(?:but|lekin|magar|aur|and|also|bas|however|yet)\b|(?<=nahi hai) par\b", re.I)
NUMBER = r"(?:\d+|one|two|three|four|five|six|ek|do|teen|chaar|paanch)"
DURATION = re.compile(rf"\b(?:for |since |pichle )?{NUMBER} (?:days?|hours?|minutes?|weeks?|din|ghante|hafte)(?: se)?\b")
FREQUENCY = re.compile(rf"\b(?:(?:{NUMBER} (?:times?|baar)|once|twice)(?: (?:a |per )?(?:day|hour|daily))?|"
                       r"every (?:hour|day)|har (?:ghante|din)|hourly|daily|often|sometimes|repeatedly|baar baar|kabhi kabhi|roz)\b")
TIME = re.compile(r"\b(?:since (?:yesterday(?: morning| evening)?|last night|this morning|today|last week)|"
                  r"kal(?: raat| subah| shaam)? se|(?:aaj )?(?:subah|shaam|raat) se|"
                  r"(?:for )?(?:\d+|two|three|do|teen) (?:days?|hours?|minutes?|din|ghante|hafte)(?: se)?|"
                  r"today|yesterday|this morning|last night|aaj|abhi)\b", re.I)
TREND = re.compile(r"\b(?:getting worse|worsening|got worse|worse|more than yesterday|increasing|increased|"
                   r"badh (?:gaya|gayi|raha|rahi|gya)|badhta ja|badhti ja|jyada ho gaya)\b")
SEVERE = re.compile(r"\b(?:severe|unbearable|worst|intense|very bad|bahut tez|bahut zyada|tez|bahut dard)\b")
PERSIST = re.compile(r"\b(?:will not go away|won't go away|does not stop|has not gone away|"
                     r"persistent|constant|lagatar|kam nahi ho raha|ruk nahi raha)\b")
TEMP = re.compile(r"(?<![\d.])(\d{2,3}(?:\.\d+)?)\s*(?:°|degrees?)?\s*(celsius|fahrenheit|c|f)\b", re.I)
BP = re.compile(r"\b(\d{2,3})\s*(?:/|over)\s*(\d{2,3})\b",re.I)


def normalize(text):
    text = unicodedata.normalize("NFKC", text).lower().replace("’", "'").replace("-", " ")
    text = " ".join(canonicalize(text.replace("\n", "; ")).split())
    text = text.replace("can't", "cannot").replace("won't", "will not").replace("haven't", "have not")
    text = re.sub(r"\b(?:ultee|ultiyaan|ultiyan|ultiya|vomitting)\b", "ulti", text)
    text = re.sub(r"\b(?:nhi|nahin|nai)\b","nahi",text)
    text = re.sub(r"\bnahi (?:h|hain)\b", "nahi hai", text)
    # The urge to vomit describes nausea. Keep an independently asserted
    # episode of vomiting in the same utterance available for the warning rules.
    text = re.sub(r"\b(?:ulti (?:aane )?(?:jais[ai]|jes[ai]|si)|ji michla|mann machla|"
                  r"feel(?:ing)? (?:like (?:i (?:may|might|will) )?|as if i might )(?:vomiting|vomit|throwing up|throw up)|"
                  r"urge to (?:vomit|throw up))\b", "nausea", text)
    text = re.sub(r"\b(?:vomited|vomits|vomit|threw up)\b", "vomiting", text)
    text = re.sub(r"\b(?:nahi pata|pata nahi|not sure|don't know|do not know)\b", "unsure", text)
    text = re.sub(r"\b(?:saas|sans)\b(?= (?:lene|phool|nahi))", "saans", text)
    text = re.sub(r"\b(?:sir|sar) mein (?:bohot |bahut )?zyada dard\b", "sir mein bahut dard", text)
    text = re.sub(r"\b(?:seena|chati|chhaati)\b", "seene", text)
    text = re.sub(r"\bhaath(?: mein)? bahut (?:zyada )?sujan\b", "hands are very swollen", text)
    text = re.sub(r"\bchehre (?:par|pe|mein) (?:bahut )?(?:zyada )?sujan\b", "chehre par sujan", text)
    text = re.sub(r"\b(?:ek|1) pair mein (?:bahut )?sujan\b", "ek pair mein sujan", text)
    text = re.sub(r"\b(?:saans lene mein|breathing mein) (?:pareshani|problem)\b", "trouble breathing", text)
    text = re.sub(r"\b(?:sir|sar) (?:mein |me )?dukh(?:ta)?\b", "sar dukh", text)
    text = re.sub(r"\b(?:nazar|najar) mein badlav\b", "vision changes", text)
    text = re.sub(r"\b(?:bp|blood pressure) (\d{2,3}) (?:by |bata |par )?(\d{2,3})\b", r"bp \1/\2", text)
    text = re.sub(r"\b(?:bohot|bohat|bahot|bhut|bahoot)\b","bahut",text)
    text = re.sub(r"\b(?:jyada|zyada|zada)\b","zyada",text)
    text = re.sub(r"\b(?:sirr|sarr)\b","sar",text)
    text = re.sub(r"\b(sar|sir|pet|seene|chhati|stan|pair) (?:me|mein) ((?:thoda|halka|moderate)(?: sa)?) dard\b",r"\2 \1 mein dard",text)
    text = re.sub(r"\b(seene|chhati|stan|pair) (?:me|mein) ((?:bahut )?(?:tez |zyada )?)dard\b", r"\2\1 mein dard", text)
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
    prefix = re.search(r"(?:^|\s)(?:no|without|denies|don't have|do not have|not having|no sign of|or no|"
                       r"no longer have|have not|did not|didn't|not|never)(?: had| been| any| feeling| feel)?"
                       r"(?: severe| persistent| heavy)?\s*$", before)
    suffix = re.match(r"^\s*(?:(?:(?:ho|aa|bah) rah[aei] )?nahi(?: (?:tha|thi|hui|hua|(?:ho|aa|bah) rah[aei]))?|absent)"
                      r"(?:\s*$|\s+(?:par|hai|aaj|ab|kal)\b)", after)
    # "I have not stopped vomiting" and "ulti nahi ruk rahi" describe
    # persistence, not denial. Inability cues ("cannot breathe") stay intact.
    # "no fever or chills" shares the negation. Restrict this to a short list.
    coordinated = re.search(r"\bno (?:fever|chills|headache|chest pain|bleeding|dizziness) or $", before)
    return bool(prefix or suffix or coordinated)


def extract(text):
    """Return structured mentions with supporting words, polarity and local timing."""
    mentions, readings, times = [], [], []
    durations, frequencies, severities, progressions = [], [], [], []
    normalized = normalize(text).replace("feeling hot and cold", "feeling hot & cold")
    for segment in BREAK.split(normalized):
        clause = segment.strip()
        if not clause:
            continue
        duration = DURATION.search(clause)
        frequency = FREQUENCY.search(clause)
        when = TIME.search(clause) or duration
        onset = when.group() if when else ""
        if duration:
            durations.append(duration.group())
        if frequency:
            frequencies.append(frequency.group())
        first = len(mentions)
        modifiers = []
        progression = ""
        if re.search(r"\b(?:not getting worse|not worse|nahi badh|unchanged|same as before)\b",clause):
            progression = "stable"
        elif TREND.search(clause):
            progression = "worsening"
            modifiers.append(progression)
        elif re.search(r"\b(?:improving|getting better|kam ho raha|kam ho rahi)\b",clause):
            progression = "improving"
        severity = ""
        if SEVERE.search(clause) and not re.search(r"\b(?:not severe|not very bad|tez nahi)\b",clause):
            severity = "severe"
            modifiers.append("severe")
        elif re.search(r"\b(?:halka|thoda|mild|slight)\b", clause):
            severity = "mild"
        elif "moderate" in clause:
            severity = "moderate"
        elif score := re.search(r"\b(?:[0-9]|10)\s*(?:/|out of)\s*10\b", clause):
            severity = score.group()
        if PERSIST.search(clause):
            modifiers.append("persistent")
            progression = progression or "persistent"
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
        new = mentions[first:]
        for mention in new:
            mention.update(duration=duration.group() if duration else "",
                           frequency=frequency.group() if frequency else "",
                           severity=severity, progression=progression)
        # A time attached to a denied symptom must not answer onset for a
        # different concern. Standalone timing replies are still meaningful.
        if not new or any(m["polarity"] != "denied" for m in new):
            if onset:
                times.append(onset)
            if severity:
                severities.append(severity)
            if progression:
                progressions.append(progression)
        for match in TEMP.finditer(clause):
            readings.append(dict(kind="temperature",value=float(match[1]),unit=match[2][0].upper(),raw=match.group()))
        for match in BP.finditer(clause):
            if match[2] == "10" and int(match[1]) <= 10:
                continue
            readings.append(dict(kind="bp",top=int(match[1]),bottom=int(match[2]),raw=match.group(),unit="mmHg"))
        if not TEMP.search(clause) and re.search(r"\b(?:temp|temperature)\b",clause):
            reading = re.search(r"\b\d{2,3}(?:\.\d+)?\b",clause)
            if reading:
                readings.append(dict(kind="unknown_unit",raw=reading.group()))
    return dict(mentions=mentions, readings=readings, times=times, worse="worsening" in progressions,
                durations=durations, frequencies=frequencies, severities=severities,
                progressions=progressions, normalized=normalized)
