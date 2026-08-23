import asyncio
import logging
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from services import asr as asr_service
from services.extract import extract_places
from services.search import search_meeting_places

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


@app.post("/asr")
async def asr(file: UploadFile = File(...)):
    audio_bytes = await file.read()
    mime_type = file.content_type or "audio/webm"
    if not audio_bytes:
        logging.error("语音识别失败：上传的音频为空")
        raise HTTPException(status_code=400, detail="没有听清你说的话，请再说一次")
    try:
        text = await asr_service.transcribe(audio_bytes, mime_type)
    except RuntimeError as exc:
        if "空" in str(exc):
            logging.error("语音识别失败：返回结果为空")
            raise HTTPException(status_code=422, detail="没有听清你说的话，请再说一次") from None
        logging.error("语音识别失败：调用百炼接口出错")
        raise HTTPException(status_code=502, detail="语音识别失败，请稍后再试") from None
    except Exception:
        logging.error("语音识别失败：调用百炼接口出错")
        raise HTTPException(status_code=502, detail="语音识别失败，请稍后再试") from None
    if not text or not str(text).strip():
        logging.error("语音识别失败：返回结果为空")
        raise HTTPException(status_code=422, detail="没有听清你说的话，请再说一次")
    return {"text": str(text).strip()}


class ExtractBody(BaseModel):
    text: str


class SearchBody(BaseModel):
    address_a: str
    address_b: str
    category: str = "咖啡店"


@app.post("/extract")
async def extract(body: ExtractBody):
    return await extract_places(body.text)


@app.post("/search")
async def search(body: SearchBody):
    return await search_meeting_places(body.address_a, body.address_b, body.category)
