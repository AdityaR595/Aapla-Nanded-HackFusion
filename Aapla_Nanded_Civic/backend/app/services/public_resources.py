import json,os,re
from pathlib import Path
from urllib.parse import urlparse
import httpx
from fastapi import HTTPException
from app import config

def directory():
    path=config.E("APPROVED_DIRECTORY_FILE")
    if not path:return {"available":False,"entries":[],"helplines":[]}
    try:
        d=json.loads(Path(path).read_text(encoding="utf-8"))
        if not d.get("approval_reference") or not d.get("verified_on"):raise ValueError()
        entries=[]
        for e in d["entries"]:
            if e["group"] not in ("leadership","collectorate","sdo","tahsil"):raise ValueError()
            entries.append({k:str(e.get(k,""))[:250] for k in ("group","name","designation","phone","email","location")})
        helplines=[{"label":str(x["label"])[:100],"number":str(x["number"])[:30],"category":str(x["category"])[:60]} for x in d.get("helplines",[]) if re.fullmatch(r"[+0-9 -]{2,30}",str(x["number"]))]
        return {"available":True,"entries":entries,"helplines":helplines,"verified_on":d["verified_on"]}
    except (ValueError,KeyError,TypeError,OSError):raise HTTPException(503,"Approved contact directory unavailable")

def map_template():
    url=config.E("MAP_TILE_TEMPLATE")
    if not url:return None
    p=urlparse(url)
    allowed=config.E("MAP_TILE_APPROVED_HOST")
    if p.scheme!="https" or not p.hostname or p.hostname!=allowed or p.username or p.password or p.fragment:return None
    if any(url.count("{"+key+"}")!=1 for key in ("z","x","y")):return None
    if "{" in url.replace("{z}","").replace("{x}","").replace("{y}",""):return None
    # Public free OSM tile server is not a district production provider.
    if p.hostname=="tile.openstreetmap.org":return None
    return url
def tile(z,x,y):
    if not 7<=z<=19 or min(x,y)<0 or max(x,y)>=2**z:raise HTTPException(404,"Tile unavailable")
    # Restrict to the district vicinity at higher zooms; never relay arbitrary coordinates/URLs.
    import math
    n=2**z
    def xy(lat,lng):return (int((lng+180)/360*n),int((1-math.asinh(math.tan(math.radians(lat)))/math.pi)/2*n))
    left,bottom=xy(18.0,76.0);right,top=xy(20.5,79.0)
    if not left<=x<=right or not top<=y<=bottom:raise HTTPException(404,"Tile outside district map")
    template=map_template()
    if not template:raise HTTPException(503,"Approved map provider not configured")
    try:
        with httpx.stream("GET",template.format(z=z,x=x,y=y),headers={"User-Agent":"AaplaNanded-DistrictGIS/1.1","Accept":"image/png"},timeout=6,follow_redirects=False) as r:
            if r.status_code!=200 or r.headers.get("content-type","").split(";")[0]!="image/png":raise ValueError()
            data=bytearray()
            for chunk in r.iter_bytes():
                data.extend(chunk)
                if len(data)>512000:raise ValueError()
            if not data.startswith(b"\x89PNG\r\n\x1a\n"):raise ValueError()
            return bytes(data),r.headers.get("cache-control","max-age=300")
    except (httpx.HTTPError,ValueError):raise HTTPException(502,"Map provider unavailable")
