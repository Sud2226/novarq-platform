"""Rule-based topic classification (English, Hindi, Marathi). Deterministic, so scores are reproducible."""
from __future__ import annotations

import re
import unicodedata

# key: (label, relevance to the brand 0-100, shareability 0-100, keywords)
CATEGORIES: dict[str, tuple[str, int, int, list[str]]] = {
    "memories_80s": ("1980s Indian memories", 85, 70, ["1980s", "80s"]),
    "memories_90s": ("1990s childhood memories", 95, 85, ["1990s", "90s", "90s kids", "नब्बे के दशक"]),
    "nostalgia_2000s": ("2000s nostalgia", 95, 85, ["2000s", "y2k", "early 2000s"]),
    "advertisements": ("Old Indian advertisements", 90, 85, ["advertisement", "jingle", "old ad", "tv ad", "commercial", "विज्ञापन", "जाहिरात"]),
    "brands": ("Forgotten Indian brands", 90, 80, ["gold spot", "campa cola", "rasna", "nirma", "parle", "thums up", "hmt", "amul", "bajaj chetak", "ambassador car"]),
    "bollywood": ("Bollywood nostalgia", 75, 75, ["bollywood", "shah rukh", "salman khan", "aamir khan", "amitabh", "madhuri", "sridevi", "govinda", "kajol", "hindi film", "ddlj", "sholay", "फिल्म", "चित्रपट"]),
    "television": ("Old television serials", 90, 80, ["doordarshan", "tv series", "tv serial", "serial", "shaktimaan", "ramayan", "mahabharat", "sitcom", "kbc", "kaun banega crorepati", "धारावाहिक", "मालिका"]),
    "music": ("Classic Indian songs", 80, 75, ["song", "singer", "lata mangeshkar", "kishore kumar", "mohammed rafi", "asha bhosle", "kumar sanu", "indipop", "cassette", "गाना", "गीत", "गाणे"]),
    "school": ("School and college memories", 90, 85, ["school", "college days", "tiffin", "farewell", "slam book", "exam", "स्कूल", "शाळा"]),
    "games": ("Childhood games", 90, 85, ["gilli danda", "gilli-danda", "kho-kho", "kho kho", "kabaddi", "carrom", "marbles", "ludo", "lagori", "video game", "contra", "खेल", "विटी दांडू"]),
    "festivals": ("Indian festivals and traditions", 75, 80, ["diwali", "holi", "ganesh", "ganpati", "navratri", "durga puja", "raksha bandhan", "makar sankranti", "gudi padwa", "eid", "onam", "pongal", "christmas", "new year", "दिवाली", "दिवाळी", "होली", "होळी", "गणेश", "गुढीपाडवा", "मकर संक्रांति", "मकर संक्रांत"]),
    "history": ("Historical Indian events", 80, 65, ["independence", "emergency 1975", "partition", "freedom fighter", "anniversary", "jayanti", "history of india", "इतिहास", "जयंती", "जयंती"]),
    "technology": ("Old technology and gadgets", 80, 75, ["nokia", "blackberry", "walkman", "orkut", "pager", "telegram service", "std booth", "vcr", "cyber cafe", "dial-up", "landline", "keypad phone"]),
    "cricket": ("Cricket nostalgia", 70, 80, ["cricket", "sachin", "tendulkar", "dravid", "ganguly", "sehwag", "dhoni", "kapil dev", "world cup", "ipl", "test match", "odi", "t20", "ind vs", "vs ind", "bcci", "agarkar", "क्रिकेट"]),
    "personalities": ("Famous personalities", 75, 65, ["kalam", "vajpayee", "rajkumar", "bal thackeray", "birthday", "जन्मदिन", "वाढदिवस"]),
    "then_now": ("Past and present comparisons", 90, 85, ["then and now", "before and after", "used to be"]),
    "regional": ("Regional Indian culture", 80, 70, ["folk", "tamil", "bengali", "punjabi", "gujarati", "malayalam", "telugu", "kannada"]),
    "maharashtra": ("Marathi and Maharashtra nostalgia", 95, 80, ["marathi", "maharashtra", "mumbai", "bombay", "pune", "nagpur", "vada pav", "local train", "dada kondke", "laxmikant berde", "ashok saraf", "pu la deshpande", "मराठी", "महाराष्ट्र", "मुंबई", "पुणे", "वडापाव"]),
    "other": ("Other", 25, 40, []),
}
# Current topics in these categories can be tied to a memory, but are not nostalgia by themselves.
CONTEMPORARY = {"bollywood", "cricket", "music", "festivals", "personalities", "regional", "maharashtra", "school"}
ORDER = ["advertisements", "brands", "technology", "games", "television", "then_now", "memories_80s", "memories_90s", "nostalgia_2000s",
         "festivals", "cricket", "maharashtra", "history", "music", "bollywood", "school", "personalities", "regional"]
FACT_CATEGORY = {"bollywood": "movies", "television": "television", "music": "music", "games": "games", "technology": "technology",
                 "maharashtra": "mumbai", "advertisements": "brands", "brands": "brands", "cricket": "cricket", "festivals": "festivals",
                 "history": "history", "school": "childhood", "memories_80s": "childhood", "memories_90s": "childhood", "nostalgia_2000s": "childhood"}

SENSITIVE = {
    "death or tragedy": ["death", "dies", "died", "dead", "killed", "murder", "suicide", "funeral", "accident", "crash", "stampede", "blast", "terror", "attack", "rape", "assault", "earthquake", "flood", "निधन", "मृत्यु", "मृत्यू", "हत्या", "दुर्घटना", "अपघात"],
    "politics or conflict": ["election", "bjp", "congress party", "shiv sena", "riot", "protest", "war", "communal", "caste", "चुनाव", "निवडणूक"],
    "crime or court case": ["arrest", "scam", "court", "fir ", "police case", "cyberattack", "गिरफ्तार", "अटक"],
    "adult or gambling": ["porn", "sex", "satta", "betting", "lottery", "matka", "सट्टा"],
}


def words_only(text: str) -> str:
    """Letters, digits and vowel signs. Python's \\w drops Devanagari vowel signs, which would garble Hindi and Marathi."""
    return "".join(ch if ch in "-&'" or unicodedata.category(ch)[0] in "LNM" else " " for ch in text)


def normalise(title: str) -> str:
    return normalise_long(title)[:200] or "untitled"


def _has(text: str, word: str) -> bool:
    w = word.casefold().strip()
    if w.isascii():
        return re.search(rf"(?<![a-z0-9]){re.escape(w)}(?![a-z0-9])", text) is not None
    return w in text


def classify(title: str, context: str = "") -> dict:
    """category, nostalgia flag, era and a sensitivity reason. The title decides first; context only fills gaps."""
    t, ctx = unicodedata.normalize("NFKC", title).casefold(), unicodedata.normalize("NFKC", context).casefold()
    category = next((c for c in ORDER if any(_has(t, k) for k in CATEGORIES[c][3])), None)
    category = category or next((c for c in ORDER if any(_has(ctx, k) for k in CATEGORIES[c][3])), "other")
    era = ""
    m = re.search(r"\b(19[4-9]\d|20[01]\d)\b", t)
    if m and int(m.group(1)) <= 2017:
        era = f"{m.group(1)[:3]}0s"
    elif category == "memories_80s":
        era = "1980s"
    elif category == "memories_90s":
        era = "1990s"
    elif category == "nostalgia_2000s":
        era = "2000s"
    nostalgia = category != "other" and (category not in CONTEMPORARY or bool(era))
    both = f"{t} {ctx}"
    sensitive = next((why for why, words in SENSITIVE.items() if any(_has(both, w) for w in words)), "")
    return {"category": category, "nostalgia": nostalgia, "era": era, "sensitive_reason": sensitive}


def label(category: str) -> str:
    return CATEGORIES.get(category, CATEGORIES["other"])[0]


def normalise_long(text: str) -> str:
    return " ".join(words_only(unicodedata.normalize("NFKC", text or "").casefold().lstrip("#")).split())
