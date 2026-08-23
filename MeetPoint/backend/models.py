from pydantic import BaseModel


# ── 内部流转模型 ──────────────────────────────────────────────

class NLUResult(BaseModel):
    location_a: str
    location_b: str
    activity: str
    city: str = ""          # NLU 推断出的同城市名，可为空


class GeoPoint(BaseModel):
    lat: float
    lng: float
    formatted_address: str  # 高德返回的完整地址


class POI(BaseModel):
    name: str
    address: str
    lat: float
    lng: float
    distance: int = 0       # 距中点距离（米）


# ── API 响应模型 ──────────────────────────────────────────────

class MeetResponse(BaseModel):
    asr_text: str           # 原始语音识别文字，供前端展示核查
    location_a: str         # 解析出的地址 A
    location_b: str         # 解析出的地址 B
    activity: str           # 活动类型
    midpoint: GeoPoint
    places: list[POI]
    summary: str            # 生成的自然语言推荐文案
    audio_base64: str       # TTS 结果 base64 编码的 mp3


class ErrorResponse(BaseModel):
    code: str
    message: str
