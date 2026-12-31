"""Bounded Gemini Live gateway for fictional local-preview calls.

The master API key is never returned to the browser. The server owns the
upstream protocol and does not allow the voice model to file complaints.
"""
import asyncio
import base64
import json
import os
import secrets
import time
from contextlib import suppress
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from websockets.asyncio.client import connect
from app import config
from app.database import get_db
from app.agents.dataset import classify
from app.policies.safety import redact_pii
from app.services import area_search, live_policy
from app.services.security import require_roles
from app.services.store import limiter

router = APIRouter(prefix="/api/v1/voice", tags=["Gemini Live preview"])
UPSTREAM = "wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent"
MODEL = "gemini-live-1"
TICKET_TTL = 45
CALL_TIMEOUT = 300
_tickets = {}
_active_users = set()

def enabled():
    return bool(config.PREVIEW and os.environ.get("ENABLE_GEMINI_LIVE_DEMO") == "true" and os.environ.get("GEMINI_API_KEY"))

class CallRequest(BaseModel):
    language: Literal["mr", "hi", "en"]
    consent: Literal[True]

class IntakeFields(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)

    description: str = Field(min_length=8, max_length=1200)
    locality: str = Field(max_length=120)
    landmark: str = Field(max_length=120)
    category_id: str = Field(max_length=24)
    wants_photo: bool


def decode_intake(args, categories):
    fields = IntakeFields.model_validate(args)
    details = fields.model_dump()
    for key in ("description", "locality", "landmark"):
        details[key] = redact_pii(details[key])
    candidate = classify(details["description"])
    if candidate and (candidate["rule_proposal"] or candidate["confidence"]>=0.8) and candidate["category_id"] in categories:
        details["category_id"] = candidate["category_id"]
    elif details["category_id"] not in categories:
        details["category_id"] = ""
    details["location"] = None
    details["locality_match"] = None
    for key in ("landmark", "locality"):
        if len(details[key])<2 or "[REDACTED-" in details[key]:
            continue
        try:
            matches = area_search.places(details[key], local_only=True)
        except HTTPException:
            continue
        if len(matches)==1:
            if key=="locality":
                details["locality_match"] = matches[0]["address"]
            if details["location"] is None:
                details["location"] = matches[0]
    return details


def setup_message(lang, categories):
    spoken = {"mr":"Marathi","hi":"Hindi","en":"Indian English"}[lang]
    instruction = (
      f"You are Aapla Nanded's friendly fictional civic grievance voice intake assistant. Speak in {spoken}, "
      "using simple, respectful language. Start by greeting the caller, then ask what civic issue they want to report. "
      "Listen naturally; ask one short follow-up question at a time about the issue, duration, impact and general fictional locality. "
      "Do not ask for personal names, phone numbers, government IDs or exact home addresses. Never request bank or medical information. "
      "This is a demo with fictional details only. If sensitive information is offered, advise using confidential text intake instead. "
      "Ask separately for the ward or locality and a nearby public landmark in Nanded. Never assume a missing location. "
      "Then ask if they would like to attach an optional photo. After their answer, call prepare_grievance. "
      "For description, write only the civic complaint and relevant details such as duration and impact in the requested "
      "language. Omit greetings, language requests, yes/no chatter, name, phone and unrelated speech. "
      "Use an empty string for an unknown locality, landmark or category. Pick a category only from the supplied catalog. "
      "Set wants_photo true only after a clear yes to the photo question. The website will open a manual upload option. "
      "Once the tool replies, briefly acknowledge the result and tell the caller to end the call and check the filled form. "
      "Do not ask for the photo again after an upload or skip. The tool does not file a complaint. "
      "If the site asks to finish, call prepare_grievance with the known facts and leave unknown fields blank. "
      "If there is no concrete civic complaint yet, ask for it instead. Do not invent facts or claim a complaint was filed. "
      "If the caller asks to change language, accommodate it. Do not ask multiple questions in one sentence. Keep replies brief."
    )
    catalog = "\n".join(f"{key}: {name}" for key, name in categories.items())
    instruction += "\nActive categories:\n" + catalog
    tool = {
        "name": "prepare_grievance",
        "description": "Prepare editable fields for a civic complaint and optionally request a manual photo attachment.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "description": {"type": "STRING"},
                "locality": {"type": "STRING"},
                "landmark": {"type": "STRING"},
                "category_id": {"type": "STRING"},
                "wants_photo": {"type": "BOOLEAN"},
            },
            "required": ["description", "locality", "landmark", "category_id", "wants_photo"],
        },
    }
    return {"setup":{"model":"models/"+MODEL,
      "generationConfig":{"responseModalities":["AUDIO"]},
      "tools":[{"functionDeclarations":[tool]}],
      "inputAudioTranscription":{},"outputAudioTranscription":{},
      "systemInstruction":{"parts":[{"text":instruction}]}}}

@router.post("/session", dependencies=[Depends(limiter("gemini_voice", 6, 600))])
async def session(payload: CallRequest, user=Depends(require_roles("citizen")), db=Depends(get_db)):
    if not enabled():
        raise HTTPException(503,"Gemini Live demo is disabled.")
    now=time.monotonic()
    for ticket, item in list(_tickets.items()):
        if item[0]<now:
            _tickets.pop(ticket,None)
    if _active_users or len(_tickets)>=20:
        raise HTTPException(429,"A demo call is already active or queued. Please retry shortly.")
    token=secrets.token_urlsafe(32)
    policy = live_policy.active(db) or live_policy.baseline(db)
    categories = {cid: row["subcategory"] for cid, row in policy["categories"].items()}
    _tickets[token]=(now+TICKET_TTL,user.id,payload.language,categories)
    return {"ticket":token,"model":MODEL,"max_seconds":CALL_TIMEOUT}

async def send_browser(ws, payload):
    await ws.send_json(payload)

@router.websocket("/live")
async def live(ws: WebSocket):
    if not enabled() or ws.headers.get("origin") not in config.CORS_ORIGINS:
        await ws.close(code=1008)
        return
    await ws.accept()
    uid=None
    reserved=False
    tasks=[]
    try:
        first=await asyncio.wait_for(ws.receive_json(),timeout=10)
        token=first.get("ticket") if isinstance(first,dict) else None
        item=_tickets.pop(token,None) if isinstance(token,str) else None
        if not item or item[0]<time.monotonic() or _active_users:
            await send_browser(ws,{"type":"error","message":"Call authorization expired or another call is active. Start again."})
            return
        _,uid,lang,categories=item
        _active_users.add(uid); reserved=True
        async with asyncio.timeout(CALL_TIMEOUT):
            async with connect(UPSTREAM,additional_headers={"x-goog-api-key":os.environ["GEMINI_API_KEY"]},
                               open_timeout=15,max_size=4_000_000) as upstream:
                await upstream.send(json.dumps(setup_message(lang,categories)))
                async with asyncio.timeout(15):
                    while True:
                        msg=json.loads(await upstream.recv())
                        if "setupComplete" in msg:
                            break
                await send_browser(ws,{"type":"ready"})
                await upstream.send(json.dumps({"realtimeInput":{"text":"Greet the caller now and ask what civic issue they want to report."}}))
                pending_photo = None
                photo_answered = False
                finishing = False

                async def send_tool_result(call_id, result):
                    await upstream.send(json.dumps({"toolResponse":{"functionResponses":[
                        {"id":call_id,"name":"prepare_grievance","response":result}
                    ]}}))

                async def browser_to_google():
                    nonlocal pending_photo, photo_answered, finishing
                    rate=16000
                    audio_window=0
                    window_start=time.monotonic()
                    while True:
                        message=await ws.receive()
                        if message["type"]=="websocket.disconnect":
                            return
                        audio=message.get("bytes")
                        if audio is not None:
                            if pending_photo or finishing:
                                continue
                            now=time.monotonic()
                            if now-window_start>=1:
                                audio_window=0;window_start=now
                            audio_window+=len(audio)
                            if len(audio)>32768 or len(audio)%2 or audio_window>rate*2*3:
                                raise ValueError("Invalid audio")
                            if audio:
                                await upstream.send(json.dumps({"realtimeInput":{"audio":{
                                    "data":base64.b64encode(audio).decode("ascii"),"mimeType":f"audio/pcm;rate={rate}"}}}))
                            continue
                        raw=message.get("text") or ""
                        if len(raw)>8000: raise ValueError("Input too large")
                        data=json.loads(raw)
                        kind=data.get("type")
                        if kind=="rate" and isinstance(data.get("rate"),int) and 8000<=data["rate"]<=48000:
                            rate=data["rate"]
                        elif kind=="text" and isinstance(data.get("text"),str) and not (pending_photo or finishing) and 0<len(data["text"].strip())<=4000:
                            await upstream.send(json.dumps({"realtimeInput":{"text":data["text"].strip()}}))
                        elif kind=="photo_result" and pending_photo and type(data.get("attached")) is bool:
                            call_id, pending_photo = pending_photo, None
                            photo_answered = True
                            await send_tool_result(call_id, {"fields_prepared":True,"photo_attached":data["attached"]})
                        elif kind=="finish_intake" and not finishing and not pending_photo:
                            finishing = True
                            await upstream.send(json.dumps({"realtimeInput":{"audioStreamEnd":True}}))
                            await upstream.send(json.dumps({"realtimeInput":{"text":
                                "The citizen is ending the call. Prepare their complaint now with the known details. Set wants_photo false and leave unknown fields blank."
                            }}))
                        elif kind=="audio_end":
                            await upstream.send(json.dumps({"realtimeInput":{"audioStreamEnd":True}}))
                        elif kind=="close":
                            return
                        else:
                            raise ValueError("Invalid event")
                async def google_to_browser():
                    nonlocal pending_photo
                    async for raw in upstream:
                        msg=json.loads(raw)
                        cancelled = (msg.get("toolCallCancellation") or {}).get("ids", [])
                        if pending_photo and pending_photo in cancelled:
                            pending_photo = None
                            await send_browser(ws, {"type":"photo_cancelled"})
                        for call in (msg.get("toolCall") or {}).get("functionCalls", []):
                            call_id = call.get("id")
                            if not isinstance(call_id,str) or call.get("name")!="prepare_grievance":
                                continue
                            if pending_photo:
                                await send_tool_result(call_id, {"status":"photo_selection_pending"})
                                continue
                            try:
                                details = decode_intake(call.get("args"), categories)
                            except ValidationError:
                                await send_tool_result(call_id, {"status":"invalid_fields"})
                                continue
                            ask_photo = details.pop("wants_photo") and not photo_answered and not finishing
                            if ask_photo:
                                pending_photo = call_id
                            await send_browser(ws, {"type":"intake","details":details,"photo_requested":ask_photo})
                            if not ask_photo:
                                await send_tool_result(call_id, {"fields_prepared":True})
                        c=msg.get("serverContent") or msg.get("server_content",{})
                        if c.get("interrupted"):
                            await send_browser(ws,{"type":"interrupted"})
                        for name,who in (("inputTranscription","citizen"),("outputTranscription","assistant")):
                            trans=c.get(name, {})
                            if trans.get("text"):
                                await send_browser(ws,{"type":"transcript","role":who,"text":trans["text"]})
                        for part in (c.get("modelTurn") or c.get("model_turn",{})).get("parts",[]):
                            inline=part.get("inlineData") or part.get("inline_data",{})
                            mime=inline.get("mimeType") or inline.get("mime_type") or "audio/pcm"
                            if inline.get("data") and mime.lower().startswith("audio/pcm"):
                                await ws.send_bytes(base64.b64decode(inline["data"]))
                        if c.get("turnComplete"):
                            await send_browser(ws,{"type":"turn_complete"})
                        if msg.get("goAway"):
                            await send_browser(ws,{"type":"error","message":"The provider is ending this connection. Use your collected transcript or start again."})
                            return
                tasks=[asyncio.create_task(browser_to_google()),asyncio.create_task(google_to_browser())]
                done,pending=await asyncio.wait(tasks,return_when=asyncio.FIRST_COMPLETED)
                for task in done:
                    task.result()
    except WebSocketDisconnect:
        pass
    except TimeoutError:
        with suppress(Exception):
            await send_browser(ws,{"type":"error","message":"Call time limit or connection timeout reached. Review the transcript or start again."})
    except Exception:
        # Never forward upstream errors, credentials, prompt text or payloads to logs.
        with suppress(Exception):
            await send_browser(ws,{"type":"error","message":"Gemini Live connection failed or quota was reached. You can use the transcript or the standard call."})
    finally:
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks,return_exceptions=True)
        if reserved:
            _active_users.discard(uid)
        with suppress(Exception):
            await ws.close()
