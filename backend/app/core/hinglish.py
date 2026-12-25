"""Hindi script to the Hinglish spelling the code rules use, so each rule is written once (C41).

"मुझे मूंगफली से एलर्जी है" becomes "mujhe moongfali se allergy hai". Only the words the rules need
are here. Any other Hindi word is left as it is: a rule then sees a word it does not know, which
always means "unclear", never "yes".
"""

import re
import unicodedata

_WORDS = {
    # Grammar
    "mujhe": "मुझे मुझको हमें", "mera": "मेरा", "mere": "मेरे", "meri": "मेरी", "se": "से",
    "ke": "के", "ka": "का", "ki": "की", "ko": "को", "hai": "है हैं", "hoon": "हूं हूँ", "aur": "और",
    "ya": "या", "par": "पर", "lekin": "लेकिन", "nahi": "नहीं नही", "mat": "मत", "na": "ना न",
    "bina": "बिना", "sirf": "सिर्फ", "wala": "वाला", "wali": "वाली", "kuch": "कुछ", "bhai": "भाई",
    "main": "मैं", "koi": "कोई", "aap": "आप", "tum": "तुम", "hi": "ही",
    # Allergies and diet
    "allergy": "एलर्जी एलर्जि अलर्जी ऐलर्जी",
    "moongfali": "मूंगफली मुंगफली मूगफली मूंगफलियां मूंगफलियों",
    "doodh": "दूध", "dahi": "दही", "paneer": "पनीर", "ghee": "घी", "makkhan": "मक्खन",
    "anda": "अंडा अण्डा अन्डा", "ande": "अंडे अण्डे अन्डे अंडों", "kaju": "काजू", "badam": "बादाम",
    "akhrot": "अखरोट", "pista": "पिस्ता", "jhinga": "झींगा झिंगा झींगे झींगों",
    "machli": "मछली मछलियों", "gehun": "गेहूं", "maida": "मैदा", "atta": "आटा", "soya": "सोया",
    "veg": "वेज", "shakahari": "शाकाहारी", "jain": "जैन",
    # Limits
    "andar": "अंदर अन्दर", "rupaye": "रुपये रुपए रूपये रुपया", "tak": "तक", "zyada": "ज्यादा",
    "kam": "कम", "minute": "मिनट", "ek": "एक", "do": "दो", "teen": "तीन", "char": "चार",
    "paanch": "पांच", "chhe": "छह छः", "saat": "सात", "aath": "आठ", "nau": "नौ", "sau": "सौ",
    "hazaar": "हजार", "dhai": "ढाई", "dedh": "डेढ", "saade": "साढे",
    # Ordering and consent
    "order": "ऑर्डर आर्डर", "chahiye": "चाहिए चाहिये", "bhej": "भेज", "bhejo": "भेजो", "mangwa": "मंगवा",
    "laga": "लगा", "dikhao": "दिखाओ", "kahan": "कहां", "kab": "कब", "kya": "क्या",
    "haan": "हां", "ji": "जी", "theek": "ठीक", "bilkul": "बिल्कुल बिलकुल", "kar": "कर",
    "ruko": "रुको", "rehne": "रहने",
    "pehla": "पहला पहली पहले", "dusra": "दूसरा दूसरी दूसरे", "teesra": "तीसरा तीसरी तीसरे",
}  # fmt: skip
_SPELLINGS = {"alergy": "allergy", "alergi": "allergy", "allergi": "allergy",
              "elergy": "allergy", "alergic": "allergic",
              "allergc": "allergic", "alerjic": "allergic", "allerjic": "allergic",
              "allergik": "allergic", "alergik": "allergic"}  # fmt: skip
_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_NUKTA, _CHANDRABINDU, _ANUSVARA = "\u093c", "\u0901", "\u0902"


def same_letters(text: str) -> str:
    """One spelling for letters people type in two ways: ज़ and ज, हाँ and हां."""
    text = unicodedata.normalize("NFD", text).replace(_NUKTA, "")
    return unicodedata.normalize("NFC", text).replace(_CHANDRABINDU, _ANUSVARA)


_ROMAN = {same_letters(hindi): roman for roman, all_ in _WORDS.items() for hindi in all_.split()}
_TOKEN = re.compile(r"[\u0900-\u0963\u0970-\u097f]+|[a-z]+")


def romanize(text: str) -> str:
    """Lower case, with known Hindi words and digits in Latin letters. English is unchanged."""
    text = text.lower()
    if re.search(r"[\u0900-\u097f]", text):
        text = re.sub(r"[\u0900-\u097f\u200c\u200d]+", lambda m: same_letters(m.group()), text)
        text = text.replace("\u200c", "").replace("\u200d", "").translate(_DIGITS)
        text = text.replace("\u0964", ".")  # the Hindi full stop
    return _TOKEN.sub(lambda m: _ROMAN.get(m.group()) or _SPELLINGS.get(m.group(), m.group()), text)


# One of these is enough: they are not English, and not in any dish or restaurant name.
_HINGLISH = set(
    "hai hain hoon kuch mujhe mera mere meri chahiye chahie bhejo bhej mangwa mangwao dikhao dikha "
    "batao bataiye haan haanji nahi nahin kya kaise kahan kaunsa kaunsi konsa kitna kitne andar "
    "sirf bina wala wali karo kardo khana khani khane aap tum bilkul theek thik accha acha zyada "
    "ruko rehne pehla pehli dusra dusri doosra doosri teesra teesri".split()
)
# Also English, or in a dish name ("Paneer ka Salan"): two different ones are needed.
_MAYBE = set("ke ka ki se ko ek teen aur mein par kar lo bhai yaar mat".split())


def is_hinglish(text: str) -> bool:
    """Is this message in Hindi or Hinglish? Only picks the language of replies written by code."""
    if re.search(r"[\u0900-\u097f]", text):
        return True
    words = set(re.findall(r"[a-z]+", text.lower()))
    return (
        bool(words & _HINGLISH)
        or len(words & _MAYBE) >= 2
        or bool(re.search(r"\bse al+erg", text.lower()))
    )
