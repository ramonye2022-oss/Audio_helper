import { useEffect, useRef } from "react";

interface Props {
  audioBase64: string; // base64 编码的音频（wav）
}

export default function AudioPlayer({ audioBase64 }: Props) {
  const audioRef = useRef<HTMLAudioElement | null>(null);

  useEffect(() => {
    if (!audioBase64) return;

    // 构建 data URI 并自动播放
    const dataUri = `data:audio/wav;base64,${audioBase64}`;
    const audio = new Audio(dataUri);
    audioRef.current = audio;
    audio.play().catch(() => {
      // 部分浏览器自动播放策略限制，静默处理；用户可点击手动播放
    });

    return () => {
      audio.pause();
    };
  }, [audioBase64]);

  if (!audioBase64) return null;

  return (
    <div className="audio-player">
      <audio
        controls
        src={`data:audio/wav;base64,${audioBase64}`}
        style={{ width: "100%" }}
      />
    </div>
  );
}
