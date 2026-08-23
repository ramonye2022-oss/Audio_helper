import asyncio
import logging
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, File, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from routers.meet import router as meet_router

STORAGE_DIR = Path(__file__).resolve().parent / "storage"
STORAGE_DIR.mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
)

app = FastAPI(
    title="MeetPoint API",
    description="语音约碰面地点服务",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5175", "http://127.0.0.1:5175"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(meet_router)


@app.get("/")
async def get_root():
    return "语音约碰面后端已启动"


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/upload")
async def upload(file: UploadFile = File(...)):
    suffix = Path(file.filename or "audio.webm").suffix or ".webm"
    filename = datetime.now().strftime("%Y%m%d_%H%M%S") + suffix
    dest = STORAGE_DIR / filename
    content = await file.read()
    await asyncio.to_thread(dest.write_bytes, content)
    return {"success": True, "filename": filename}
