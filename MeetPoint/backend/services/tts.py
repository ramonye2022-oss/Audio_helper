"""
阿里百炼 TTS — qwen3-tts-flash
非流式调用：响应返回音频 URL，再下载并 base64 编码返回给前端。
"""

import base64
import httpx

from config import settings


_TTS_ENDPOINT = (
    "https://dashscope.aliyuncs.com/api/v1/services/aigc/"
    "multimodal-generation/generation"
)


async def synthesize(text: str) -> str:
    """
    将文本合成语音。
    :param text: 待合成文字（建议 ≤512 token）
    :return: base64 编码的音频数据（wav 格式）
    :raises RuntimeError: 接口异常或音频下载失败
    """
    # 截断超长文本，防止超出 512 token 限制
    if len(text) > 400:
        text = text[:400] + "……"

    payload = {
        "model": "qwen3-tts-flash",
        "input": {
            "text": text,
            "voice": "Cherry",
            "language_type": "Chinese",
        },
    }

    headers = {
        "Authorization": f"Bearer {settings.bailian_api_key}",
        "Content-Type": "application/json",
    }

    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(_TTS_ENDPOINT, json=payload, headers=headers)

        if resp.status_code != 200:
            raise RuntimeError(
                f"TTS 接口返回 HTTP {resp.status_code}：{resp.text[:300]}"
            )

        data = resp.json()

        # 从响应中取音频 URL（非流式模式）
        try:
            audio_url: str = data["output"]["audio"]["url"]
        except (KeyError, TypeError) as exc:
            raise RuntimeError(
                f"TTS 响应结构异常，未找到 audio.url：{data}"
            ) from exc

        # 下载音频文件（URL 有效期 24 小时）
        audio_resp = await client.get(audio_url, timeout=30.0)
        if audio_resp.status_code != 200:
            raise RuntimeError(
                f"TTS 音频下载失败 HTTP {audio_resp.status_code}，URL：{audio_url}"
            )

        audio_bytes = audio_resp.content

    return base64.b64encode(audio_bytes).decode("utf-8")
