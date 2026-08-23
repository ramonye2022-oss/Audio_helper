import base64
import logging

import httpx
from fastapi import HTTPException

logger = logging.getLogger(__name__)

ASR_ENDPOINT = "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions"
ASR_MODEL = "qwen3-asr-flash"

_MIME_TO_FORMAT = {
    "audio/webm": "webm",
    "audio/ogg": "ogg",
    "audio/mp4": "mp4",
    "audio/wav": "wav",
    "audio/mpeg": "mp3",
}

FRIENDLY_FAIL = "语音识别失败，请稍后再试"
FRIENDLY_EMPTY = "没有听清你说的话，请再说一次"
FRIENDLY_NO_KEY = "语音识别暂时不可用，请检查服务配置"


def _audio_format(mime_type: str) -> str:
    base = (mime_type or "audio/webm").split(";")[0].strip().lower()
    return _MIME_TO_FORMAT.get(base, "webm")


async def transcribe(audio_bytes: bytes, mime_type: str, api_key: str) -> str:
    if not api_key:
        logger.error("审核未通过：未配置百炼 API Key")
        raise HTTPException(status_code=500, detail=FRIENDLY_NO_KEY)

    if not audio_bytes:
        logger.error("审核未通过：上传的音频为空")
        raise HTTPException(status_code=400, detail=FRIENDLY_EMPTY)

    logger.info("开始语音识别，音频 %s 字节", len(audio_bytes))

    audio_format = _audio_format(mime_type)
    data_uri = (
        f"data:{mime_type or 'audio/webm'};base64,"
        + base64.b64encode(audio_bytes).decode("utf-8")
    )
    payload = {
        "model": ASR_MODEL,
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "input_audio",
                        "input_audio": {"data": data_uri, "format": audio_format},
                    }
                ],
            }
        ],
        "stream": False,
        "asr_options": {"enable_itn": False},
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    try:
        async with httpx.AsyncClient(timeout=60.0, trust_env=False) as client:
            resp = await client.post(ASR_ENDPOINT, json=payload, headers=headers)
    except httpx.RequestError:
        logger.error("审核未通过：无法连接百炼识别服务")
        raise HTTPException(status_code=502, detail=FRIENDLY_FAIL) from None

    if resp.status_code != 200:
        logger.error("审核未通过：百炼识别接口返回 HTTP %s", resp.status_code)
        raise HTTPException(status_code=502, detail=FRIENDLY_FAIL)

    try:
        text = resp.json()["choices"][0]["message"]["content"]
    except (KeyError, IndexError, ValueError, TypeError):
        logger.error("审核未通过：语音识别返回结构异常")
        raise HTTPException(status_code=502, detail=FRIENDLY_FAIL) from None

    if not isinstance(text, str) or not text.strip():
        logger.error("审核未通过：语音识别返回结果为空")
        raise HTTPException(status_code=422, detail=FRIENDLY_EMPTY)

    logger.info("审核通过：识别文字「%s」", text.strip())
    return text.strip()
