"""Offline civic-domain normalization, not general-purpose translation.
All phrases are engineering vocabulary, not additional historical complaints.
"""
import re
import unicodedata

# Policy labels are deliberately not encoded as IDs here: they are learned from the
# provided dataset. Explicit domain phrases map to common language concepts.
ALIASES = {
 "pothole damaged road": ["खड्डे", "खड्डा", "रस्त्यावर खड्डे", "रस्ता खराब", "सड़क में गड्ढे", "गड्ढे", "गड्ढा", "टूटी सड़क", "khadde", "potholes", "road crater", "broken road"],
 "footpath sidewalk damage": ["फुटपाथ", "पादचारी मार्ग", "पैदल रास्ता", "sidewalk", "footpath"],
 "pipeline leaking": ["पाईप फुटला", "पाईप गळती", "पाणी गळती", "पाइप लाइन लीक", "पाइप फट", "पाइप से पानी लीक", "pipeline leakage", "pipe burst", "water leaking", "water leak", "pipe leak", "leaking pipe", "burst pipe"],
 "water supply irregular": ["पाणी येत नाही", "पाणीपुरवठा बंद", "पाणीपुरवठा अनियमित", "पानी नहीं आ रहा", "पानी नहीं आता", "जल आपूर्ति बंद", "no water", "water shortage", "water not coming", "water supply issue", "water supply problem", "irregular water supply"],
 "contaminated water quality": ["दूषित पाणी", "गढूळ पाणी", "गंदा पानी", "दूषित जल", "dirty drinking water"],
 "garbage waste collection missed": ["कचरा उचलला नाही", "कचरा उचलत नाही", "कचरा गाडी येत नाही", "कूड़ा नहीं उठाया", "कचरा नहीं उठ रहा", "कूड़ा गाड़ी नहीं आई", "trash pickup missed", "garbage not collected"],
 "garbage open dumping litter": ["कचऱ्याचा ढीग", "कचरा टाकला", "कूड़े का ढेर", "खुले में कचरा", "rubbish dumped"],
 "blocked drainage sewage overflow": ["नाली तुंबली", "गटार तुंबले", "नाली जाम", "नाला बंद", "गंदा नाला भर गया", "clogged drain", "blocked gutter"],
 "streetlight not working": ["रस्त्यावरील दिवा बंद", "दिवे बंद", "पथदिवा बंद", "स्ट्रीट लाईट बंद", "स्ट्रीट लाइट बंद", "बत्ती नहीं जलती", "street lamp broken", "streetlight broken"],
 "exposed electrical wire hazard": ["उघडी वीज तार", "वीज तार तुटली", "जिवंत तार", "बिजली का खुला तार", "नंगी तार", "करंट लग", "live wire", "exposed wire"],
 "public health centre facility": ["आरोग्य केंद्र", "प्राथमिक आरोग्य केंद्र", "स्वास्थ्य केंद्र", "सरकारी अस्पताल सुविधा"],
 "public sanitation toilet unsafe": ["सार्वजनिक शौचालय", "सार्वजनिक स्वच्छतागृह", "सार्वजनिक शौचालय गंदा", "public toilet"],
 "delayed certificate record service": ["प्रमाणपत्र मिळाले नाही", "दाखला मिळाला नाही", "प्रमाण पत्र नहीं मिला", "जन्म प्रमाणपत्र", "certificate pending"],
 "land record correction": ["सातबारा दुरुस्ती", "जमीन नोंद दुरुस्ती", "भूमि रिकॉर्ड सुधार", "खसरा सुधार"],
 "gram panchayat service": ["ग्रामपंचायत", "ग्राम पंचायत"],
 "public park maintenance": ["उद्यान देखभाल", "बागेची देखभाल", "पार्क की देखभाल"],
 "women safety harassment": ["महिलेचा छळ", "महिला छळ", "महिला सुरक्षा", "महिला उत्पीड़न", "छेड़छाड़", "लैंगिक छळ", "यौन उत्पीड़न"],
 "child safety protection": ["बाल अत्याचार", "बाल संरक्षण", "बच्चे का शोषण", "बच्चों की सुरक्षा", "बाल शोषण"],
 "welfare scheme application delay": ["योजनेचा अर्ज प्रलंबित", "अनुदान अर्ज", "योजना का आवेदन लंबित", "पेंशन योजना"],
 "government school infrastructure": ["शाळेची इमारत", "शाळेचे छत", "सरकारी स्कूल की इमारत", "स्कूल की छत"],
 "bus stop shelter public transport": ["बस थांबा", "बस स्थानक", "बस स्टॉप", "बस स्टैंड"],
 "agricultural extension service": ["कृषी मार्गदर्शन", "शेती सल्ला", "कृषि सहायता"],
 "irrigation canal maintenance": ["सिंचन कालवा", "कालवा दुरुस्ती", "सिंचाई नहर"],
 "veterinary service access": ["पशुवैद्यकीय सेवा", "पशुवैद्य", "पशु चिकित्सक", "पशु चिकित्सा"],
 "ration shop service": ["रेशन दुकान", "धान्य दुकान", "राशन दुकान", "राशन नहीं मिला"],
 "threat immediate safety": ["जीवाला धोका", "धमकी दिली", "जान से मारने", "धमकी"],
 "local flooding storm damage": ["पूर आला", "पाणी साचले", "वादळ नुकसान", "बाढ़", "जलभराव"],
 "wrong department routing": ["चुकीचा विभाग", "गलत विभाग"],
 "repeated unresolved civic issue": ["वारंवार तक्रार", "तक्रार सुटली नाही", "बार बार शिकायत", "शिकायत हल नहीं हुई"],
 "confidential medical service": ["गोपनीय वैद्यकीय", "गोपनीय चिकित्सा", "गुप्त मेडिकल", "confidential medical"],
}
# longest phrase first, so specific phrases win over shorter ones
_PAIRS = sorted(((unicodedata.normalize("NFKC", a).casefold(), k)
                 for k, aliases in ALIASES.items() for a in aliases), key=lambda pair:-len(pair[0]))
def normalize(text):
    text=unicodedata.normalize("NFKC",text).casefold()
    text=re.sub(r"[\u200b-\u200f\ufeff]", "",text)
    for alias,concept in _PAIRS:
        text=re.sub(r"(?<!\w)"+re.escape(alias)+r"(?!\w)", " "+concept+" ", text)
    return " ".join(text.split())

def detected_language(text):
    # Distinguish likely languages; ambiguous Devanagari stays Hindi/Marathi unknown
    # internally and citizen can confirm the original language.
    if not re.search(r"[\u0900-\u097f]",text): return "English"
    mr=bool(re.search(r"आहे|आमच्या|माझ्या|पाणी|रस्ता|खड्डा|कचरा|येत|नाही|जवळ|तुंब|दिवसां|गावात|फुटला|सुटली|गाडी",text))
    hi=bool(re.search(r"नहीं|रहा|है|हमारे|पानी|सड़क|गड्ढ|कूड़|कृपया|की|गया|गंदा",text))
    return "Hindi" if hi and not mr else "Marathi"

def regional(text):
    return bool(re.search(r"[\u0900-\u097f]",text))

# Match a report about harassment of women, even when it mentions a road or transit stop.
_WOMEN_HARASSMENT = (
    r"\b(?:sexual(?:ly)?[\s-]+(?:har+a(?:ss|s)(?:ment|ed|ing)?|assault(?:ed)?|abus(?:e[ds]?|ing)|violence|exploitation|misconduct)|rape[ds]?|women['’]?s? safety|molestation|eve[\s-]teasing)\b",
    r"(?:लैंगिक|यौन)\s*(?:छळ|उत्पीड़न|उत्पीडन|शोषण|अत्याचार|हिंसा|दुर्व्यवहार)|बलात्कार|विनयभंग|छेड़छाड़|छेडछाड",
    r"\b(?:woman|women|lady|female)\b.{0,60}\b(?:harass(?:ed|es|ment|ing)?|stalk(?:ed|ing)?|molest(?:ed|ation|ing)?|eve[\s-]teas(?:ing|ed))\b",
    r"\b(?:harass(?:ed|es|ment|ing)?|stalk(?:ed|ing)?|molest(?:ed|ation|ing)?|eve[\s-]teas(?:ing|ed))\b.{0,45}\b(?:woman|women|lady|female)\b",
    r"(?:महिला|लड़की|लड़की|औरत|युवती).{0,40}(?:परेशान|छेड़छाड़|उत्पीड़न|पीछा)",
    r"(?:महिला|महिले|मुली|तरुणी).{0,40}(?:छळ|त्रास|विनयभंग|छेडछाड|पाठलाग)",
)

def women_harassment_hint(text):
    normalized = " ".join(re.sub(r"[\u200b-\u200f\ufeff]", "", unicodedata.normalize("NFKC", text).casefold()).split())
    return any(re.search(pattern, normalized) for pattern in _WOMEN_HARASSMENT)

# Short reports often contain only one usable classifier feature.
_SHORT_REPORTS = {
    "C001": r"\b(?:potholes?|pot holes?|damaged roads?|road damage|bad roads?)\b|खड्ड|गड्ढ|रस्ता खराब",
    "C003": r"\b(?:water|pipe|pipeline|tap)\b.{0,20}\b(?:leak\w*|burst|broken)\b|पाण्याची गळती|पानी बह रहा",
    "C005": r"\b(?:dirty|muddy|contaminated|smelly)\s+(?:drinking )?water\b|गंदा पानी|दूषित पाणी",
    "C006": r"\b(?:garbage|waste|trash)\s+(?:not (?:being )?(?:picked|collected)|collection|pickup)\b|कचरा उचल|कूड़ा नहीं उठ",
    "C007": r"\b(?:garbage|trash|litter|open dumping|waste dump)\b|कचरा|कूड़ा",
    "C008": r"\b(?:drains?|drainage|sewage|sewer|gutter)\b|गटार|नाली|नाला जाम",
    "C009": r"\bstreet[\s-]?(?:lights?|lamps?)\b|पथदिव|स्ट्रीट लाईट|स्ट्रीट लाइट",
    "C010": r"\b(?:live|exposed|dangling|fallen) (?:electric(?:al)? )?wires?\b",
    "C004": r"\b(?:water (?:supply|issues?|problems?|shortage|crisis|not coming)|no water|lack of water)\b|पाणीपुरवठा|पाण्याची समस्या|पानी की समस्या|पानी नहीं|पाणी येत नाही",
}

def short_report_hint(text):
    clean = " ".join(text.casefold().split())
    hits = {cid for cid, pattern in _SHORT_REPORTS.items() if re.search(pattern, clean)}
    if "C006" in hits:
        hits.discard("C007")
    if hits & {"C003", "C005"}:
        hits.discard("C004")
    if clean.strip(".!? ") in {"water","पाणी","पानी"}:
        return "C004"
    return next(iter(hits)) if len(hits) == 1 else None


def recognized_concepts(text):
    clean=normalize(text)
    return [c for c in ALIASES if c in clean]
