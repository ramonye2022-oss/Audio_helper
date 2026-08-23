import axios from "axios";

export interface POI {
  name: string;
  address: string;
  lat: number;
  lng: number;
  distance: number;
}

export interface GeoPoint {
  lat: number;
  lng: number;
  formatted_address: string;
}

export interface MeetResponse {
  asr_text: string;
  location_a: string;
  location_b: string;
  activity: string;
  midpoint: GeoPoint;
  places: POI[];
  summary: string;
  audio_base64: string;
}

export interface ErrorResponse {
  code: string;
  message: string;
}

/**
 * 上传录音，返回碰面推荐结果。
 * vite proxy 将 /api/** 转发到后端 :8003。
 */
export async function submitMeet(
  audioBlob: Blob,
  mimeType: string
): Promise<MeetResponse> {
  const form = new FormData();
  form.append("audio_file", audioBlob, "recording.webm");
  form.append("mime_type", mimeType);

  const resp = await axios.post<MeetResponse>("/api/meet", form, {
    headers: { "Content-Type": "multipart/form-data" },
    timeout: 90_000, // 整条链路最多 90s
  });

  return resp.data;
}
