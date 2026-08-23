"""
数据审核层：校验高德返回数据合理性，快速失败，给出明确错误码。
"""

from models import GeoPoint, POI


# 中国大陆 + 港澳台合理经纬度范围
_LNG_MIN, _LNG_MAX = 73.0, 135.5
_LAT_MIN, _LAT_MAX = 3.0, 53.5


class ValidationError(Exception):
    """携带 code 和 message，由 router 转为结构化 ErrorResponse。"""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def validate_geo_point(point: GeoPoint, label: str) -> None:
    """校验单个坐标点是否在中国合理范围内。"""
    if not (_LNG_MIN <= point.lng <= _LNG_MAX):
        raise ValidationError(
            "GEO_OUT_OF_RANGE",
            f"{label} 经度 {point.lng} 超出合理范围，请检查地址是否正确",
        )
    if not (_LAT_MIN <= point.lat <= _LAT_MAX):
        raise ValidationError(
            "GEO_OUT_OF_RANGE",
            f"{label} 纬度 {point.lat} 超出合理范围，请检查地址是否正确",
        )


def validate_places(places: list[POI]) -> None:
    """确保至少有一个 POI 结果。"""
    if not places:
        raise ValidationError(
            "NO_PLACES_FOUND",
            "中点附近未找到匹配的地点，请尝试描述更宽泛的活动类型",
        )


def validate_all(
    geo_a: GeoPoint,
    geo_b: GeoPoint,
    midpt: GeoPoint,
    places: list[POI],
) -> None:
    """一次性审核所有数据。"""
    validate_geo_point(geo_a, "地址A")
    validate_geo_point(geo_b, "地址B")
    validate_geo_point(midpt, "中间位置")
    validate_places(places)
