import base64
import logging
from datetime import datetime
from pathlib import Path

import httpx
from dotenv import dotenv_values
from fastapi import HTTPException

logger = logging.getLogger(__name__)

CHAT_URL = "https://api.deepseek.com/v1/chat/completions"
CHAT_MODEL = "deepseek-v4-flash"
TTS_URL = (
    "https://dashscope.aliyuncs.com/api/v1/services/aigc/"
    "multimodal-generation/generation"
)
TTS_MODEL = "qwen3-tts-flash"
TTS_VOICE = "Cherry"
_ENV_PATH = Path(__file__).resolve().parent.parent / ".env"

FRIENDLY_SCRIPT = "播报文案生成失败，请稍后再试"
FRIENDLY_TTS = "语音播报生成失败，请稍后再试"
FRIENDLY_EMPTY = "没有可播报的地点，请先完成地点搜索"
FRIENDLY_NO_KEY = "播报服务暂时不可用，请检查服务配置"

SYSTEM_PROMPT = """你是碰面助手。根据中点位置和推荐地点，写一句自然的中文播报，不要解释，不要引号。
格式参考：你们中间的位置在XX附近，推荐XX咖啡店，地址在XX。
只输出这一句话。"""


def _fail(log_message: str, user_message: str, status_code: int = 502) -> None:
    logger.error(log_message)
    raise HTTPException(status_code=status_code, detail=user_message)


def _load_env() -> dict:
    return dotenv_values(_ENV_PATH)


async def _write_script(places: list[dict], midpoint: dict, api_key: str) -> str:
    top = places[0]
    user_content = (
        f"中点经度{midpoint.get('lng')}，纬度{midpoint.get('lat')}。"
        f"首选地点：{top.get('name', '')}，地址：{top.get('address', '')}。"
        f"其他候选：{'; '.join(p.get('name', '') for p in places[1:]) or '无'}。"
    )
    payload = {
        "model": CHAT_MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_content},
        ],
        "temperature": 0.4,
        "max_tokens": 200,
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    logger.info("开始生成播报语：调用 DeepSeek %s", CHAT_MODEL)
    try:
        async with httpx.AsyncClient(timeout=60.0, trust_env=False) as client:
            resp = await client.post(CHAT_URL, json=payload, headers=headers)
    except httpx.TimeoutException:
        _fail("审核未通过：生成播报语时 DeepSeek 超时", FRIENDLY_SCRIPT, 504)
    except httpx.RequestError:
        _fail("审核未通过：生成播报语时无法连接 DeepSeek", FRIENDLY_SCRIPT)

    if resp.status_code == 401:
        _fail("审核未通过：DeepSeek 密钥无效", FRIENDLY_NO_KEY)
    if resp.status_code != 200:
        _fail(
            f"审核未通过：DeepSeek 返回 HTTP {resp.status_code}，正文 {resp.text[:200]}",
            FRIENDLY_SCRIPT,
        )
    try:
        text = str(resp.json()["choices"][0]["message"]["content"]).strip()
    except (KeyError, IndexError, ValueError, TypeError):
        _fail("审核未通过：播报语返回结构异常", FRIENDLY_SCRIPT)
    if not text:
        _fail("审核未通过：播报语为空", FRIENDLY_SCRIPT)
    logger.info("审核通过：播报语已生成「%s」", text)
    return text


async def _synthesize(text: str, api_key: str) -> bytes:
    speak = text if len(text) <= 400 else text[:400] + "……"
    payload = {
        "model": TTS_MODEL,
        "input": {
            "text": speak,
            "voice": TTS_VOICE,
            "language_type": "Chinese",
        },
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    logger.info("开始合成语音：调用百炼 %s，音色 %s", TTS_MODEL, TTS_VOICE)
    try:
        async with httpx.AsyncClient(timeout=60.0, trust_env=False) as client:
            resp = await client.post(TTS_URL, json=payload, headers=headers)
            if resp.status_code == 401:
                _fail("审核未通过：百炼 TTS 密钥无效", FRIENDLY_NO_KEY)
            if resp.status_code != 200:
                _fail(
                    f"审核未通过：百炼 TTS 返回 HTTP {resp.status_code}，正文 {resp.text[:200]}",
                    FRIENDLY_TTS,
                )
            try:
                audio_url = resp.json()["output"]["audio"]["url"]
            except (KeyError, TypeError):
                _fail("审核未通过：TTS 响应里没有音频地址", FRIENDLY_TTS)
            logger.info("审核通过：已拿到 TTS 音频地址，开始下载")
            audio_resp = await client.get(audio_url, timeout=30.0)
            if audio_resp.status_code != 200 or not audio_resp.content:
                _fail("审核未通过：TTS 音频下载失败", FRIENDLY_TTS)
            audio_bytes = audio_resp.content
    except HTTPException:
        raise
    except httpx.TimeoutException:
        _fail("审核未通过：TTS 请求超时", FRIENDLY_TTS, 504)
    except httpx.RequestError:
        _fail("审核未通过：无法连接百炼 TTS", FRIENDLY_TTS)

    logger.info("审核通过：语音已合成，大小 %s 字节", len(audio_bytes))
    return audio_bytes


async def finalize_broadcast(midpoint: dict, places: list[dict]) -> dict:
    logger.info("开始收口：生成播报语并合成语音")
    if not places:
        _fail("审核未通过：没有可播报的地点列表", FRIENDLY_EMPTY, 400)
    env = _load_env()
    deepseek_key = (env.get("DEEPSEEK_API_KEY") or "").strip()
    bailian_key = (env.get("BAILIAN_API_KEY") or "").strip()
    if not deepseek_key:
        _fail("审核未通过：未配置 DEEPSEEK_API_KEY", FRIENDLY_NO_KEY, 500)
    if not bailian_key:
        _fail("审核未通过：未配置 BAILIAN_API_KEY", FRIENDLY_NO_KEY, 500)

    script = await _write_script(places, midpoint or {}, deepseek_key)
    audio_bytes = await _synthesize(script, bailian_key)

    storage = _ENV_PATH.parent / "storage"
    storage.mkdir(parents=True, exist_ok=True)
    filename = datetime.now().strftime("%Y%m%d_%H%M%S") + "_broadcast.wav"
    (storage / filename).write_bytes(audio_bytes)
    logger.info("审核通过：播报音频已写入 %s", filename)
    logger.info("审核通过：播报链路完成")
    return {
        "script": script,
        "audio_base64": base64.b64encode(audio_bytes).decode("utf-8"),
        "mime_type": "audio/wav",
        "filename": filename,
    }
