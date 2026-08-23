"""
DeepSeek 文案生成 — deepseek-v4-flash
将 POI 列表 + 两人位置 + 活动类型 整理成一句温暖的中文推荐语。
"""

import httpx

from config import settings
from models import GeoPoint, POI


_CHAT_ENDPOINT = f"{settings.deepseek_base_url}/chat/completions"

_SYSTEM_PROMPT = """你是一个热心的见面顾问，擅长用温暖自然的中文介绍见面地点。
给你两人的出发地、中间位置、推荐门店列表，请生成一段 80 字以内的推荐语。
要求：
- 语气轻松友好，不要太正式
- 提到门店名字（最多3个）
- 可以简单说明为什么这里合适（距离适中、交通方便等）
- **不要**出现 Markdown 格式，纯自然语言即可"""


def _build_user_prompt(
    location_a: str,
    location_b: str,
    activity: str,
    places: list[POI],
) -> str:
    place_lines = "\n".join(
        f"- {p.name}（{p.address or '地址未知'}，距中点约 {p.distance} 米）"
        for p in places[:3]
    )
    return (
        f"A 从「{location_a}」出发，B 从「{location_b}」出发，\n"
        f"他们想找个{activity}的地方见面。\n"
        f"以下是中间位置附近的推荐：\n{place_lines}"
    )


async def generate_summary(
    location_a: str,
    location_b: str,
    activity: str,
    places: list[POI],
) -> str:
    """
    :return: 自然语言推荐文案
    :raises RuntimeError: 接口异常
    """
    payload = {
        "model": "deepseek-v4-flash",
        "messages": [
            {"role": "system", "content": _SYSTEM_PROMPT},
            {
                "role": "user",
                "content": _build_user_prompt(
                    location_a, location_b, activity, places
                ),
            },
        ],
        "temperature": 0.7,
        "max_tokens": 200,
    }

    headers = {
        "Authorization": f"Bearer {settings.deepseek_api_key}",
        "Content-Type": "application/json",
    }

    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(_CHAT_ENDPOINT, json=payload, headers=headers)

    if resp.status_code != 200:
        raise RuntimeError(
            f"DeepSeek 文案接口返回 HTTP {resp.status_code}：{resp.text[:300]}"
        )

    data = resp.json()
    try:
        text = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError) as exc:
        raise RuntimeError(f"DeepSeek 文案响应结构异常：{data}") from exc

    return text.strip()
