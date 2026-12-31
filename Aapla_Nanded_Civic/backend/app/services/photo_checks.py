"""Private signals only. Neither metadata nor a visual match proves what happened."""
import base64, io, hashlib, math
from datetime import datetime, timezone, timedelta
from PIL import Image, ImageOps, ImageStat, ImageFilter
from sqlalchemy import select
from app.models import Grievance

def meters(a,b):
    return round(math.hypot(a[0]-b[0],(a[1]-b[1])*math.cos(math.radians(a[0])))*111195)

def signature(image):
    thumb=image.resize((9,8),Image.Resampling.LANCZOS)
    n=0
    for y in range(8):
        for x in range(8):
            n=n*2+int(thumb.getpixel((x,y))>thumb.getpixel((x+1,y)))
    return f"{n:016x}"

def describe(value,g):
    # Caller validated dimensions, type and size through attachments.save.
    if not value:return {}
    raw=base64.b64decode(value.split(",",1)[1])
    with Image.open(io.BytesIO(raw)) as im:
        try:exif=im.getexif()
        except Exception:exif={}
        info=dict(digest=hashlib.sha256(raw).hexdigest())
        try:
            nested=exif.get_ifd(34665) if 34665 in exif else {}
            stamp=nested.get(36867) or exif.get(36867) or exif.get(306)
            zone=nested.get(36881) or exif.get(36881)
            # Local timestamps are provisional, using the district timezone.
            info["time"]=datetime.strptime(stamp+(zone or "+0530"),"%Y:%m:%d %H:%M:%S%z").isoformat()
            info["assumed"]=not zone
        except Exception:pass
        try:
            gps=exif.get_ifd(34853)
            def coord(i):
                d,m,s=gps[i]
                return (float(d)+float(m)/60+float(s)/3600)*(-1 if gps[i-1] in ("S","W") else 1)
            a,b=coord(2),coord(4)
            if abs(a)<=90 and abs(b)<=180:
                info["distance"]=meters((a,b),(g.latitude,g.longitude))
        except Exception:pass
        gray=ImageOps.exif_transpose(im).convert("L")
        tiny=gray.resize((96,96),Image.Resampling.LANCZOS)
        info["unclear"]=min(gray.size)<100 or ImageStat.Stat(tiny).stddev[0]<12 or ImageStat.Stat(
            tiny.filter(ImageFilter.FIND_EDGES).crop((2,2,94,94))).mean[0]<6
        info["hash"]=signature(tiny)
        info["crops"]=[signature(tiny.crop((x,y,x+w,y+h))) for w,h in
            ((80,80),(64,64),(48,48),(96,72),(72,96)) for x in (0,(96-w)//2,96-w) for y in (0,(96-h)//2,96-h)]
        info["grid"]=list(tiny.resize((12,12)).tobytes())
        return info

def match(a,b):
    if not a or not b or not a.get("hash") or not b.get("hash"):return None
    if a["digest"]==b["digest"]:return "Exact file reuse"
    def diff(x,y):return (int(x,16)^int(y,16)).bit_count()
    if diff(a["hash"],b["hash"])<=6:return "Similar or resized view"
    if any(diff(x,b["hash"])<=5 for x in a["crops"]) or any(diff(x,a["hash"])<=5 for x in b["crops"]):
        return "Possible cropped copy"
    return None

def assess(db,g,after_bytes=None):
    state=g.operations or {}
    a,b=state.get("before"),state.get("after")
    flags=[]
    for label,item in (("Before",a),("After",b)):
        if not item:
            flags.append(label+" image missing. Request supporting evidence.")
            continue
        if item["unclear"]:flags.append(label+" image unclear or low resolution. Request a clearer photo.")
        if not item.get("time"):flags.append(label+" timestamp unavailable. Request capture details.")
        elif item.get("assumed"):flags.append(label+" time assumes IST.")
        if "distance" not in item:flags.append(label+" GPS or complaint pin unavailable.")
        else:flags.append(f"{label} photo {item['distance']} m from report pin. "+("Check location mismatch." if item["distance"]>150 else "Nearby."))
    if a and b:
        flags.append(match(a,b) or "No close visual fingerprint match between views.")
        changed=sum(abs(x-y)>35 for x,y in zip(a["grid"],b["grid"]))
        flags.append(f"Brightness changed in {changed/144:.0%} of image regions. Lighting or framing may explain this.")
        if a.get("digest") != b.get("digest") and getattr(g,"before_photo",None):
            from app.services import attachments
            from app.services.photo_alignment import compare
            import cv2
            from fastapi import HTTPException
            try:
                flags.append(compare(attachments.read(g.before_photo),
                                     after_bytes if after_bytes is not None else attachments.read(g.after_photo)))
            except (HTTPException, cv2.error):
                flags.append("OpenCV alignment unavailable. Compare both photos manually.")
    if b:
        if b.get("time"):
            t=datetime.fromisoformat(b["time"])
            if t>datetime.now(timezone.utc)+timedelta(minutes=10):flags.append("Future timestamp.")
            if g.created_at and t<g.created_at.replace(tzinfo=timezone.utc):flags.append("After image predates filing.")
            if a and a.get("time"):
                flags.append("Capture order consistent." if t>datetime.fromisoformat(a["time"]) else "Capture order inconsistent.")
        def candidates():
            yield from state.get("archive",[])
            for other, in db.execute(select(Grievance.operations).where(Grievance.id!=g.id,Grievance.operations.is_not(None))).yield_per(100):
                if other:
                    yield (other.get("before") or {})
                    yield (other.get("after") or {})
                    yield from other.get("archive",[])
        for prior in candidates():
            found=match(prior,b)
            if found:
                flags.append(found+" in previous evidence. Verify independently.")
                break
    g.operations={**state,"checks":flags}

def upload(db,g,value):
    from app.services import attachments
    state=g.operations or {}
    archive=state.get("archive",[])
    if g.after_photo:archive=archive+[{**(state.get("after") or {}),"key":g.after_photo,"checks":state.get("checks",[])}]
    g.after_photo=attachments.save(value)
    g.operations={**state,"archive":archive,"after":describe(value,g)}
    assess(db,g)
