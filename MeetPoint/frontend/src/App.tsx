import { useState } from "react";
import axios from "axios";
import VoiceRecorder from "./components/VoiceRecorder";
import ResultCard from "./components/ResultCard";
import { submitMeet, type MeetResponse } from "./api/meet";
import "./App.css";

type AppState =
  | { phase: "idle" }
  | { phase: "loading"; step: string }
  | { phase: "result"; data: MeetResponse }
  | { phase: "error"; message: string };

const LOADING_STEPS = [
  "正在识别语音…",
  "正在理解您说的内容…",
  "正在查询地址坐标…",
  "正在搜索中间地点…",
  "正在生成推荐文案…",
  "正在合成语音…",
];

export default function App() {
  const [appState, setAppState] = useState<AppState>({ phase: "idle" });
  const stepTimers = useState<ReturnType<typeof setInterval>[]>([])[0];

  const handleSubmit = async (blob: Blob, mimeType: string) => {
    // 滚动展示假进度步骤（视觉反馈，实际由后端串行完成）
    let stepIdx = 0;
    setAppState({ phase: "loading", step: LOADING_STEPS[0] });

    const timer = setInterval(() => {
      stepIdx = Math.min(stepIdx + 1, LOADING_STEPS.length - 1);
      setAppState({ phase: "loading", step: LOADING_STEPS[stepIdx] });
    }, 3000);
    stepTimers.push(timer);

    try {
      const result = await submitMeet(blob, mimeType);
      clearInterval(timer);
      setAppState({ phase: "result", data: result });
    } catch (err) {
      clearInterval(timer);
      let msg = "未知错误，请重试";
      if (axios.isAxiosError(err)) {
        const data = err.response?.data as { message?: string } | undefined;
        msg = data?.message ?? err.message;
      }
      setAppState({ phase: "error", message: msg });
    }
  };

  const reset = () => setAppState({ phase: "idle" });

  return (
    <div className="app">
      <header className="app-header">
        <h1>📍 MeetPoint</h1>
        <p className="subtitle">说出两人出发地，帮你找到中间最合适的碰面地点</p>
      </header>

      <main className="app-main">
        {appState.phase !== "result" && (
          <VoiceRecorder
            onSubmit={handleSubmit}
            disabled={appState.phase === "loading"}
          />
        )}

        {appState.phase === "loading" && (
          <div className="loading-box">
            <div className="spinner" />
            <p className="loading-step">{appState.step}</p>
          </div>
        )}

        {appState.phase === "error" && (
          <div className="error-box">
            <p>❌ {appState.message}</p>
            <button className="btn btn-retry" onClick={reset}>
              重新录音
            </button>
          </div>
        )}

        {appState.phase === "result" && (
          <>
            <ResultCard result={appState.data} />
            <button className="btn btn-retry" onClick={reset}>
              🔄 再约一次
            </button>
          </>
        )}
      </main>
    </div>
  );
}
