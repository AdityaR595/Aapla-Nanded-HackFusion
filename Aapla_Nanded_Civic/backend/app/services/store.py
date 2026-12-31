"""Valkey-compatible shared counters and one-time challenges; local preview stays offline."""
import time
from threading import RLock
from fastapi import HTTPException, Request
from app.config import REDIS_URL, PREVIEW
_mem = {}
_lock = RLock()
r = None
if REDIS_URL and not PREVIEW:
    import redis
    r = redis.Redis.from_url(REDIS_URL, decode_responses=True, socket_timeout=2, socket_connect_timeout=2)

def _remote(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except redis.RedisError as exc:
        raise HTTPException(503, 'Shared security store unavailable.') from exc

def _prune():
    now = time.monotonic()
    for key in list(_mem):
        if _mem[key][1] <= now:
            del _mem[key]

def hit(key, window):
    if r is not None:
        return _remote(r.eval, "local n=redis.call('INCR',KEYS[1]); if n==1 or redis.call('TTL',KEYS[1])<0 then redis.call('EXPIRE',KEYS[1],ARGV[1]) end; return n", 1, key, window)
    with _lock:
        _prune()
        n, exp = _mem.get(key, (0, time.monotonic()+window))
        _mem[key] = (n+1, exp)
        return n+1

def put(key,val,ttl):
    if r is not None: return _remote(r.set,key,val,ex=ttl)
    with _lock:
        _prune(); _mem[key]=(val,time.monotonic()+ttl)

def get(key):
    if r is not None: return _remote(r.get,key)
    with _lock:
        _prune(); return _mem.get(key,(None,0))[0]

def take(key):
    if r is not None: return _remote(r.delete,key)==1
    with _lock:
        _prune(); return _mem.pop(key,None) is not None

def limit(key,max_hits,window):
    if hit('rl:'+key,window)>max_hits:
        raise HTTPException(429,'Too many requests. Try again later.',{'Retry-After':str(window)})

def limiter(name,max_hits,window=60):
    def dep(request:Request): limit(f'{name}:{request.client.host}',max_hits,window)
    return dep

def ready():
    if r is not None: _remote(r.ping)
    return 'shared' if r is not None else 'local'

def claim(key,val,ttl):
    """Atomic single-use reservation across replicas."""
    if r is not None: return bool(_remote(r.set,key,val,ex=ttl,nx=True))
    with _lock:
        _prune()
        if key in _mem: return False
        _mem[key]=(val,time.monotonic()+ttl)
        return True
