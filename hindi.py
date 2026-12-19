"""Small, local Devanagari vocabulary for the existing Roman Hindi cue bank."""
import re
import unicodedata

# Preserve unknown words instead of guessing a translation. Keep the original
# string in the report. Canonical forms below are only used for matching.
_WORDS = """
हाँ हां हाँजी हा haan
नहीं नही ना nahi
जी ji
और aur
लेकिन मगर किंतु परंतु lekin
पर par
भी bhi
में मे mein
से se
मुझे मुझको mujhe
मेरे मेरा मेरी mere
है हैं हूं हूँ hai
था tha
थी thi
हो ho
रहा raha
रही rahi
रहे rahe
हुआ hua
हुई हुईं hui
गया gaya
गई गयी gayi
गए गये gaye
आ aa
अब ab
बिल्कुल bilkul
शायद shayad
अभी abhi
आज aaj
कल kal
सुबह subah
रात raat
शाम shaam
दिन दिनों din
घंटे घण्टे घंटों घंटा ghante
मिनट मिनटों minutes
हफ्ते हफ़्ते हफ्तों सप्ताह hafte
एक ek
दो do
तीन teen
चार chaar
पाँच पांच paanch
बार baar
हर har
रोज रोज़ रोजाना रोज़ाना roz
कभी kabhi
सिर सर sir
सिरदर्द सरदर्द sirdard
दर्द dard
दुख dukh
दुखता dukhta
फट phat
तेज़ तेज tez
बहुत bahut
ज्यादा ज़्यादा अधिक zyada
हल्का हलकी हल्की halka
थोड़ा थोडा थोड़ी thoda
सा sa
कम kam
मध्यम moderate
लगातार lagatar
बढ़ बढ badh
बढ़ता badhta
बढ़ती badhti
बढ़ा बढ़ी badha
जा ja
बुखार बुख़ार फीवर bukhar
ठंड thand
लग lag
कंपकंपी कपकपी कंपकपी kapkapi
उल्टी उल्टियां उल्टियाँ उलटी वॉमिटिंग ulti
जैसा जैसी जेसा jaisa
फील feel
मतली मितली जीमिचलाना nausea
मिचला michla
पानी paani
रुक ruk
रुकता rukta
कमजोरी कमज़ोरी कमजोर कमज़ोर kamzori
थकान thakan
थक thak
उठ uth
पा pa
चक्कर chakkar
बेहोश behosh
बेहोशी behoshi
दौरा daura
दौरे daure
झटके jhatke
बोलने bolne
बोल bol
दिक्कत दिक़्क़त dikkat
तकलीफ तकलीफ़ takleef
मुश्किल mushkil
सांस साँस सांसें saans
फूल फूलने phool
लेने lene
ले le
सीने सीना seene
छाती chhati
दिल dil
धड़कन धडकन dhadkan
धड़क dhadak
दिख दिखाई dikh
धुंधला धुँधला धुंधली धुंध धुँधली धुन्धला dhundhla
साफ साफ़ saaf
आंखों आँखों aankhon
आंखें आँखें aankhen
के ke
आगे aage
अंधेरा andhera
चेहरा chehra
चेहरे chehre
हाथ हाथों haath
सूजन सूजना sujan
सूज suj
पैर पैरों टांग टाँग pair
पिंडली pindli
खून ख़ून रक्तस्राव ब्लीडिंग khoon
बह bah
पैड pad
भर bhar
भीग bheeg
बदबू बदबु badbu
पेट pet
टांके टाँके टांकों टाँकों taanke
खुल khul
पीप peep
घाव जख्म ज़ख्म wound
पस मवाद pus
स्तन stan
पेशाब peshab
जलन jalan
पीली peeli
पीलिया peelia
उदास udaas
उदासी udasi
घबराहट ghabrahat
मन mann
लगता lagta
खुद ख़ुद khud
को ko
बच्चे बच्ची bachche
नुकसान नुक़सान nuksan
मरना marna
चाहती chahti
जीना jeena
आवाज़ें आवाजें awaazein
सुनाई sunai
भ्रम confusion
बीपी रक्तचाप bp
हाई high
तापमान टेम्परेचर टेंपरेचर temperature
डिग्री degrees
सेल्सियस सेल्सीयस सेंटीग्रेड celsius
फारेनहाइट फॉरेनहाइट फ़ारेनहाइट fahrenheit
बटा बटे ओवर over
"""
WORDS = {}
for line in _WORDS.strip().splitlines():
    *variants, canonical = line.split()
    for variant in variants:
        WORDS[unicodedata.normalize("NFKC", variant)] = canonical

PHRASES = {
    "बी पी": "bp", "ब्लड प्रेशर": "bp", "रक्त चाप": "bp",
    "खून के बड़े थक्के": "large clots", "बड़े थक्के": "large clots",
    "भारी रक्तस्राव": "heavy bleeding",
    "याद नहीं": "unsure", "पता नहीं": "unsure", "नहीं पता": "unsure",
    "दिखाई देने में बदलाव": "vision changes", "नज़र में बदलाव": "vision changes",
    "नजर में बदलाव": "vision changes", "नज़र नहीं आ रहा": "cannot see",
    "सांस लेने में परेशानी": "trouble breathing", "साँस लेने में परेशानी": "trouble breathing",
    "सांस लेने में समस्या": "difficulty breathing", "सांस नहीं ले": "cannot breathe",
    "सीने में जकड़न": "chest tightness", "सीने में दबाव": "pressure in my chest",
    "आँखों के सामने अंधेरा": "aankhon ke aage andhera", "दोहरा दिख": "double vision",
    "एक तरफ कमजोरी": "one sided weakness", "बोलने में परेशानी": "trouble speaking",
    "एक पैर में दर्द": "pain in one leg", "घाव खुल गया": "wound opened",
    "घाव से मवाद": "wound is leaking", "पेशाब करने में दर्द": "pain passing urine",
    "खुद को चोट": "hurt myself", "बच्चे को चोट": "hurt my baby", "आत्महत्या": "suicide",
    "पेशाब लीक": "leaking urine", "पहले से ज्यादा": "getting worse",
    "बारंबार": "repeatedly", "हर दिन": "daily", "सहन नहीं": "unbearable",
}
PHRASES = {unicodedata.normalize("NFKC", k): v for k, v in PHRASES.items()}
TOKEN = re.compile(r"[\u0900-\u0963\u0970-\u097f]+")
PHRASE = re.compile("|".join(map(re.escape, sorted(PHRASES, key=len, reverse=True))))
DIGITS = str.maketrans("०१२३४५६७८९।॥", "0123456789..", "\u200c\u200d")


def canonicalize(text):
    text = text.translate(DIGITS)
    text = PHRASE.sub(lambda m: " " + PHRASES[m[0]] + " ", text)
    return TOKEN.sub(lambda m: " " + WORDS.get(m[0], m[0]) + " ", text)
