import logging
from pathlib import Path

import httpx
from dotenv import dotenv_values
from fastapi import HTTPException

logger = logging.getLogger(__name__)

GEOCODE_URL = "https://restapi.amap.com/v3/geocode/geo"
AROUND_URL = "https://restapi.amap.com/v3/place/around"
_ENV_PATH = Path(__file__).resolve().parent.parent / ".env"

FRIENDLY_FAIL = "地图查询失败，请稍后再试"
FRIENDLY_NETWORK = "地图服务暂时连不上，请稍后再试"
FRIENDLY_ADDRESS = "有一个地址没识别出来，换个说法再说说"
FRIENDLY_POI = "这附近找不到这类地方，换个碰面方式再试试"
FRIENDLY_NO_KEY = "地图查询暂时不可用，请检查服务配置"
FRIENDLY_BAD_KEY = "高德 Key 无效，请确认 .env 里 AMAP_API_KEY 是「Web服务」Key"


def _fail(log_message: str, user_message: str, status_code: int = 422) -> None:
    logger.error("审核未通过：%s", log_message)
    raise HTTPException(status_code=status_code, detail=user_message)


def _parse_count(data: dict) -> int:
    raw = data.get("count", 0)
    try:
        return int(raw)
    except (TypeError, ValueError):
        return 0


def _parse_location(geocode: dict) -> tuple[float, float]:
    location = str(geocode.get("location") or "")
    lng_str, lat_str = location.split(",")
    return float(lng_str), float(lat_str)


async def _get_json(client: httpx.AsyncClient, url: str, params: dict, step_name: str) -> dict:
    try:
        resp = await client.get(url, params=params)
    except httpx.TimeoutException:
        _fail(f"高德请求超时：{step_name}", FRIENDLY_NETWORK, 504)
    except httpx.RequestError:
        _fail(f"高德网络请求失败：{step_name}", FRIENDLY_NETWORK, 502)

    try:
        data = resp.json()
    except ValueError:
        _fail(f"高德返回无法解析：{step_name}", FRIENDLY_FAIL, 502)

    if str(data.get("status")) != "1":
        info = str(data.get("info") or data.get("infocode") or resp.status_code)
        if info in {"INVALID_USER_KEY", "USERKEY_PLAT_NOMATCH", "INVALID_USER_SCODE"}:
            _fail(
                f"高德 Key 无效：{step_name}，info={info}，key 长度={len(params.get('key') or '')}",
                FRIENDLY_BAD_KEY,
                502,
            )
        _fail(f"高德调用失败：{step_name}，status 非成功，info={info}", FRIENDLY_FAIL, 502)
    return data


async def _geocode(client: httpx.AsyncClient, api_key: str, address: str, label: str) -> tuple[float, float]:
    data = await _get_json(
        client,
        GEOCODE_URL,
        {"key": api_key, "address": address, "output": "JSON"},
        f"地理编码（{label}：{address}）",
    )
    if _parse_count(data) == 0 or not data.get("geocodes"):
        _fail(
            f"地址未能识别：{label}「{address}」地理编码 count 为 0",
            FRIENDLY_ADDRESS,
        )
    try:
        return _parse_location(data["geocodes"][0])
    except (KeyError, IndexError, ValueError, TypeError):
        _fail(f"地址解析异常：{label}「{address}」缺少经纬度", FRIENDLY_ADDRESS)


async def search_meeting_places(address_a: str, address_b: str, category: str) -> dict:
    env = dotenv_values(_ENV_PATH)
    key = (env.get("AMAP_API_KEY") or "").strip().strip('"').strip("'")
    if not key:
        _fail("地图查询失败：未配置高德 AMAP_API_KEY", FRIENDLY_NO_KEY, 500)
    if len(key) != 32:
        _fail(
            f"地图查询失败：AMAP_API_KEY 长度是 {len(key)}，高德 Web 服务 Key 应为 32 位",
            FRIENDLY_BAD_KEY,
            502,
        )

    addr_a = (address_a or "").strip()
    addr_b = (address_b or "").strip()
    kind = (category or "").strip() or "咖啡店"
    if not addr_a or not addr_b:
        _fail("地图查询失败：缺少 address_a 或 address_b", FRIENDLY_ADDRESS)

    logger.info("开始搜索碰面地点：%s × %s，类型 %s", addr_a, addr_b, kind)

    async with httpx.AsyncClient(timeout=15.0, trust_env=False) as client:
        lng_a, lat_a = await _geocode(client, key, addr_a, "我的地址")
        logger.info("审核通过：我的地址已定位 (%.6f, %.6f)", lng_a, lat_a)
        lng_b, lat_b = await _geocode(client, key, addr_b, "朋友的地址")
        logger.info("审核通过：朋友地址已定位 (%.6f, %.6f)", lng_b, lat_b)
        mid_lng = (lng_a + lng_b) / 2
        mid_lat = (lat_a + lat_b) / 2
        around = await _get_json(
            client,
            AROUND_URL,
            {
                "key": key,
                "location": f"{mid_lng},{mid_lat}",
                "keywords": kind,
                "offset": 3,
                "radius": 3000,
                "output": "JSON",
            },
            f"周边搜索（中点附近的{kind}）",
        )

    pois = around.get("pois") or []
    if not isinstance(pois, list) or len(pois) == 0:
        _fail(
            f"中点周边没有地点：category「{kind}」，中点 ({mid_lng:.6f},{mid_lat:.6f})",
            FRIENDLY_POI,
        )

    places = []
    for poi in pois[:3]:
        name = str(poi.get("name") or "").strip()
        address = str(poi.get("address") or "").strip()
        if name:
            places.append({"name": name, "address": address})
    if not places:
        _fail(
            f"中点周边 POI 无效：category「{kind}」返回了空名称",
            FRIENDLY_POI,
        )

    names = "、".join(place["name"] for place in places)
    logger.info(
        "审核通过：中点 (%.6f, %.6f) 附近找到 %s 个地点：%s",
        mid_lng,
        mid_lat,
        len(places),
        names,
    )
    return {
        "midpoint": {"lng": mid_lng, "lat": mid_lat},
        "places": places,
    }
