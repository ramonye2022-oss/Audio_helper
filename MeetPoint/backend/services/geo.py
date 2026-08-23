"""
高德 Web 服务 API
- 地理编码：/v3/geocode/geo
- 周边搜索：/v3/place/around
- 中点计算：纯数学（Haversine 中点）
"""

import asyncio
import math
import httpx

from config import settings
from models import GeoPoint, POI, NLUResult


# ── 地理编码 ──────────────────────────────────────────────────

async def geocode(address: str, city: str = "") -> GeoPoint:
    """
    将地址文字转为经纬度。
    :raises RuntimeError: 高德返回非正常结果
    """
    params: dict[str, str] = {
        "key": settings.amap_api_key,
        "address": address,
        "output": "JSON",
    }
    if city:
        params["city"] = city

    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(settings.amap_geocode_url, params=params)

    if resp.status_code != 200:
        raise RuntimeError(
            f"高德地理编码 HTTP {resp.status_code}：{resp.text[:200]}"
        )

    data = resp.json()
    if data.get("status") != "1" or not data.get("geocodes"):
        raise RuntimeError(
            f"高德地理编码无结果，address=「{address}」，响应：{data}"
        )

    first = data["geocodes"][0]
    lng_str, lat_str = first["location"].split(",")

    return GeoPoint(
        lat=float(lat_str),
        lng=float(lng_str),
        formatted_address=first.get("formatted_address", address),
    )


async def geocode_both(nlu: NLUResult) -> tuple[GeoPoint, GeoPoint]:
    """并发地理编码两个地址。"""
    geo_a, geo_b = await asyncio.gather(
        geocode(nlu.location_a, nlu.city),
        geocode(nlu.location_b, nlu.city),
    )
    return geo_a, geo_b


# ── 中点计算 ──────────────────────────────────────────────────

def midpoint(a: GeoPoint, b: GeoPoint) -> GeoPoint:
    """
    Haversine 球面中点。城市级距离下误差忽略不计。
    """
    lat1 = math.radians(a.lat)
    lat2 = math.radians(b.lat)
    lng1 = math.radians(a.lng)
    lng2 = math.radians(b.lng)

    d_lng = lng2 - lng1
    bx = math.cos(lat2) * math.cos(d_lng)
    by = math.cos(lat2) * math.sin(d_lng)

    mid_lat = math.atan2(
        math.sin(lat1) + math.sin(lat2),
        math.sqrt((math.cos(lat1) + bx) ** 2 + by**2),
    )
    mid_lng = lng1 + math.atan2(by, math.cos(lat1) + bx)

    return GeoPoint(
        lat=round(math.degrees(mid_lat), 6),
        lng=round(math.degrees(mid_lng), 6),
        formatted_address="中间位置",
    )


# ── 周边 POI 搜索 ─────────────────────────────────────────────

async def _search_around(
    center: GeoPoint, keyword: str, radius: int
) -> list[POI]:
    """单次周边搜索，返回 POI 列表（可能为空）。"""
    params = {
        "key": settings.amap_api_key,
        "location": f"{center.lng},{center.lat}",
        "keywords": keyword,
        "radius": str(radius),
        "offset": str(settings.search_offset),
        "page": "1",
        "extensions": "base",
        "output": "JSON",
    }

    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(settings.amap_around_url, params=params)

    if resp.status_code != 200:
        raise RuntimeError(
            f"高德周边搜索 HTTP {resp.status_code}：{resp.text[:200]}"
        )

    data = resp.json()
    if data.get("status") != "1":
        raise RuntimeError(f"高德周边搜索接口异常：{data}")

    pois: list[POI] = []
    for p in data.get("pois", []):
        try:
            lng_p, lat_p = p["location"].split(",")
            pois.append(
                POI(
                    name=p.get("name", "未知"),
                    address=p.get("address") or p.get("vicinity") or "",
                    lat=float(lat_p),
                    lng=float(lng_p),
                    distance=int(p.get("distance", 0)),
                )
            )
        except Exception:
            continue

    return pois


async def search_nearby(center: GeoPoint, keyword: str) -> list[POI]:
    """
    以指数扩大半径重试：1000m → 2000m → 3000m。
    :raises RuntimeError: 三次均无结果
    """
    radius = settings.search_radius
    while radius <= settings.search_max_radius:
        pois = await _search_around(center, keyword, radius)
        if pois:
            return pois
        radius += 1000

    raise RuntimeError(
        f"中点附近 {settings.search_max_radius}m 内未找到「{keyword}」相关地点"
    )
