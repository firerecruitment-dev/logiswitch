import time, os
from typing import Optional
from fastapi import FastAPI, HTTPException, Header
from pydantic import BaseModel
app = FastAPI(title="Clipboard Relay", docs_url=None, redoc_url=None)
clipboard_store = {}
API_KEY = os.environ.get("CLIPBOARD_API_KEY", "change-me")
EXPIRY_SECONDS = 300
class ClipboardPayload(BaseModel):
    machine_id: str
    data: str
    content_type: str
    filename: Optional[str] = None
    nonce: str
    size: int = 0
def verify_key(authorization: Optional[str] = Header(None)):
    if authorization != f"Bearer {API_KEY}":
        raise HTTPException(status_code=401, detail="Invalid API key")
@app.post("/clip")
async def push_clipboard(payload: ClipboardPayload, authorization: Optional[str] = Header(None)):
    verify_key(authorization)
    clipboard_store[payload.machine_id] = {"data": payload.data, "content_type": payload.content_type, "filename": payload.filename, "nonce": payload.nonce, "size": payload.size, "timestamp": time.time()}
    now = time.time()
    for k in [k for k, v in clipboard_store.items() if now - v["timestamp"] > EXPIRY_SECONDS]:
        del clipboard_store[k]
    return {"status": "ok"}
@app.get("/clip/{machine_id}")
async def pull_clipboard(machine_id: str, authorization: Optional[str] = Header(None)):
    verify_key(authorization)
    entry = clipboard_store.get(machine_id)
    if not entry:
        raise HTTPException(status_code=404, detail="No clipboard data")
    if time.time() - entry["timestamp"] > EXPIRY_SECONDS:
        del clipboard_store[machine_id]
        raise HTTPException(status_code=404, detail="Clipboard expired")
    return {"machine_id": machine_id, **entry}
@app.get("/health")
async def health():
    return {"status": "ok", "clips": len(clipboard_store)}
