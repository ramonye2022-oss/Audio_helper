from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    amap_api_key: str
    bailian_api_key: str
    deepseek_api_key: str

    # 高德 Web 服务
    amap_geocode_url: str = "https://restapi.amap.com/v3/geocode/geo"
    amap_around_url: str = "https://restapi.amap.com/v3/place/around"

    # 阿里百炼
    bailian_asr_url: str = "https://dashscope.aliyuncs.com/api/v1/services/audio/asr/transcription"
    bailian_tts_url: str = "https://dashscope.aliyuncs.com/api/v1/services/audio/tts/synthesis"

    # DeepSeek（OpenAI 兼容接口）
    deepseek_base_url: str = "https://api.deepseek.com/v1"

    # 周边搜索默认参数
    search_radius: int = 1000
    search_max_radius: int = 3000
    search_offset: int = 5


settings = Settings()
