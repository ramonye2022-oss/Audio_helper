"""
POST /api/meet — 语音约碰面地点主路由
完整流水线：ASR → NLU → 地理编码 → 中点 → 周边搜索 → 审核 → 文案 → TTS
"""

import logging

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import JSONResponse

from models import ErrorResponse, MeetResponse
from services import asr, nlu, geo, validator, summary, tts
from services.validator import ValidationError

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["meet"])


@router.post(
    "/meet",
    response_model=MeetResponse,
    responses={
        400: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        500: {"model": ErrorResponse},
    },
)
async def meet(
    audio_file: UploadFile = File(..., description="录音文件（webm/ogg/mp4/wav）"),
    mime_type: str = Form(
        default="audio/webm",
        description="MediaRecorder 报告的 MIME 类型",
    ),
):
    """
    接收前端录音，返回推荐碰面地点与 TTS 音频。
    """
    # ── ① 读取音频 ────────────────────────────────────────────
    audio_bytes = await audio_file.read()
    if not audio_bytes:
        raise HTTPException(status_code=400, detail="音频文件为空")

    logger.info("收到音频，大小 %d 字节，MIME=%s", len(audio_bytes), mime_type)

    # ── ② ASR ─────────────────────────────────────────────────
    try:
        asr_text = await asr.transcribe(audio_bytes, mime_type)
    except RuntimeError as e:
        logger.error("ASR 失败：%s", e)
        return JSONResponse(
            status_code=422,
            content=ErrorResponse(
                code="ASR_FAILED", message=f"语音识别失败：{e}"
            ).model_dump(),
        )

    logger.info("ASR 结果：%s", asr_text)

    # ── ③ NLU ─────────────────────────────────────────────────
    try:
        nlu_result = await nlu.extract_intent(asr_text)
    except RuntimeError as e:
        logger.error("NLU 失败：%s", e)
        return JSONResponse(
            status_code=422,
            content=ErrorResponse(
                code="NLU_FAILED",
                message=f"无法理解您说的内容，请重新描述两人的出发地点：{e}",
            ).model_dump(),
        )

    logger.info("NLU 结果：%s", nlu_result)

    # ── ④ 地理编码（并发） ────────────────────────────────────
    try:
        geo_a, geo_b = await geo.geocode_both(nlu_result)
    except RuntimeError as e:
        logger.error("地理编码失败：%s", e)
        return JSONResponse(
            status_code=422,
            content=ErrorResponse(
                code="GEOCODE_FAILED",
                message=f"地址解析失败，请检查地点描述是否准确：{e}",
            ).model_dump(),
        )

    logger.info("地理编码：A=%s, B=%s", geo_a, geo_b)

    # ── ⑤ 算中点 ──────────────────────────────────────────────
    midpt = geo.midpoint(geo_a, geo_b)
    logger.info("中点：%s", midpt)

    # ── ⑥ 周边搜索 ────────────────────────────────────────────
    try:
        places = await geo.search_nearby(midpt, nlu_result.activity)
    except RuntimeError as e:
        logger.error("周边搜索失败：%s", e)
        return JSONResponse(
            status_code=422,
            content=ErrorResponse(
                code="SEARCH_FAILED", message=str(e)
            ).model_dump(),
        )

    logger.info("周边搜索找到 %d 个 POI", len(places))

    # ── ⑦ 数据审核 ────────────────────────────────────────────
    try:
        validator.validate_all(geo_a, geo_b, midpt, places)
    except ValidationError as e:
        logger.warning("数据审核不通过：[%s] %s", e.code, e.message)
        return JSONResponse(
            status_code=422,
            content=ErrorResponse(code=e.code, message=e.message).model_dump(),
        )

    # ── ⑧ 生成文案 ────────────────────────────────────────────
    try:
        summary_text = await summary.generate_summary(
            nlu_result.location_a,
            nlu_result.location_b,
            nlu_result.activity,
            places,
        )
    except RuntimeError as e:
        logger.error("文案生成失败：%s", e)
        # 文案失败不中断流程，降级为纯列表描述
        names = "、".join(p.name for p in places[:3])
        summary_text = f"为你们找到附近的{nlu_result.activity}：{names}，距中间位置都在步行范围内。"

    logger.info("文案：%s", summary_text)

    # ── ⑨ TTS ─────────────────────────────────────────────────
    try:
        audio_b64 = await tts.synthesize(summary_text)
    except RuntimeError as e:
        logger.error("TTS 失败：%s", e)
        # TTS 失败不中断，audio_base64 留空，前端只展示文字
        audio_b64 = ""

    return MeetResponse(
        asr_text=asr_text,
        location_a=nlu_result.location_a,
        location_b=nlu_result.location_b,
        activity=nlu_result.activity,
        midpoint=midpt,
        places=places,
        summary=summary_text,
        audio_base64=audio_b64,
    )
