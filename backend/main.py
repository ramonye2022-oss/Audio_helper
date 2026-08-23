from datetime import datetime
from pathlib import Path
import logging

import aiofiles
from dotenv import dotenv_values
from fastapi import FastAPI, File, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel

from asr import transcribe as transcribe_audio
from extract import extract_places
from search import search_meeting_places

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
)

# 只从本目录 .env 读配置，不读、不合并系统环境变量
_ENV_PATH = Path(__file__).resolve().parent / ".env"
settings = dotenv_values(_ENV_PATH)

STORAGE_DIR = Path(__file__).resolve().parent / "storage"
STORAGE_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="MeetPoint Backend")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5175",
        "http://127.0.0.1:5175",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/", response_class=PlainTextResponse)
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

    async with aiofiles.open(dest, "wb") as out:
        while True:
            chunk = await file.read(1024 * 1024)
            if not chunk:
                break
            await out.write(chunk)

    return {"success": True, "filename": filename}


@app.post("/asr")
async def asr(file: UploadFile = File(...)):
    audio_bytes = await file.read()
    mime_type = file.content_type or "audio/webm"
    text = await transcribe_audio(
        audio_bytes,
        mime_type,
        settings.get("BAILIAN_API_KEY", ""),
    )
    return {"text": text}


class ExtractBody(BaseModel):
    text: str


class SearchBody(BaseModel):
    address_a: str
    address_b: str
    category: str = "咖啡店"


@app.post("/extract")
async def extract(body: ExtractBody):
    env = dotenv_values(_ENV_PATH)
    return await extract_places(body.text, env.get("DEEPSEEK_API_KEY", ""))


@app.post("/search")
async def search(body: SearchBody):
    env = dotenv_values(_ENV_PATH)
    return await search_meeting_places(
        body.address_a,
        body.address_b,
        body.category,
        env.get("AMAP_API_KEY", ""),
    )
