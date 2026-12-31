"""Private evidence storage. Object keys never leave the API."""
import base64
import binascii
import io
import os
import re
import uuid
from pathlib import Path
from fastapi import HTTPException
from PIL import Image, ImageOps
from app.config import DEV, BASE_DIR, PREVIEW

MAX_BYTES = 3_000_000
MAX_PIXELS = 12_000_000
KEY = re.compile(r'evidence/[a-f0-9]{32}\.jpg')
MODE = 'local' if PREVIEW else os.getenv('ATTACHMENT_STORAGE', 'local' if DEV else 's3')
ROOT = BASE_DIR / 'preview-evidence' if PREVIEW else Path(os.getenv('ATTACHMENT_LOCAL_DIR', str(BASE_DIR / 'private-evidence')))

def client():
    import boto3
    from botocore.config import Config
    endpoint = os.environ['ATTACHMENT_S3_ENDPOINT']
    if not endpoint.startswith('https://'):
        raise RuntimeError('Storage endpoint must use HTTPS')
    return boto3.client('s3', endpoint_url=endpoint, region_name=os.getenv('ATTACHMENT_S3_REGION','ap-south-1'), config=Config(signature_version='s3v4', connect_timeout=5, read_timeout=15, retries={'max_attempts':2}))

def normalize(value):
    try:
        prefix, encoded = value.split(',', 1)
        if prefix not in ('data:image/jpeg;base64','data:image/png;base64') or len(encoded)>4_000_000:
            raise ValueError()
        raw = base64.b64decode(encoded, validate=True)
        if len(raw)>MAX_BYTES: raise ValueError()
        with Image.open(io.BytesIO(raw)) as im:
            if im.format != ('JPEG' if 'jpeg' in prefix else 'PNG') or im.width*im.height>MAX_PIXELS or getattr(im,'n_frames',1)!=1:
                raise ValueError()
            im.verify()
        with Image.open(io.BytesIO(raw)) as im:
            out=io.BytesIO()
            ImageOps.exif_transpose(im).convert('RGB').save(out, format='JPEG', quality=85)
            if out.tell()>MAX_BYTES: raise ValueError()
            return out.getvalue()
    except (ValueError, OSError, binascii.Error, Image.DecompressionBombError):
        raise HTTPException(422,'Invalid or oversized JPEG/PNG evidence')

def save(value):
    if value is None: return None
    data=normalize(value)
    key=f'evidence/{uuid.uuid4().hex}.jpg'
    try:
        if (MODE=='local' and DEV) or MODE=='volume':
            path=ROOT/key
            path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            with os.fdopen(os.open(path, os.O_WRONLY|os.O_CREAT|os.O_EXCL, 0o600),'wb') as f: f.write(data)
        elif MODE=='s3':
            client().put_object(Bucket=os.environ['ATTACHMENT_S3_BUCKET'], Key=key, Body=data, ContentType='image/jpeg',ServerSideEncryption='AES256')
        else: raise RuntimeError('Invalid storage configuration')
    except Exception as exc:
        raise HTTPException(503,'Private evidence storage unavailable') from exc
    return key

def read(value):
    if not value: raise HTTPException(404,'Evidence not found')
    if value.startswith('data:'): return normalize(value) # legacy, until migrated
    if not KEY.fullmatch(value): raise HTTPException(404,'Evidence not found')
    try:
        if (MODE=='local' and DEV) or MODE=='volume':
            with (ROOT/value).open('rb') as f: data=f.read(MAX_BYTES+1)
        elif MODE=='s3':
            stream=client().get_object(Bucket=os.environ['ATTACHMENT_S3_BUCKET'], Key=value)['Body']
            try: data=stream.read(MAX_BYTES+1)
            finally: stream.close()
        else: raise RuntimeError()
        if len(data)>MAX_BYTES: raise ValueError()
        return data
    except Exception as exc: raise HTTPException(503,'Evidence unavailable') from exc
