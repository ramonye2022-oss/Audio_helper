# MeetPoint — 语音约碰面地点

> 两个人想见面，说话就能找到中间最合适的地方。

## 技术栈

| 层 | 技术 |
|---|---|
| 前端 | React 18 + Vite + TypeScript，端口 5175 |
| 后端 | Python FastAPI，端口 8003 |
| ASR | 阿里百炼 `qwen3-asr-flash` |
| NLU/文案 | DeepSeek `deepseek-v4-flash` |
| 地图 | 高德 Web 服务 API |
| TTS | 阿里百炼 `qwen3-tts-flash` |

## 快速启动

### 1. 配置密钥

```bash
cd backend
cp .env.example .env
# 编辑 .env，填入三个 API Key
```

### 2. 启动后端

```bash
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --port 8003 --reload
```

### 3. 启动前端

```bash
cd frontend
npm install
npm run dev
```

浏览器访问 http://localhost:5175

## 目录结构

```
MeetPoint/
├── backend/
│   ├── main.py
│   ├── config.py          # 读取 .env
│   ├── models.py          # Pydantic 数据模型
│   ├── routers/
│   │   └── meet.py        # POST /api/meet
│   └── services/
│       ├── asr.py         # 阿里百炼 ASR
│       ├── nlu.py         # DeepSeek 意图提取
│       ├── geo.py         # 高德地理编码 + 中点 + 周边搜索
│       ├── validator.py   # 数据审核
│       ├── summary.py     # DeepSeek 文案生成
│       └── tts.py         # 阿里百炼 TTS
└── frontend/
    ├── src/
    │   ├── api/meet.ts    # Axios 封装
    │   ├── components/
    │   │   ├── VoiceRecorder.tsx
    │   │   ├── ResultCard.tsx
    │   │   └── AudioPlayer.tsx
    │   └── App.tsx
    └── vite.config.ts     # /api 代理 → :8003
```

## API

```
POST /api/meet
Content-Type: multipart/form-data

Fields:
  audio_file  UploadFile  录音文件（webm/ogg/mp4/wav）
  mime_type   string      MediaRecorder 报告的 MIME 类型

Response 200:
{
  "asr_text":     string,   // 语音识别原文
  "location_a":   string,   // 地址 A
  "location_b":   string,   // 地址 B
  "activity":     string,   // 活动类型
  "midpoint":     { lat, lng, formatted_address },
  "places":       [ { name, address, lat, lng, distance } ],
  "summary":      string,   // 自然语言推荐文案
  "audio_base64": string    // TTS 音频 base64（wav）
}
```
