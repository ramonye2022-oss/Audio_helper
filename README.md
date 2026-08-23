# Audio Helper

语音约碰面地点助手：说一句话，帮你和朋友找中间的碰面地点。

按住说话，例如「我在杭州东站，朋友在蒋村地铁站，在哪碰面合适」。松开后，系统会识别语音、抽出两个地址、在中点附近搜推荐地点，并自动播报一句推荐。

当前可用的本地组合是：仓库根目录的 `frontend/`（端口 5175）+ `MeetPoint/backend/`（端口 8003）。根目录 `backend/` 是同一条链路的平行实现，环境变量名称相同。

## 链路

```mermaid
flowchart LR
  A[按住说话] --> B[POST /upload]
  B --> C[POST /asr<br/>百炼 ASR]
  C --> D[POST /extract<br/>DeepSeek]
  D --> E[POST /search<br/>高德 Web 服务]
  E --> F[POST /finalize<br/>DeepSeek 文案 + 百炼 TTS]
  F --> G[页面展示并自动播报]
```

1. 浏览器录音，上传到后端 `storage/`
2. 百炼 ASR 把音频转成文字
3. DeepSeek 抽出「我的地址 / 朋友地址 / 想做什么」
4. 高德把两个地址编码成坐标，取中点，搜附近地点
5. DeepSeek 写成一句播报，百炼 TTS 合成语音，前端自动播放

## 技术栈

| 层 | 技术 |
|---|---|
| 前端 | React 18、Vite、Axios，开发端口 5175 |
| 后端 | Python、FastAPI、httpx、uvicorn，端口 8003 |
| 语音识别 | 阿里百炼 ASR（`qwen3-asr-flash`） |
| 地址抽取 / 播报文案 | DeepSeek（`deepseek-v4-flash`） |
| 地图 | 高德 Web 服务 API（地理编码 + 周边搜索） |
| 语音播报 | 阿里百炼 TTS（`qwen3-tts-flash`，音色 Cherry） |

## 本地运行

需要本机已安装 Python 3、Node.js、npm。密钥只放在 `.env`，不要提交到 Git。

### 1. 后端

```bash
cd MeetPoint/backend
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # 填入下方三个变量，不要提交这个文件
uvicorn main:app --port 8003 --reload
```

如果走根目录那套后端，把上面的 `cd MeetPoint/backend` 换成 `cd backend`，其余步骤相同。

### 2. 前端（另开一个终端）

```bash
cd frontend
npm install
npm run dev
```

浏览器打开 http://localhost:5175 。前端请求发往 http://localhost:8003 。

### 3. `backend/.env` 环境变量

只写变量名和占位符，不要填真实 Key：

```
AMAP_API_KEY=your_amap_web_service_key
BAILIAN_API_KEY=your_alibaba_bailian_key
DEEPSEEK_API_KEY=your_deepseek_key
```

说明：

- `AMAP_API_KEY`：高德控制台里的 **Web 服务** Key，应为 32 位
- `BAILIAN_API_KEY`：阿里云百炼，ASR 和 TTS 共用
- `DEEPSEEK_API_KEY`：DeepSeek，抽取地址和生成播报语共用

`MeetPoint/backend/.env` 与根目录 `backend/.env` 用同一组变量名。改完 Key 后请重启 uvicorn，或确认 `--reload` 已重新加载。

## 已知限制

- `/search` 只接收已经拆好的两个地址，不能把整句口语直接 POST 到这个接口；整句应走页面上的按住说话，或先调 `/extract`
- 高德 Key 必须是 Web 服务类型；Key 无效时搜索会失败
- 浏览器可能拦截自动播放，这时需要点页面上的播放器
- 录音格式以 Chrome / Edge 的 webm 为主，Safari 可能不稳定
- 仓库里有两套后端目录，改功能时要确认自己启动的是哪一套

## 下一步

- 把推荐地点画到地图上，而不只是文字列表
- 收口部署（前端静态托管 + 后端常驻进程）
- 播报里带上第二、第三备选
- 用定位补充「我在这儿」，减少口述地址的歧义
