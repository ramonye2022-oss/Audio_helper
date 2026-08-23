"""
DeepSeek NLU — deepseek-v4-flash
从 ASR 文本中提取：地址 A、地址 B、活动类型、推断城市。
返回格式严格为 JSON，兼容 DeepSeek 可能包裹 markdown 代码块的情况。
"""

import json
import re
import httpx

from config import settings
from models import NLUResult


_CHAT_ENDPOINT = f"{settings.deepseek_base_url}/chat/completions"

_SYSTEM_PROMPT = """你是一个信息提取助手。
用户会描述两个人想在中间某处见面的需求。
请从用户的文字中提取以下字段，以合法 JSON 格式返回，**不要加任何解释或 markdown 代码块**：

{
  "location_a": "第一个人的出发地（尽量保留原文，不要缩写）",
  "location_b": "第二个人的出发地（尽量保留原文，不要缩写）",
  "activity": "想做的事或地点类型（如：咖啡、餐厅、书店、商场等）",
  "city": "两人所在的城市（若能从文字推断则填写，如：杭州；若无法判断则留空字符串）"
}

若文字中只提到一个地址，location_b 留空字符串。
若活动类型未提及，activity 默认填 "咖啡"。"""


def _extract_json(raw: str) -> dict:
    """兼容 DeepSeek 返回 markdown 代码块或纯 JSON 两种情况。"""
    # 优先尝试直接解析
    try:
        return json.loads(raw.strip())
    except json.JSONDecodeError:
        pass

    # 尝试从 ```json ... ``` 代码块提取
    match = re.search(r"```(?:json)?\s*([\s\S]+?)```", raw)
    if match:
        try:
            return json.loads(match.group(1).strip())
        except json.JSONDecodeError:
            pass

    # 最后尝试提取第一个 {...}
    match = re.search(r"\{[\s\S]+\}", raw)
    if match:
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            pass

    raise ValueError(f"无法从 DeepSeek 响应中解析 JSON：{raw[:300]}")


async def extract_intent(asr_text: str) -> NLUResult:
    """
    :param asr_text: ASR 输出的原始文字
    :return: NLUResult
    :raises RuntimeError: 调用失败或 JSON 解析失败
    """
    payload = {
        "model": "deepseek-v4-flash",
        "messages": [
            {"role": "system", "content": _SYSTEM_PROMPT},
            {"role": "user", "content": asr_text},
        ],
        "temperature": 0,
        "max_tokens": 256,
        "response_format": {"type": "json_object"},
    }

    headers = {
        "Authorization": f"Bearer {settings.deepseek_api_key}",
        "Content-Type": "application/json",
    }

    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(_CHAT_ENDPOINT, json=payload, headers=headers)

    if resp.status_code != 200:
        raise RuntimeError(
            f"DeepSeek NLU 接口返回 HTTP {resp.status_code}：{resp.text[:300]}"
        )

    data = resp.json()
    try:
        raw_content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError) as exc:
        raise RuntimeError(f"DeepSeek 响应结构异常：{data}") from exc

    parsed = _extract_json(raw_content)

    # 校验必填字段
    if not parsed.get("location_a") or not parsed.get("location_b"):
        raise RuntimeError(
            f"NLU 未能提取完整地址，原始识别文字：「{asr_text}」，解析结果：{parsed}"
        )

    return NLUResult(
        location_a=parsed.get("location_a", ""),
        location_b=parsed.get("location_b", ""),
        activity=parsed.get("activity", "咖啡"),
        city=parsed.get("city", ""),
    )
