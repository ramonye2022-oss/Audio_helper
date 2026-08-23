from pathlib import Path

from dotenv import dotenv_values
from fastapi import FastAPI
from fastapi.responses import PlainTextResponse

# 只从本目录 .env 读配置，不读、不合并系统环境变量
_ENV_PATH = Path(__file__).resolve().parent / ".env"
settings = dotenv_values(_ENV_PATH)

app = FastAPI(title="MeetPoint Backend")


@app.get("/", response_class=PlainTextResponse)
async def get_root():
    return "语音约碰面后端已启动"


@app.get("/health")
async def health():
    return {"status": "ok"}
