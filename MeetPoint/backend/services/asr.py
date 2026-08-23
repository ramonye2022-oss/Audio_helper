"""
阿里百炼 ASR — qwen3-asr-flash
使用 OpenAI 兼容接口（multimodal chat completions），音频以 base64 传入。
"""

import base64
import logging

import httpx

from config import settings

logger = logging.getLogger(__name__)


ASR_ENDPOINT = "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions"

# 浏览器录音常见格式映射（MediaRecorder mimeType → 接口 format 参数）
_MIME_TO_FORMAT: dict[str, str] = {
    "audio/webm": "webm",
    "audio/webm;codecs=opus": "webm",
    "audio/ogg": "ogg",
    "audio/ogg;codecs=opus": "ogg",
    "audio/mp4": "mp4",
    "audio/wav": "wav",
}


async def transcribe(audio_bytes: bytes, mime_type: str = "audio/webm") -> str:
    """
    将音频二进制转为文字。
    :param audio_bytes: 前端上传的原始音频字节
    :param mime_type: 前端 MediaRecorder 报告的 MIME 类型
    :return: 识别文本
    :raises RuntimeError: ASR 调用失败或返回异常
    """
    logger.info("开始调用百炼语音识别，音频 %s 字节", len(audio_bytes))
    audio_format = _MIME_TO_FORMAT.get(mime_type.split(";")[0].strip(), "webm")
    b64_audio = base64.b64encode(audio_bytes).decode("utf-8")
    data_uri = f"data:{mime_type};base64,{b64_audio}"

    payload = {
        "model": "qwen3-asr-flash",
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "input_audio",
                        "input_audio": {
                            "data": data_uri,
                            "format": audio_format,
                        },
                    }
                ],
            }
        ],
        "stream": False,
        "asr_options": {
            "enable_itn": False,
        },
    }

    headers = {
        "Authorization": f"Bearer {settings.bailian_api_key}",
        "Content-Type": "application/json",
    }

    async with httpx.AsyncClient(timeout=60.0, trust_env=False) as client:
        resp = await client.post(ASR_ENDPOINT, json=payload, headers=headers)

    if resp.status_code != 200:
        logger.error("审核未通过：百炼识别接口返回 HTTP %s", resp.status_code)
        raise RuntimeError(
            f"ASR 接口返回 HTTP {resp.status_code}：{resp.text[:300]}"
        )

    data = resp.json()
    try:
        text = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError) as exc:
        logger.error("审核未通过：语音识别返回结构异常")
        raise RuntimeError(f"ASR 响应结构异常：{data}") from exc

    if not text or not text.strip():
        logger.error("审核未通过：语音识别返回结果为空")
        raise RuntimeError("ASR 返回空文本，请检查音频内容")

    logger.info("审核通过：识别文字「%s」", text.strip())
    return text.strip()
