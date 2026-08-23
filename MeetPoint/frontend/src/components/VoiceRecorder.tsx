import { useRef, useState } from "react";

type RecordingState = "idle" | "recording";

interface Props {
  onSubmit: (blob: Blob, mimeType: string) => void;
  disabled: boolean;
}

/** 选取浏览器支持的最佳音频格式 */
function getSupportedMimeType(): string {
  const candidates = [
    "audio/webm;codecs=opus",
    "audio/webm",
    "audio/ogg;codecs=opus",
    "audio/ogg",
    "audio/mp4",
  ];
  for (const type of candidates) {
    if (MediaRecorder.isTypeSupported(type)) return type;
  }
  return "";
}

export default function VoiceRecorder({ onSubmit, disabled }: Props) {
  const [state, setState] = useState<RecordingState>("idle");
  const mediaRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);

  const start = async () => {
    if (disabled) return;
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mimeType = getSupportedMimeType();
      const recorder = new MediaRecorder(stream, mimeType ? { mimeType } : {});
      chunksRef.current = [];

      recorder.ondataavailable = (e) => {
        if (e.data.size > 0) chunksRef.current.push(e.data);
      };

      recorder.onstop = () => {
        const blob = new Blob(chunksRef.current, {
          type: mimeType || "audio/webm",
        });
        stream.getTracks().forEach((t) => t.stop());
        onSubmit(blob, mimeType || "audio/webm");
      };

      recorder.start(200); // 每 200ms 触发一次 ondataavailable
      mediaRef.current = recorder;
      setState("recording");
    } catch {
      alert("无法访问麦克风，请确认已授予录音权限。");
    }
  };

  const stop = () => {
    mediaRef.current?.stop();
    setState("idle");
  };

  return (
    <div className="recorder">
      {state === "idle" ? (
        <button
          className="btn btn-record"
          onClick={start}
          disabled={disabled}
          aria-label="开始录音"
        >
          <span className="mic-icon">🎙</span>
          <span>按住说话</span>
        </button>
      ) : (
        <button
          className="btn btn-stop"
          onClick={stop}
          aria-label="停止录音"
        >
          <span className="pulse-dot" />
          <span>松开发送</span>
        </button>
      )}
      <p className="hint">
        {state === "idle"
          ? "例：我在杭州东站，朋友在西湖龙翔桥，找个中间的咖啡店"
          : "正在录音……"}
      </p>
    </div>
  );
}
