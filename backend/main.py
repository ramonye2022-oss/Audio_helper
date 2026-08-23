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
from finalize import finalize_broadcast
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


logger = logging.getLogger(__name__)


@app.post("/upload")
async def upload(file: UploadFile = File(...)):
    logger.info("开始上传录音")
    suffix = Path(file.filename or "audio.webm").suffix or ".webm"
    filename = datetime.now().strftime("%Y%m%d_%H%M%S") + suffix
    dest = STORAGE_DIR / filename

    async with aiofiles.open(dest, "wb") as out:
        while True:
            chunk = await file.read(1024 * 1024)
            if not chunk:
                break
            await out.write(chunk)

    logger.info("审核通过：录音已保存为 %s", filename)
    return {"success": True, "filename": filename}


@app.post("/asr")
async def asr(file: UploadFile = File(...)):
    logger.info("开始语音识别")
    audio_bytes = await file.read()
    mime_type = file.content_type or "audio/webm"
    env = dotenv_values(_ENV_PATH)
    text = await transcribe_audio(
        audio_bytes,
        mime_type,
        env.get("BAILIAN_API_KEY", ""),
    )
    logger.info("审核通过：语音识别完成")
    return {"text": text}


class ExtractBody(BaseModel):
    text: str


class SearchBody(BaseModel):
    address_a: str
    address_b: str
    category: str = "咖啡店"


class MidpointBody(BaseModel):
    lng: float
    lat: float


class PlaceBody(BaseModel):
    name: str
    address: str = ""


class FinalizeBody(BaseModel):
    midpoint: MidpointBody
    places: list[PlaceBody]


@app.post("/extract")
async def extract(body: ExtractBody):
    logger.info("开始提取两个地址")
    env = dotenv_values(_ENV_PATH)
    result = await extract_places(body.text, env.get("DEEPSEEK_API_KEY", ""))
    logger.info("审核通过：地址提取完成")
    return result


@app.post("/search")
async def search(body: SearchBody):
    logger.info("开始搜索中点附近地点")
    env = dotenv_values(_ENV_PATH)
    result = await search_meeting_places(
        body.address_a,
        body.address_b,
        body.category,
        env.get("AMAP_API_KEY", ""),
    )
    logger.info("审核通过：地点搜索完成")
    return result


@app.post("/finalize")
async def finalize(body: FinalizeBody):
    logger.info("开始生成播报")
    return await finalize_broadcast(
        body.midpoint.model_dump(),
        [place.model_dump() for place in body.places],
        _ENV_PATH,
    )
