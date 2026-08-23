"""从 ASR 文本提取两个地址和碰面类型，调用 DeepSeek HTTP 接口。"""

import json
import logging
import re

from pathlib import Path

import httpx
from dotenv import dotenv_values
from fastapi import HTTPException

logger = logging.getLogger(__name__)

EXTRACT_ENDPOINT = "https://api.deepseek.com/v1/chat/completions"
EXTRACT_MODEL = "deepseek-v4-flash"
DEFAULT_CATEGORY = "咖啡店"
_ENV_PATH = Path(__file__).resolve().parent.parent / ".env"

SYSTEM_PROMPT = """你是信息提取助手。用户会描述两个人想在中间某处碰面。
请只输出一个 JSON 对象，不要解释，不要 markdown 代码块，格式必须是：

{"address_a":"<我的地址>","address_b":"<朋友的地址>","category":"<碰面想做什么>"}

规则：
- address_a：说话人自己的地点，尽量保留原文
- address_b：朋友的地点，尽量保留原文
- category：碰面想做的事或场所类型。若用户没说想做什么，category 必须填"咖啡店"
"""

FRIENDLY_FAIL = "信息提取失败，请稍后再试"
FRIENDLY_MISSING = "没能理解你说的两个地点，请再说一次"
FRIENDLY_EMPTY = "请先说出你和朋友的位置"
FRIENDLY_NO_KEY = "信息提取暂时不可用，请检查服务配置"


def _parse_json(raw: str) -> dict:
    text = (raw or "").strip()
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            return data
    except json.JSONDecodeError:
        pass

    match = re.search(r"```(?:json)?\s*([\s\S]+?)```", text)
    if match:
        try:
            data = json.loads(match.group(1).strip())
            if isinstance(data, dict):
                return data
        except json.JSONDecodeError:
            pass

    match = re.search(r"\{[\s\S]+\}", text)
    if match:
        try:
            data = json.loads(match.group(0))
            if isinstance(data, dict):
                return data
        except json.JSONDecodeError:
            pass

    raise ValueError("not json")


async def extract_places(text: str) -> dict:
    api_key = (dotenv_values(_ENV_PATH).get("DEEPSEEK_API_KEY") or "").strip()
    if not api_key:
        logger.error("审核未通过：未配置 DeepSeek API Key")
        raise HTTPException(status_code=500, detail=FRIENDLY_NO_KEY)

    source = (text or "").strip()
    if not source:
        logger.error("审核未通过：提取输入文字为空")
        raise HTTPException(status_code=400, detail=FRIENDLY_EMPTY)

    logger.info("开始从识别文字提取两个地址")

    payload = {
        "model": EXTRACT_MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": source},
        ],
        "temperature": 0,
        "max_tokens": 256,
        "response_format": {"type": "json_object"},
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    try:
        async with httpx.AsyncClient(timeout=60.0, trust_env=False) as client:
            resp = await client.post(EXTRACT_ENDPOINT, json=payload, headers=headers)
    except httpx.RequestError:
        logger.error("审核未通过：无法连接 DeepSeek 提取服务")
        raise HTTPException(status_code=502, detail=FRIENDLY_FAIL) from None

    if resp.status_code == 401:
        logger.error("审核未通过：DeepSeek 密钥无效")
        raise HTTPException(
            status_code=502,
            detail="DeepSeek 密钥无效，请检查 .env 里的 DEEPSEEK_API_KEY",
        )
    if resp.status_code != 200:
        logger.error("审核未通过：DeepSeek 提取接口返回 HTTP %s", resp.status_code)
        raise HTTPException(status_code=502, detail=FRIENDLY_FAIL)

    try:
        raw = resp.json()["choices"][0]["message"]["content"]
    except (KeyError, IndexError, ValueError, TypeError):
        logger.error("审核未通过：地址提取返回结构异常")
        raise HTTPException(status_code=502, detail=FRIENDLY_FAIL) from None

    try:
        parsed = _parse_json(raw)
    except ValueError:
        logger.error("审核未通过：地址提取 JSON 解析失败")
        raise HTTPException(status_code=422, detail=FRIENDLY_MISSING) from None

    address_a = str(parsed.get("address_a") or "").strip()
    address_b = str(parsed.get("address_b") or "").strip()
    category = str(parsed.get("category") or "").strip() or DEFAULT_CATEGORY

    if not address_a or not address_b:
        logger.error("审核未通过：缺少地址字段")
        raise HTTPException(status_code=422, detail=FRIENDLY_MISSING)

    logger.info(
        "审核通过：我的地址「%s」，朋友地址「%s」，类型「%s」",
        address_a,
        address_b,
        category,
    )
    return {
        "address_a": address_a,
        "address_b": address_b,
        "category": category,
    }
