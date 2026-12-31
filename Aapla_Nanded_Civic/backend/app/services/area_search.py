"""Interactive place search only. No complaint data or user details sent."""
import os
import re
import time
from functools import lru_cache
from threading import Lock
import httpx
from fastapi import HTTPException

_lock = Lock()
_next = 0.0

@lru_cache(maxsize=256)
def _lookup(query):
    global _next
    with _lock:
        if time.monotonic() < _next:
            raise HTTPException(429, "Please wait a moment and search again.")
        try:
            response=httpx.get(os.getenv("AREA_SEARCH_URL","https://nominatim.openstreetmap.org/search"),
                params={"q":query,"format":"jsonv2","limit":5,"countrycodes":"in","accept-language":"en"},
                headers={"User-Agent":"AaplaNandedCivic/1.0 (interactive area search)"},timeout=6)
            response.raise_for_status()
            rows=response.json()
            return [dict(address=str(r["display_name"])[:290],lat=float(r["lat"]),lng=float(r["lon"]))
                    for r in rows if 6<float(r["lat"])<38 and 67<float(r["lon"])<99]
        except (httpx.HTTPError,ValueError,KeyError,TypeError):
            raise HTTPException(503,"Search unavailable. Pin the site manually.")
        finally:
            _next=time.monotonic()+1.05

def _key(value):
    import unicodedata
    return re.sub(r"[\s,.\-–—()_\u200b-\u200f]+","",unicodedata.normalize("NFKC",value).casefold())

@lru_cache(maxsize=1)
def _index():
    import json
    from pathlib import Path
    rows=json.loads(Path(__file__).with_name("nanded_places.json").read_text(encoding="utf8"))["points"]
    index={}
    for name,lat,lng,aliases in rows:
        point=dict(address=name+", Nanded",lat=lat,lng=lng)
        for alias in [name,*aliases]:
            matches=index.setdefault(_key(alias),[])
            if not any(abs(m["lat"]-lat)+abs(m["lng"]-lng)<.015 for m in matches):
                matches.append(point)
    # Public reference pins, adjustable by tapping the map.
    # Taroda/Itwara: floraandfona.org/Uploaded%20Pdf/302/375-379.pdf
    # Shivaji Nagar: mapcarta.com/33243128. Other pins: OpenStreetMap.
    for name,lat,lng,aliases in [
        ("Nanded",19.169335,77.311013,["nanded city","namded","नांदेड","नांदेड़","nanded district"]),
        ("Shivaji Nagar",19.16188,77.31111,["शिवाजी नगर"]),
        ("Taroda Naka",19.1842,77.301,["taroda","taroda naka chowk","तरोडा नाका","तरोडा"]),
        ("Itwara",19.1484,77.3273,["इतवारा","itwara market","itwara & gurudwara road"]),
        ("Vazirabad",19.154779,77.309642,["wazirabad","वजिराबाद","वजीराबाद","वज़ीराबाद"]),
        ("Hingoli Gate",19.160427,77.316145,["हिंगोली गेट"]),
        ("Srinagar",19.175991,77.306659,["shrinagar","श्रीनगर"]),
        ("Kautha",19.142306,77.309558,["कौठा","kawtha"]),
        ("CIDCO, New Nanded",19.112755,77.320424,["cidco","new nanded","सिडको","नवीन नांदेड"]),
        ("Hazur Sahib Nanded Railway Station",19.16018,77.309882,["railway station","nanded railway station","रेल्वे स्टेशन"]),
        ("Nanded Bus Stand",19.159408,77.306119,["bus stand","bus station","बस स्थानक"]),
        ("Nanded Airport",19.181814,77.326111,["airport","विमानतळ"]),
    ]:
        for alias in [name,*aliases]:
            index[_key(alias)]=[dict(address=name if name=="Nanded" else name+", Nanded",lat=lat,lng=lng)]
    return index

def places(value,local_only=False):
    q=" ".join(value.casefold().split())
    if not 2<=len(q)<=120 or re.search(r"@|\d{7,}|https?://",q):
        raise HTTPException(422,"Enter a public area or landmark only.")
    # SGGS campus and locality reference points from the institute's
    # https://www.sggs.ac.in/pdf_files/1366_5600.pdf (pp. 43, 52).
    raw=re.sub(r"^ward\s*\d+\s*[-–—,:]*\s*","",q)
    raw=re.sub(r"[\s,]+(?:maharashtra|महाराष्ट्र|india|भारत)$","",raw)
    local=re.sub(r"[, ]+(?:nanded(?: district)?|namded|नांदेड|नांदेड़)$","",raw)
    local=re.sub(r"^(?:nanded|नांदेड)[ ,]+","",local)
    key=_key(local)
    if key in {"sggs","sggscollege","sggsiet","sggsinstitute","sggscollegevishnupuri","sggsvishnupuri","एसजीजीएसकॉलेज","sggsengineeringcollege"}:
        local="sggs"
    if key in {"vishnupuri","vishnupurī","vishnupuree","vishnupoori","vishnupur","vishnupury","vishnupuriward","विष्णूपुरी","विष्णुपुरी","विष्णुपूरी","विष्णुपुरि"}:
        local="vishnupuri"
    if local in {"sggs","sggs college","sggs nanded","sggsiet","sggs institute","एसजीजीएस कॉलेज"}:
        return [dict(address="SGGS College, Vishnupuri, Nanded",lat=19.111933,lng=77.292974)]
    if local in {"vishnupuri","विष्णुपुरी","विष्णुपुरि"}:
        return [dict(address="Vishnupuri, Nanded",lat=19.111229,lng=77.285866)]
    matches=_index().get(_key(raw)) or _index().get(key)
    if matches:
        return matches[:8]
    if local_only:
        return []
    if len(key)>=4 and not re.search(r",\s*(?!nanded|नांदेड)",local):
        from difflib import get_close_matches
        similar=get_close_matches(key,_index(),n=3,cutoff=.89)
        if similar:
            return [dict(_index()[k][0],suggestion=True) for k in similar]
    return _lookup(q if "," in q or "nanded" in q else q+", Nanded, Maharashtra")

