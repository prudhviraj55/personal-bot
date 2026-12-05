"""FastAPI webhook for the WhatsApp Cloud API. Bind to 127.0.0.1; expose via Cloudflare tunnel."""
import json
import logging
from contextlib import asynccontextmanager

from fastapi import BackgroundTasks, FastAPI, Query, Request, Response
from fastapi.responses import PlainTextResponse

from app import config, db, router, whatsapp

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
log = logging.getLogger("bot.main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    missing = config.missing_wa_settings()
    if missing:  # fail closed: refuse to start half-configured
        raise RuntimeError(f"Missing required settings in .env: {', '.join(missing)}")
    yield


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.get("/webhook")
def verify(mode: str = Query(None, alias="hub.mode"),
           token: str = Query(None, alias="hub.verify_token"),
           challenge: str = Query(None, alias="hub.challenge")):
    if whatsapp.verify_challenge(mode, token) and challenge is not None:
        return PlainTextResponse(challenge)
    return Response(status_code=403)


def process(sender: str, text: str) -> None:
    """Background work: build a reply and send it to the allowlisted number only."""
    try:
        reply = router.handle(text)
    except Exception as e:  # never let a handler crash silently
        log.error("handler failed: %s", type(e).__name__)
        reply = "Something went wrong handling that. Try again."
    try:
        whatsapp.send_text(sender, reply)
    except whatsapp.WhatsAppError as e:
        log.error("send failed: %s", e)


@app.post("/webhook")
async def receive(request: Request, background: BackgroundTasks):
    raw = await request.body()
    if not whatsapp.verify_signature(raw, request.headers.get("x-hub-signature-256")):
        return Response(status_code=403)
    try:
        payload = json.loads(raw)
    except ValueError:
        return Response(status_code=200)
    conn = db.connect()
    try:
        for msg_id, sender, text in whatsapp.extract_text_messages(payload):
            if not whatsapp.is_allowed(sender):
                continue  # silently ignore everyone else
            if not db.mark_seen(conn, msg_id):
                continue  # Meta retry / duplicate
            log.info("accepted message id=%s len=%d", msg_id[-8:], len(text))
            background.add_task(process, config.WA_ALLOWED_NUMBER, text)
    finally:
        conn.close()
    return Response(status_code=200)
