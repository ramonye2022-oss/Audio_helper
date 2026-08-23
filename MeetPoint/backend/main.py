import asyncio
import logging
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from services import asr as asr_service
from services.extract import extract_places
from services.finalize import finalize_broadcast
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

logger = logging.getLogger(__name__)


@app.get("/")
async def get_root():
    return "语音约碰面后端已启动"


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/upload")
async def upload(file: UploadFile = File(...)):
    logger.info("开始上传录音")
    suffix = Path(file.filename or "audio.webm").suffix or ".webm"
    filename = datetime.now().strftime("%Y%m%d_%H%M%S") + suffix
    dest = STORAGE_DIR / filename
    content = await file.read()
    await asyncio.to_thread(dest.write_bytes, content)
    logger.info("审核通过：录音已保存为 %s", filename)
    return {"success": True, "filename": filename}


@app.post("/asr")
async def asr(file: UploadFile = File(...)):
    logger.info("开始语音识别")
    audio_bytes = await file.read()
    mime_type = file.content_type or "audio/webm"
    if not audio_bytes:
        logger.error("审核未通过：上传的音频为空")
        raise HTTPException(status_code=400, detail="没有听清你说的话，请再说一次")
    try:
        text = await asr_service.transcribe(audio_bytes, mime_type)
    except RuntimeError as exc:
        if "空" in str(exc):
            logger.error("审核未通过：语音识别返回结果为空")
            raise HTTPException(status_code=422, detail="没有听清你说的话，请再说一次") from None
        logger.error("审核未通过：调用百炼识别接口出错：%s", exc)
        raise HTTPException(status_code=502, detail="语音识别失败，请稍后再试") from None
    except Exception:
        logger.exception("审核未通过：调用百炼识别接口出错")
        raise HTTPException(status_code=502, detail="语音识别失败，请稍后再试") from None
    if not text or not str(text).strip():
        logger.error("审核未通过：语音识别返回结果为空")
        raise HTTPException(status_code=422, detail="没有听清你说的话，请再说一次")
    logger.info("审核通过：语音识别完成「%s」", str(text).strip())
    return {"text": str(text).strip()}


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
    result = await extract_places(body.text)
    logger.info("审核通过：地址提取完成")
    return result


@app.post("/search")
async def search(body: SearchBody):
    logger.info("开始搜索中点附近地点")
    result = await search_meeting_places(body.address_a, body.address_b, body.category)
    logger.info("审核通过：地点搜索完成")
    return result


@app.post("/finalize")
async def finalize(body: FinalizeBody):
    logger.info("开始生成播报")
    return await finalize_broadcast(
        body.midpoint.model_dump(),
        [place.model_dump() for place in body.places],
    )
