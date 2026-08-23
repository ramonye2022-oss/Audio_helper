import type { MeetResponse } from "../api/meet";
import AudioPlayer from "./AudioPlayer";

interface Props {
  result: MeetResponse;
}

export default function ResultCard({ result }: Props) {
  return (
    <div className="result-card">
      {/* 语音播放 */}
      <AudioPlayer audioBase64={result.audio_base64} />

      {/* 推荐文案 */}
      <p className="summary">{result.summary}</p>

      {/* 识别信息 */}
      <div className="meta-row">
        <span className="tag">🗣 识别内容</span>
        <span className="meta-text">「{result.asr_text}」</span>
      </div>

      <div className="locations">
        <div className="location-item">
          <span className="label">A 的出发地</span>
          <span className="value">{result.location_a}</span>
        </div>
        <div className="divider">⇄</div>
        <div className="location-item">
          <span className="label">B 的出发地</span>
          <span className="value">{result.location_b}</span>
        </div>
      </div>

      {/* 推荐地点列表 */}
      <h3 className="places-title">📍 推荐碰面地点</h3>
      <ul className="places-list">
        {result.places.map((p, i) => (
          <li key={i} className="place-item">
            <div className="place-name">
              <span className="place-rank">{i + 1}</span>
              {p.name}
            </div>
            {p.address && (
              <div className="place-address">📌 {p.address}</div>
            )}
            {p.distance > 0 && (
              <div className="place-distance">距中点约 {p.distance} 米</div>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}
