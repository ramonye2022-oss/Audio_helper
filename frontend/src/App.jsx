import { useEffect, useRef, useState } from 'react'
import api from './api'
import './App.css'

function pickWebmMime() {
  const candidates = ['audio/webm;codecs=opus', 'audio/webm']
  return candidates.find((type) => window.MediaRecorder?.isTypeSupported(type)) || 'audio/webm'
}

function formatSize(bytes) {
  if (bytes < 1024) return `${bytes} B`
  return `${(bytes / 1024).toFixed(1)} KB`
}

function formatDuration(seconds) {
  if (!Number.isFinite(seconds) || seconds < 0) return '--'
  const whole = Math.round(seconds)
  const mm = String(Math.floor(whole / 60)).padStart(2, '0')
  const ss = String(whole % 60).padStart(2, '0')
  return `${mm}:${ss}`
}

function audioUrlFromBase64(base64, mimeType) {
  const binary = atob(base64)
  const bytes = new Uint8Array(binary.length)
  for (let i = 0; i < binary.length; i += 1) {
    bytes[i] = binary.charCodeAt(i)
  }
  return URL.createObjectURL(new Blob([bytes], { type: mimeType || 'audio/wav' }))
}

function App() {
  const [recording, setRecording] = useState(false)
  const [clip, setClip] = useState(null)
  const [uploadedName, setUploadedName] = useState('')
  const [transcript, setTranscript] = useState('')
  const [extracted, setExtracted] = useState(null)
  const [places, setPlaces] = useState([])
  const [searchMessage, setSearchMessage] = useState('')
  const [broadcast, setBroadcast] = useState(null)
  const [error, setError] = useState('')

  const mediaRecorderRef = useRef(null)
  const chunksRef = useRef([])
  const streamRef = useRef(null)
  const startedAtRef = useRef(0)
  const objectUrlRef = useRef('')
  const broadcastUrlRef = useRef('')
  const broadcastPlayerRef = useRef(null)
  const holdingRef = useRef(false)

  useEffect(() => {
    return () => {
      stopTracks()
      if (objectUrlRef.current) URL.revokeObjectURL(objectUrlRef.current)
      if (broadcastUrlRef.current) URL.revokeObjectURL(broadcastUrlRef.current)
    }
  }, [])

  useEffect(() => {
    const player = broadcastPlayerRef.current
    if (!broadcast?.url || !player) return
    player.play().catch(() => {})
  }, [broadcast])

  function stopTracks() {
    streamRef.current?.getTracks().forEach((track) => track.stop())
    streamRef.current = null
  }

  async function uploadRecording(file) {
    const formData = new FormData()
    formData.append('file', file)
    const { data } = await api.post('/upload', formData)
    if (data?.success && data.filename) {
      setUploadedName(data.filename)
    } else {
      throw new Error('upload failed')
    }
  }

  async function recognizeRecording(file) {
    const formData = new FormData()
    formData.append('file', file)
    try {
      const { data } = await api.post('/asr', formData, { timeout: 60000 })
      if (data?.text) {
        setTranscript(data.text)
        return data.text
      }
      setError('没有听清你说的话，请再说一次')
      return ''
    } catch (err) {
      const detail = err.response?.data?.detail
      setError(typeof detail === 'string' ? detail : '语音识别失败，请稍后再试')
      return ''
    }
  }

  async function extractFromText(text) {
    try {
      const { data } = await api.post('/extract', { text }, { timeout: 60000 })
      if (data?.address_a && data?.address_b) {
        const payload = {
          address_a: data.address_a,
          address_b: data.address_b,
          category: data.category || '咖啡店',
        }
        setExtracted(payload)
        return payload
      }
      setError('没能理解你说的两个地点，请再说一次')
      return null
    } catch (err) {
      const detail = err.response?.data?.detail
      setError(typeof detail === 'string' ? detail : '信息提取失败，请稍后再试')
      return null
    }
  }

  async function searchPlaces(slots) {
    try {
      const { data } = await api.post(
        '/search',
        {
          address_a: slots.address_a,
          address_b: slots.address_b,
          category: slots.category,
        },
        { timeout: 30000 },
      )
      const list = Array.isArray(data?.places) ? data.places : []
      setPlaces(list)
      setSearchMessage('')
      if (!data?.midpoint || list.length === 0) {
        return null
      }
      return { midpoint: data.midpoint, places: list }
    } catch (err) {
      const detail = err.response?.data?.detail
      setPlaces([])
      setSearchMessage(typeof detail === 'string' ? detail : '查找碰面地点失败，请稍后再试')
      return null
    }
  }

  async function finalizeBroadcast(payload) {
    try {
      const { data } = await api.post('/finalize', payload, { timeout: 90000 })
      if (!data?.audio_base64) {
        setError('语音播报生成失败，请稍后再试')
        return
      }
      if (broadcastUrlRef.current) URL.revokeObjectURL(broadcastUrlRef.current)
      const url = audioUrlFromBase64(data.audio_base64, data.mime_type)
      broadcastUrlRef.current = url
      setBroadcast({
        url,
        script: data.script || '',
      })
    } catch (err) {
      const detail = err.response?.data?.detail
      setError(typeof detail === 'string' ? detail : '语音播报生成失败，请稍后再试')
    }
  }

  async function afterRecorded(file) {
    try {
      await uploadRecording(file)
    } catch {
      setError('上传失败，请确认后端已在 8003 端口启动')
      return
    }
    const text = await recognizeRecording(file)
    if (!text) return
    const slots = await extractFromText(text)
    if (!slots) return
    const found = await searchPlaces(slots)
    if (found) {
      await finalizeBroadcast(found)
    }
  }

  async function startRecording() {
    if (recording || mediaRecorderRef.current) return
    if (!window.MediaRecorder) {
      setError('当前浏览器不支持 MediaRecorder')
      return
    }

    holdingRef.current = true
    setError('')
    setTranscript('')
    setExtracted(null)
    setPlaces([])
    setSearchMessage('')
    if (broadcastUrlRef.current) {
      URL.revokeObjectURL(broadcastUrlRef.current)
      broadcastUrlRef.current = ''
    }
    setBroadcast(null)
    setRecording(true)

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      if (!holdingRef.current) {
        stream.getTracks().forEach((track) => track.stop())
        setRecording(false)
        return
      }

      streamRef.current = stream
      chunksRef.current = []
      const mimeType = pickWebmMime()
      const recorder = new MediaRecorder(stream, { mimeType })
      mediaRecorderRef.current = recorder

      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) chunksRef.current.push(event.data)
      }

      recorder.onstop = () => {
        const blob = new Blob(chunksRef.current, { type: 'audio/webm' })
        const file = new File([blob], 'recording.webm', {
          type: 'audio/webm',
          lastModified: Date.now(),
        })
        if (objectUrlRef.current) URL.revokeObjectURL(objectUrlRef.current)
        const url = URL.createObjectURL(file)
        objectUrlRef.current = url
        const elapsed = (Date.now() - startedAtRef.current) / 1000
        setClip({
          url,
          size: file.size,
          duration: elapsed,
          name: file.name,
        })
        mediaRecorderRef.current = null
        stopTracks()
        afterRecorded(file)
      }

      startedAtRef.current = Date.now()
      recorder.start()
    } catch {
      holdingRef.current = false
      setRecording(false)
      setError('无法使用麦克风，请在浏览器里允许麦克风权限')
    }
  }

  function stopRecording() {
    holdingRef.current = false
    const recorder = mediaRecorderRef.current
    if (recorder && recorder.state !== 'inactive') {
      recorder.stop()
    }
    setRecording(false)
  }

  function handlePointerDown(event) {
    event.preventDefault()
    event.currentTarget.setPointerCapture(event.pointerId)
    startRecording()
  }

  function handlePointerUp(event) {
    if (event.currentTarget.hasPointerCapture(event.pointerId)) {
      event.currentTarget.releasePointerCapture(event.pointerId)
    }
    stopRecording()
  }

  return (
    <div className="page">
      <header className="header">
        <h1>语音约碰面</h1>
        <p className="subtitle">说一句话，找到中间最合适的地方</p>
      </header>

      <button
        type="button"
        className={`record-btn${recording ? ' recording' : ''}`}
        onPointerDown={handlePointerDown}
        onPointerUp={handlePointerUp}
        onPointerCancel={handlePointerUp}
        aria-pressed={recording}
        aria-label={recording ? '正在录音，松开结束' : '按住录音'}
      >
        <span className="record-dot" />
        <span className="record-label">{recording ? '录音中' : '按住说话'}</span>
      </button>

      {error ? <p className="error">{error}</p> : null}

      {clip ? (
        <section className="clip" aria-label="本次录音">
          <h2>本次录音</h2>
          <p className="clip-meta">
            {clip.name} · 时长 {formatDuration(clip.duration)} · 大小 {formatSize(clip.size)}
          </p>
          <audio className="clip-player" src={clip.url} controls preload="metadata" />
        </section>
      ) : null}

      <section className="results" aria-label="识别与推荐结果">
        <div className="result-block">
          <h2>已上传文件</h2>
          <p>{uploadedName || '录音结束后会自动上传，文件名显示在这里'}</p>
        </div>
        <div className="result-block">
          <h2>识别文字</h2>
          <p>{transcript || '识别结果会显示在这里'}</p>
        </div>
        <div className="result-block">
          <h2>我的地址</h2>
          <p>{extracted?.address_a || '提取后显示在这里'}</p>
        </div>
        <div className="result-block">
          <h2>朋友的地址</h2>
          <p>{extracted?.address_b || '提取后显示在这里'}</p>
        </div>
        <div className="result-block">
          <h2>碰面想做什么</h2>
          <p>{extracted?.category || '提取后显示在这里'}</p>
        </div>
        <div className="result-block">
          <h2>推荐地点</h2>
          {searchMessage ? (
            <p>{searchMessage}</p>
          ) : places.length > 0 ? (
            <ul className="place-list">
              {places.map((place) => (
                <li key={`${place.name}-${place.address}`}>
                  <strong>{place.name}</strong>
                  {place.address ? `　${place.address}` : ''}
                </li>
              ))}
            </ul>
          ) : (
            <p>推荐地点会显示在这里</p>
          )}
        </div>
        <div className="result-block">
          <h2>语音播报</h2>
          {broadcast?.script ? <p>{broadcast.script}</p> : <p>推荐结果出来后会自动播报</p>}
          {broadcast?.url ? (
            <audio
              ref={broadcastPlayerRef}
              className="clip-player"
              src={broadcast.url}
              controls
              preload="auto"
            />
          ) : null}
        </div>
      </section>
    </div>
  )
}

export default App
