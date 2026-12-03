import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  Activity,
  AlertOctagon,
  AlertTriangle,
  ArrowRight,
  Bell,
  BellRing,
  Camera as CameraIcon,
  Check,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Clock,
  Eye,
  Film,
  Flame,
  HelpCircle,
  ImagePlus,
  Layers,
  MapPin,
  Maximize2,
  Play,
  Plus,
  Radio,
  RefreshCw,
  Repeat,
  ScanFace,
  Search,
  Settings2,
  Shield,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Square,
  Trash2,
  UploadCloud,
  UserCheck,
  UserRoundPlus,
  UsersRound,
  Video,
  Wifi,
  X,
  XCircle,
  Zap,
} from 'lucide-react'
import { api } from './api'
import type { Camera, CameraSource, DetectionEvent, FaceCompareResult, SampleStudentTemplate, Stats, Student } from './types'

type Tab = 'monitor' | 'events' | 'students'
type CameraPayload = Omit<Camera, 'status' | 'fps' | 'last_seen' | 'error'>

const emptyStats: Stats = {
  cameras_total: 0,
  cameras_online: 0,
  events_today: 0,
  high_risk_today: 0,
  avg_score_today: 0,
  gpu_name: null,
  gpu_memory_used_mb: null,
  gpu_memory_total_mb: null,
  model_ready: false,
  model_path: '',
  students_enrolled: 0,
  face_recognition_enabled: false,
}

const ALERT_WINDOW_MS = 60_000

const timeOnly = (value: string) =>
  new Intl.DateTimeFormat('vi-VN', { hour: '2-digit', minute: '2-digit', second: '2-digit' }).format(new Date(value))

const dateTime = (value: string) =>
  new Intl.DateTimeFormat('vi-VN', {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    day: '2-digit',
    month: '2-digit',
  }).format(new Date(value))

const percent = (value: number) => `${Math.round(value * 100)}%`
const errText = (reason: unknown, fallback: string) => (reason instanceof Error ? reason.message : fallback)

function violationTitle(event: DetectionEvent) {
  const { device, temporal, hand_mouth } = event.signals
  if (device === 0 && temporal === 0 && hand_mouth === 0) return 'Ảnh chụp bằng chứng thủ công'
  const text = `${event.camera_name} ${event.zone}`.toLowerCase()
  if (text.includes('thuốc lá') || text.includes('cigarette')) return 'Hút thuốc lá điếu'
  if (text.includes('vape') || text.includes('pod')) return 'Sử dụng Vape / Pod điện tử'
  return 'Nghi vấn hút thuốc / vape'
}

function sourceLabel(source: string) {
  if (/^\d+$/.test(source)) return `Cổng phần cứng (Port ${source})`
  if (/^(rtsps?|https?):\/\//i.test(source)) return 'Camera IP (RTSP)'
  return source.split('/').pop() ?? source
}

function slugify(text: string) {
  return (
    text
      .toLowerCase()
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '')
      .replace(/đ/g, 'd')
      .replace(/[^a-z0-9]+/g, '-')
      .replace(/^-+|-+$/g, '')
      .slice(0, 24) || 'cam'
  )
}

function useClock() {
  const [now, setNow] = useState(() => new Date())
  useEffect(() => {
    const timer = window.setInterval(() => setNow(new Date()), 1000)
    return () => window.clearInterval(timer)
  }, [])
  return now
}

/* ======================================================================== */
/* APP ROOT                                                                 */
/* ======================================================================== */

export default function App() {
  const [tab, setTab] = useState<Tab>('monitor')
  const [cameras, setCameras] = useState<Camera[]>([])
  const [sources, setSources] = useState<CameraSource[]>([])
  const [events, setEvents] = useState<DetectionEvent[]>([])
  const [students, setStudents] = useState<Student[]>([])
  const [stats, setStats] = useState<Stats>(emptyStats)
  const [loading, setLoading] = useState(true)
  const [offline, setOffline] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [cameraModal, setCameraModal] = useState<{ mode: 'add' } | { mode: 'edit'; camera: Camera } | null>(null)
  const [inspect, setInspect] = useState<DetectionEvent | null>(null)
  const [toasts, setToasts] = useState<DetectionEvent[]>([])
  const [tick, setTick] = useState(() => Date.now())
  const refreshInFlight = useRef(false)

  const refresh = useCallback(async (includeCatalog = true) => {
    if (refreshInFlight.current) return
    refreshInFlight.current = true
    try {
      const core = await Promise.all([
        api.stats(),
        api.cameras(),
        api.events(),
      ])
      const [s, c, e] = core
      setStats(s)
      setCameras(c)
      setEvents(e)
      if (includeCatalog) {
        const [src, st] = await Promise.all([api.cameraSources(), api.students()])
        setSources(src)
        setStudents(st)
      }
      setOffline(false)
    } catch {
      setOffline(true)
    } finally {
      refreshInFlight.current = false
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void refresh(true)
    const poll = window.setInterval(() => {
      if (document.visibilityState === 'visible') void refresh(false)
    }, 5000)
    const thumbs = window.setInterval(() => {
      if (document.visibilityState === 'visible') setTick(Date.now())
    }, 6000)
    const protocol = location.protocol === 'https:' ? 'wss' : 'ws'
    const socket = new WebSocket(`${protocol}://${location.host}/ws/events`)
    socket.onmessage = (message) => {
      try {
        const payload = JSON.parse(message.data) as { type?: string; data?: DetectionEvent }
        if (payload.type === 'event.created' && payload.data) {
          const created = payload.data
          setToasts((cur) => [created, ...cur.filter((t) => t.id !== created.id)].slice(0, 3))
        }
      } catch {
        /* ignore non-json frames */
      }
      if (document.visibilityState === 'visible') void refresh(false)
    }
    return () => {
      window.clearInterval(poll)
      window.clearInterval(thumbs)
      socket.close()
    }
  }, [refresh])

  useEffect(() => {
    if (!toasts.length) return
    const timer = window.setTimeout(() => setToasts((cur) => cur.slice(0, -1)), 6000)
    return () => window.clearTimeout(timer)
  }, [toasts])

  useEffect(() => {
    if (!error) return
    const timer = window.setTimeout(() => setError(null), 5000)
    return () => window.clearTimeout(timer)
  }, [error])

  // Keep selectedId pointing to a valid camera
  useEffect(() => {
    if (!cameras.length) {
      setSelectedId(null)
    } else if (!selectedId || !cameras.some((c) => c.id === selectedId)) {
      setSelectedId(cameras[0].id)
    }
  }, [cameras, selectedId])

  const run = useCallback(
    async (action: () => Promise<unknown>, fallback: string) => {
      try {
        await action()
        await refresh()
      } catch (reason) {
        setError(errText(reason, fallback))
      }
    },
    [refresh],
  )

  const pending = useMemo(() => events.filter((e) => e.status === 'new' || e.status === 'reviewing').length, [events])
  const selected = cameras.find((c) => c.id === selectedId) ?? null

  return (
    <div className="app">
      <TopBar tab={tab} onTab={setTab} pending={pending} stats={stats} offline={offline} onRefresh={refresh} />

      <main className="app-main">
        {loading ? (
          <div className="loading">
            <RefreshCw className="spin" size={24} />
            <span>Đang kết nối trung tâm giám sát an ninh…</span>
          </div>
        ) : tab === 'monitor' ? (
          <MonitorView
            cameras={cameras}
            selected={selected}
            events={events}
            stats={stats}
            tick={tick}
            onSelect={setSelectedId}
            onAdd={() => setCameraModal({ mode: 'add' })}
            onEdit={(camera) => setCameraModal({ mode: 'edit', camera })}
            onInspect={setInspect}
            onToggle={(camera) =>
              run(
                () => (camera.status === 'online' || camera.status === 'starting' ? api.stopCamera(camera.id) : api.startCamera(camera.id)),
                'Không thể bật/tắt camera',
              )
            }
            onCapture={(camera) =>
              run(async () => {
                const ev = await api.captureEvidence(camera.id)
                setToasts((cur) => [ev, ...cur].slice(0, 3))
              }, 'Không thể chụp ảnh')
            }
            onImportVideo={(camera, file) =>
              run(async () => {
                const uploaded = await api.uploadVideo(file)
                await api.updateCamera(camera.id, { source: uploaded.source, enabled: true })
                if (camera.status !== 'online' && camera.status !== 'starting') await api.startCamera(camera.id)
              }, 'Không thể nhập video')
            }
            onSetSource={(camera, source) =>
              run(async () => {
                await api.updateCamera(camera.id, { source, enabled: true })
                if (camera.status !== 'online' && camera.status !== 'starting') await api.startCamera(camera.id)
              }, 'Không thể đổi luồng')
            }
            sources={sources}
          />
        ) : tab === 'events' ? (
          <EventsView
            events={events}
            onInspect={setInspect}
            onStatus={(ev, status) => run(() => api.updateEvent(ev.id, status), 'Không thể cập nhật')}
          />
        ) : (
          <StudentsView
            students={students}
            onDelete={(s) => run(() => api.deleteStudent(s.id), 'Không thể xoá học sinh')}
            onAdded={refresh}
          />
        )}
      </main>

      {cameraModal && (
        <CameraModal
          camera={cameraModal.mode === 'edit' ? cameraModal.camera : null}
          sources={sources}
          onClose={() => setCameraModal(null)}
          onDelete={async (camera) => {
            await api.deleteCamera(camera.id)
            setCameraModal(null)
            await refresh()
          }}
          onSubmit={async (payload, isNew) => {
            if (isNew) {
              await api.addCamera(payload)
              setSelectedId(payload.id)
            } else {
              await api.updateCamera(payload.id, { name: payload.name, zone: payload.zone, source: payload.source, enabled: true })
              const current = cameras.find((c) => c.id === payload.id)
              if (current && current.status !== 'online' && current.status !== 'starting') await api.startCamera(payload.id)
            }
            setCameraModal(null)
            await refresh()
          }}
        />
      )}

      {inspect && (
        <EventModal
          event={events.find((e) => e.id === inspect.id) ?? inspect}
          onClose={() => setInspect(null)}
          onStatus={(status, note) => run(() => api.updateEvent(inspect.id, status, note), 'Không thể cập nhật')}
          onIdentity={(status) =>
            run(() => api.verifyIdentity(inspect.id, status === 'verified' ? inspect.student_id : null, status), 'Không thể cập nhật')
          }
        />
      )}

      {/* Floating alert toasts */}
      <div className="toasts" aria-live="polite" aria-atomic="false">
        {error && (
          <div className="toast toast--error" role="alert">
            <AlertTriangle size={18} />
            <div className="toast-body">
              <strong>Thông báo hệ thống</strong>
              <span>{error}</span>
            </div>
            <button onClick={() => setError(null)} aria-label="Đóng">
              <X size={15} />
            </button>
          </div>
        )}
        {toasts.map((ev) => (
          <div className="toast toast--violation" key={ev.id}>
            {ev.snapshot_url ? (
              <img src={ev.snapshot_url} alt="Ảnh minh chứng vi phạm" className="toast-img" />
            ) : (
              <div className="toast-icon">
                <Flame size={20} />
              </div>
            )}
            <div className="toast-body">
              <div className="toast-title-row">
                <span className="toast-badge">PHÁT HIỆN VI PHẠM</span>
                <span className="toast-time">{timeOnly(ev.occurred_at)}</span>
              </div>
              <strong>{violationTitle(ev)}</strong>
              <small>
                {ev.camera_name} · {ev.zone}
              </small>
            </div>
            <button
              className="toast-action"
              onClick={() => {
                setInspect(ev)
                setToasts((cur) => cur.filter((t) => t.id !== ev.id))
              }}
            >
              <Eye size={13} />
              <span>Xem</span>
            </button>
          </div>
        ))}
      </div>
    </div>
  )
}

/* ======================================================================== */
/* TOPBAR COMPONENT                                                         */
/* ======================================================================== */

function TopBar({
  tab,
  onTab,
  pending,
  stats,
  offline,
  onRefresh,
}: {
  tab: Tab
  onTab: (t: Tab) => void
  pending: number
  stats: Stats
  offline: boolean
  onRefresh: () => void
}) {
  const now = useClock()
  const [spinning, setSpinning] = useState(false)

  const handleRefresh = () => {
    setSpinning(true)
    onRefresh()
    setTimeout(() => setSpinning(false), 800)
  }

  return (
    <header className="topbar">
      {/* Brand logo & system title */}
      <div className="brand">
        <div className="brand-logo">
          <ShieldCheck size={20} />
          <span className="brand-radar" />
        </div>
        <div className="brand-text">
          <div className="brand-title">
            <strong>VapeGuard</strong>
            <span className="brand-badge">VMS 2.0</span>
          </div>
          <small>Hệ thống giám sát an ninh học đường</small>
        </div>
      </div>

      {/* Main navigation tabs with vibrant active indicators */}
      <nav className="tabs">
        <button className={`tab ${tab === 'monitor' ? 'is-active' : ''}`} onClick={() => onTab('monitor')}>
          <Video size={16} className="tab-icon" />
          <span>Màn hình giám sát</span>
        </button>

        <button className={`tab ${tab === 'events' ? 'is-active' : ''}`} onClick={() => onTab('events')}>
          <ShieldAlert size={16} className="tab-icon" />
          <span>Nhật ký vi phạm</span>
          {pending > 0 && <span className="tab-badge">{pending}</span>}
        </button>

        <button className={`tab ${tab === 'students' ? 'is-active' : ''}`} onClick={() => onTab('students')}>
          <UsersRound size={16} className="tab-icon" />
          <span>Hồ sơ học sinh</span>
        </button>
      </nav>

      {/* System status chips & live digital clock */}
      <div className="topbar-right">
        {/* Camera online status chip */}
        <div className={`chip chip--online ${stats.cameras_online > 0 ? 'chip--active' : ''}`}>
          <span className="beacon-dot" />
          <Radio size={14} />
          <strong>
            {stats.cameras_online}/{stats.cameras_total}
          </strong>
          <span>kênh online</span>
        </div>

        {/* Violations today chip */}
        <div className={`chip ${stats.events_today > 0 ? 'chip--warn' : ''}`}>
          <Flame size={14} className="text-amber" />
          <strong>{stats.events_today}</strong>
          <span>sự cố hôm nay</span>
        </div>

        {offline ? (
          <div className="chip chip--danger">
            <XCircle size={14} />
            <span>Mất kết nối máy chủ</span>
          </div>
        ) : (
          <div
            className={`chip chip--accelerator ${stats.gpu_name ? 'is-gpu' : 'is-cpu'}`}
            title={stats.gpu_name ?? 'Đang suy luận bằng CPU'}
          >
            <Zap size={14} />
            <strong>{stats.gpu_name ? 'GPU' : 'CPU'}</strong>
            <span>{stats.gpu_name ? 'tăng tốc AI' : 'chế độ tương thích'}</span>
          </div>
        )}

        {/* Live clock */}
        <div className="clock-widget">
          <Clock size={14} />
          <span className="clock-time">{now.toLocaleTimeString('vi-VN')}</span>
        </div>

        {/* Refresh button */}
        <button
          className="btn btn--icon btn--ghost"
          onClick={handleRefresh}
          title="Làm mới dữ liệu & ảnh chụp"
          aria-label="Làm mới dữ liệu và ảnh chụp"
        >
          <RefreshCw size={16} className={spinning ? 'spin' : ''} />
        </button>
      </div>
    </header>
  )
}

/* ======================================================================== */
/* MONITOR VIEW (3/4 Screen Stage + Controls + Strip + Side Panel)          */
/* ======================================================================== */

function MonitorView({
  cameras,
  selected,
  events,
  stats,
  tick,
  sources,
  onSelect,
  onAdd,
  onEdit,
  onInspect,
  onToggle,
  onCapture,
  onImportVideo,
  onSetSource,
}: {
  cameras: Camera[]
  selected: Camera | null
  events: DetectionEvent[]
  stats: Stats
  tick: number
  sources: CameraSource[]
  onSelect: (id: string) => void
  onAdd: () => void
  onEdit: (camera: Camera) => void
  onInspect: (event: DetectionEvent) => void
  onToggle: (camera: Camera) => Promise<void>
  onCapture: (camera: Camera) => Promise<void>
  onImportVideo: (camera: Camera, file: File) => Promise<void>
  onSetSource: (camera: Camera, source: string) => Promise<void>
}) {
  const stageRef = useRef<HTMLDivElement | null>(null)
  const fileRef = useRef<HTMLInputElement | null>(null)
  const [busy, setBusy] = useState<string | null>(null)
  const now = useClock()

  const alerts = useMemo(() => {
    const map = new Map<string, DetectionEvent>()
    const cutoff = Date.now() - ALERT_WINDOW_MS
    for (const ev of events) {
      const at = new Date(ev.last_occurred_at ?? ev.occurred_at).getTime()
      if (at >= cutoff && !map.has(ev.camera_id)) map.set(ev.camera_id, ev)
    }
    return map
  }, [events, now]) // eslint-disable-line react-hooks/exhaustive-deps

  const recent = useMemo(
    () => (selected ? events.filter((e) => e.camera_id === selected.id) : events).slice(0, 15),
    [events, selected],
  )

  // Keyboard navigation: Left / Right arrows
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!selected || cameras.length < 2) return
      if ((e.target as HTMLElement)?.tagName === 'INPUT' || (e.target as HTMLElement)?.tagName === 'SELECT') return
      const idx = cameras.findIndex((c) => c.id === selected.id)
      if (e.key === 'ArrowRight') onSelect(cameras[(idx + 1) % cameras.length].id)
      if (e.key === 'ArrowLeft') onSelect(cameras[(idx - 1 + cameras.length) % cameras.length].id)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [cameras, selected, onSelect])

  const step = (dir: 1 | -1) => {
    if (!selected || cameras.length < 2) return
    const idx = cameras.findIndex((c) => c.id === selected.id)
    onSelect(cameras[(idx + dir + cameras.length) % cameras.length].id)
  }

  const withBusy = async (key: string, fn: () => Promise<void>) => {
    setBusy(key)
    try {
      await fn()
    } finally {
      setBusy(null)
    }
  }

  const live = selected && selected.status === 'online'
  const alert = selected ? alerts.get(selected.id) : undefined
  const fileSources = sources.filter((s) => s.kind === 'file' && s.available)
  const usbSources = sources.filter((s) => s.kind === 'usb' && s.available)

  return (
    <div className="monitor">
      {/* ======================================================= */}
      {/* LEFT SECTION (3/4 SCREEN): Stage + Controls + Strip     */}
      {/* ======================================================= */}
      <section className="monitor-left">
        {/* Main large stage */}
        <div className={`stage ${alert ? 'stage--alert' : ''}`} ref={stageRef}>
          {!selected ? (
            <div className="stage-empty">
              <div className="stage-empty-icon">
                <CameraIcon size={48} />
              </div>
              <strong>Chưa chọn kênh camera</strong>
              <p>Thêm camera giám sát mới hoặc nạp video kiểm thử để bắt đầu theo dõi.</p>
              <button className="btn btn--primary" onClick={onAdd}>
                <Plus size={16} />
                <span>Thêm camera ngay</span>
              </button>
            </div>
          ) : live ? (
            <div className="stage-viewport">
              <img
                key={`${selected.id}-${selected.source}`}
                className="stage-video"
                src={`/api/cameras/${selected.id}/stream?src=${encodeURIComponent(selected.source)}`}
                alt={selected.name}
              />
              {/* Lightweight compositor-only overlays: transform/opacity animations. */}
              <div className="stage-scanlines" />
              <div className="stage-scan-beam" />
              <div className="stage-reticle" aria-hidden="true">
                <i />
                <i />
                <i />
                <i />
              </div>
            </div>
          ) : (
            <div className="stage-empty stage-empty--offline">
              <div className="stage-empty-icon stage-empty-icon--offline">
                <Video size={48} />
              </div>
              <strong>
                {selected.status === 'starting'
                  ? 'Đang kết nối camera…'
                  : selected.status === 'error'
                  ? 'Không mở được nguồn camera'
                  : 'Kênh camera đang tạm dừng'}
              </strong>
              <p>{selected.error ?? sourceLabel(selected.source)}</p>
              {selected.status !== 'starting' && (
                <button className="btn btn--primary" onClick={() => void withBusy('toggle', () => onToggle(selected))}>
                  <Play size={16} />
                  <span>Kích hoạt luồng camera</span>
                </button>
              )}
            </div>
          )}

          {/* OSD OVERLAY (On-Screen Display) */}
          {selected && (
            <>
              {/* Top OSD Bar */}
              <div className="stage-overlay stage-overlay--top">
                <div className="osd-left">
                  {/* REC / LIVE badge */}
                  <span className={`osd-rec ${live ? 'osd-rec--live' : ''}`}>
                    <span className="rec-dot" />
                    <span>{live ? 'LIVE · REC' : 'OFFLINE'}</span>
                  </span>

                  {/* Camera Name & Zone tag */}
                  <div className="osd-cam-info">
                    <span className="osd-cam-badge">
                      <CameraIcon size={12} />
                      <strong>{selected.name.split('·')[0].trim() || 'CAM'}</strong>
                    </span>
                    <span className="osd-zone">
                      <MapPin size={12} />
                      <span>{selected.zone}</span>
                    </span>
                  </div>
                </div>

                <div className="osd-right">
                  {/* Stream Resolution & FPS */}
                  {live && (
                    <span className="osd-telemetry">
                      <Activity size={12} />
                      <span>{selected.fps.toFixed(1)} FPS</span>
                      <span className="osd-sep">·</span>
                      <Wifi size={12} />
                      <span>1080p AI</span>
                    </span>
                  )}
                  {/* Timestamp */}
                  <span className="osd-time">
                    <Clock size={12} />
                    <span>{now.toLocaleTimeString('vi-VN')}</span>
                  </span>
                </div>
              </div>

              {/* Stage Navigation Arrows */}
              {cameras.length > 1 && (
                <>
                  <button className="stage-nav stage-nav--left" onClick={() => step(-1)} aria-label="Camera trước">
                    <ChevronLeft size={26} />
                  </button>
                  <button className="stage-nav stage-nav--right" onClick={() => step(1)} aria-label="Camera sau">
                    <ChevronRight size={26} />
                  </button>
                </>
              )}

              <div
                className={`stage-detection-state ${alert ? 'is-violation' : live ? 'is-monitoring' : 'is-idle'}`}
                role="status"
                aria-live="polite"
              >
                <span className="detection-state-icon">
                  {alert ? <ShieldAlert size={16} /> : live ? <ShieldCheck size={16} /> : <Clock size={16} />}
                </span>
                <span className="detection-state-copy">
                  <small>PHÂN TÍCH HÀNH VI</small>
                  <strong>{alert ? 'PHÁT HIỆN VI PHẠM' : live ? 'ĐANG GIÁM SÁT' : 'CHỜ TÍN HIỆU'}</strong>
                </span>
              </div>

              {/* Flashing Violation Alert Banner */}
              {alert && (
                <div
                  className="stage-alert-banner"
                  role="button"
                  tabIndex={0}
                  onClick={() => onInspect(alert)}
                  onKeyDown={(event) => {
                    if (event.key === 'Enter' || event.key === ' ') onInspect(alert)
                  }}
                >
                  <div className="stage-alert-pulse">
                    <Flame size={18} />
                  </div>
                  <div className="stage-alert-content">
                    <strong>PHÁT HIỆN HÀNH VI HÚT THUỐC / VAPE</strong>
                    <span>
                      {alert.camera_name} ({alert.zone}) · {timeOnly(alert.last_occurred_at ?? alert.occurred_at)}
                      {alert.repeat_count > 1 ? ` · Lặp lại ${alert.repeat_count} lần` : ''}
                    </span>
                  </div>
                  <button className="stage-alert-btn">
                    <span>Xem minh chứng</span>
                    <ArrowRight size={14} />
                  </button>
                </div>
              )}
            </>
          )}
        </div>

        {/* Controls bar below the stage */}
        {selected && (
          <div className="controls">
            {/* Source switch dropdown */}
            <div className="controls-group">
              <span className="controls-label">
                <Film size={15} />
                <span>Nguồn luồng:</span>
              </span>
              <select
                className="controls-select"
                value={selected.source}
                onChange={(e) => void withBusy('source', () => onSetSource(selected, e.target.value))}
                disabled={busy === 'source'}
              >
                {usbSources.length > 0 && (
                  <optgroup label="Camera USB đang kết nối">
                    {usbSources.map((source) => (
                      <option key={source.value} value={source.value}>
                        {source.label}
                      </option>
                    ))}
                  </optgroup>
                )}
                <optgroup label="Tệp video kiểm thử học đường">
                  {fileSources.map((s) => (
                    <option key={s.value} value={s.value}>
                      {s.label} ({s.value.split('/').pop()})
                    </option>
                  ))}
                </optgroup>
                {!usbSources.some((s) => s.value === selected.source) &&
                  !fileSources.some((s) => s.value === selected.source) && (
                    <option value={selected.source} disabled>
                      {/^(rtsps?|https?):\/\//i.test(selected.source)
                        ? 'Luồng CCTV hiện tại'
                        : 'Nguồn hiện tại không còn kết nối'}
                    </option>
                  )}
              </select>

              {/* Upload video file button */}
              <input
                ref={fileRef}
                type="file"
                accept="video/*"
                hidden
                onChange={(e) => {
                  const file = e.target.files?.[0]
                  e.target.value = ''
                  if (file) void withBusy('upload', () => onImportVideo(selected, file))
                }}
              />
              <button
                className="btn btn--upload"
                onClick={() => fileRef.current?.click()}
                disabled={busy === 'upload'}
                title="Nhập trực tiếp video từ máy tính vào luồng camera này"
              >
                {busy === 'upload' ? <RefreshCw className="spin" size={15} /> : <UploadCloud size={15} />}
                <span>{busy === 'upload' ? 'Đang nạp video…' : 'Nhập video'}</span>
              </button>
            </div>

            {/* Quick action controls */}
            <div className="controls-actions">
              {live && (
                <button
                  className="btn btn--amber"
                  onClick={() => void withBusy('capture', () => onCapture(selected))}
                  disabled={busy === 'capture'}
                  title="Chụp ảnh bằng chứng ngay tại thời điểm này"
                >
                  <CameraIcon size={15} />
                  <span>Chụp ảnh</span>
                </button>
              )}

              <button
                className={`btn ${live ? 'btn--danger' : 'btn--emerald'}`}
                onClick={() => void withBusy('toggle', () => onToggle(selected))}
                disabled={busy === 'toggle'}
                title={live ? 'Tạm dừng camera' : 'Kích hoạt camera'}
              >
                {live ? <Square size={14} /> : <Play size={14} />}
                <span>{live ? 'Dừng cam' : 'Bật cam'}</span>
              </button>

              <button className="btn btn--icon" onClick={() => onEdit(selected)} title="Cấu hình kênh camera">
                <Settings2 size={16} />
              </button>

              <button
                className="btn btn--icon"
                onClick={() => void stageRef.current?.requestFullscreen?.()}
                title="Mở toàn màn hình (Fullscreen)"
              >
                <Maximize2 size={16} />
              </button>
            </div>
          </div>
        )}

        {/* Camera Thumbnails Strip */}
        <div className="strip-container">
          <div className="strip-header">
            <div className="strip-title">
              <Layers size={14} />
              <span>DANH SÁCH KÊNH CAMERA GIÁM SÁT ({cameras.length})</span>
            </div>
            <span className="strip-hint">Bấm vào camera để đưa lên màn hình lớn · Dùng phím ← → để chuyển kênh</span>
          </div>

          <div className="strip">
            {cameras.map((camera, idx) => {
              const on = camera.status === 'online'
              const isSelected = camera.id === selected?.id
              const hasAlert = alerts.has(camera.id)

              return (
                <button
                  key={camera.id}
                  className={`thumb ${isSelected ? 'is-active' : ''} ${hasAlert ? 'is-alert' : ''}`}
                  onClick={() => onSelect(camera.id)}
                  title={`${camera.name} (${camera.zone})`}
                >
                  <div className="thumb-img-wrap">
                    {on ? (
                      <img
                        src={`/api/cameras/${camera.id}/snapshot?t=${tick}`}
                        alt={camera.name}
                        className="thumb-img"
                        loading="lazy"
                        decoding="async"
                        onError={(e) => (e.currentTarget.style.visibility = 'hidden')}
                        onLoad={(e) => (e.currentTarget.style.visibility = 'visible')}
                      />
                    ) : (
                      <div className="thumb-off-placeholder">
                        <Video size={22} />
                        <span>Tạm dừng</span>
                      </div>
                    )}

                    {/* Channel Number Badge */}
                    <span className="thumb-channel-pill">
                      CAM {String(idx + 1).padStart(2, '0')}
                    </span>

                    {/* Online / Offline Beacon Dot */}
                    <span className={`thumb-status-dot ${on ? 'online' : 'offline'}`} />

                    {/* Hover play prompt */}
                    <div className="thumb-hover-play">
                      <Play size={16} fill="currentColor" />
                    </div>

                    {/* Alert flag */}
                    {hasAlert && (
                      <div className="thumb-alert-pill">
                        <Flame size={11} />
                        <span>SỰ CỐ</span>
                      </div>
                    )}
                  </div>

                  <div className="thumb-caption">
                    <strong className="thumb-title">{camera.name.split('·')[0].trim()}</strong>
                    <span className="thumb-zone">
                      <MapPin size={10} />
                      <span>{camera.zone}</span>
                    </span>
                  </div>
                </button>
              )
            })}

            {/* Add Camera Card */}
            <button className="thumb thumb--add" onClick={onAdd} title="Thêm camera mới">
              <div className="thumb-add-inner">
                <div className="thumb-add-icon">
                  <Plus size={24} />
                </div>
                <strong>Thêm camera</strong>
                <small>Chọn khu vực & cổng</small>
              </div>
            </button>
          </div>
        </div>
      </section>

      {/* ======================================================= */}
      {/* RIGHT SIDE PANEL (1/4 SCREEN): Stats & Incident Feed    */}
      {/* ======================================================= */}
      <aside className="side">
        {/* Quick Stats Grid */}
        <div className="side-stats-grid">
          <div className="stat-card stat-card--emerald">
            <div className="stat-icon">
              <Video size={18} />
            </div>
            <div className="stat-info">
              <span>Trực tuyến</span>
              <strong>
                {stats.cameras_online}
                <small>/{stats.cameras_total}</small>
              </strong>
            </div>
          </div>

          <div className="stat-card stat-card--amber">
            <div className="stat-icon">
              <BellRing size={18} />
            </div>
            <div className="stat-info">
              <span>Sự cố hôm nay</span>
              <strong>{stats.events_today}</strong>
            </div>
          </div>

          <div className="stat-card stat-card--crimson">
            <div className="stat-icon">
              <Flame size={18} />
            </div>
            <div className="stat-info">
              <span>Nguy cơ cao</span>
              <strong>{stats.high_risk_today}</strong>
            </div>
          </div>
        </div>

        <div className={`engine-status ${stats.gpu_name ? 'engine-status--gpu' : 'engine-status--cpu'}`}>
          <span className="engine-status-icon">
            <Zap size={16} />
          </span>
          <span className="engine-status-copy">
            <strong>{stats.gpu_name ? 'Tăng tốc GPU đang hoạt động' : 'Đang chạy suy luận bằng CPU'}</strong>
            <small>
              {stats.gpu_name
                ? `${stats.gpu_name}${
                    stats.gpu_memory_used_mb != null && stats.gpu_memory_total_mb
                      ? ` · ${stats.gpu_memory_used_mb}/${stats.gpu_memory_total_mb} MB VRAM`
                      : ''
                  }`
                : 'Có thể bật CUDA để demo nhiều camera mượt hơn'}
            </small>
          </span>
          <span className="engine-mode">{stats.gpu_name ? 'FP16' : 'FP32'}</span>
        </div>

        {/* Incidents Header */}
        <div className="side-feed-head">
          <div className="side-feed-title">
            <ShieldAlert size={16} className="text-crimson" />
            <strong>SỰ CỐ VI PHẠM</strong>
            {selected && <span className="side-feed-sub">· {selected.zone}</span>}
          </div>
          <span className="side-feed-counter">{recent.length}</span>
        </div>

        {/* Incidents List */}
        <div className="side-feed-list">
          {recent.map((ev) => (
            <article key={ev.id} className={`incident-row sev-${ev.severity}`} onClick={() => onInspect(ev)}>
              {/* Subject crop snapshot */}
              <div className="incident-img-wrap">
                {ev.snapshot_url ? (
                  <img src={ev.snapshot_url} alt="Bằng chứng" className="incident-img" />
                ) : (
                  <div className="incident-ph">
                    <CameraIcon size={20} />
                  </div>
                )}
                {/* Repeat Badge */}
                {ev.repeat_count > 1 && (
                  <span className="repeat-badge" title={`Phát hiện liên tiếp ${ev.repeat_count} lần`}>
                    <Repeat size={10} />
                    <span>x{ev.repeat_count}</span>
                  </span>
                )}
              </div>

              {/* Information body */}
              <div className="incident-body">
                <div className="incident-top">
                  <span className={`sev-tag sev-tag--${ev.severity}`}>
                    {ev.severity === 'high' ? 'NGUY CƠ CAO' : ev.severity === 'medium' ? 'CẢNH BÁO' : 'THEO DÕI'}
                  </span>
                  <span className="incident-time">
                    <Clock size={11} />
                    <span>{timeOnly(ev.last_occurred_at ?? ev.occurred_at)}</span>
                  </span>
                </div>

                <strong className="incident-subject">
                  {ev.student_name ? `${ev.student_name} (${ev.class_name})` : violationTitle(ev)}
                </strong>

                <div className="incident-bottom">
                  <span className="incident-cam-zone">
                    <MapPin size={11} />
                    <span>{ev.zone}</span>
                  </span>
                  <span className="incident-score">{percent(ev.score)}</span>
                </div>
              </div>

              <div className="incident-arrow">
                <ChevronRight size={16} />
              </div>
            </article>
          ))}

          {!recent.length && (
            <div className="side-feed-empty">
              <CheckCircle2 size={36} className="text-emerald" />
              <strong>Chưa ghi nhận vi phạm</strong>
              <p>Khu vực đang được giám sát tự động theo thời gian thực.</p>
            </div>
          )}
        </div>
      </aside>
    </div>
  )
}

/* ======================================================================== */
/* EVENTS VIEW (TAB DANH SÁCH VI PHẠM)                                      */
/* ======================================================================== */

function EventsView({
  events,
  onInspect,
  onStatus,
}: {
  events: DetectionEvent[]
  onInspect: (e: DetectionEvent) => void
  onStatus: (e: DetectionEvent, s: DetectionEvent['status']) => Promise<void>
}) {
  const [filter, setFilter] = useState<'all' | 'pending' | 'confirmed' | 'dismissed'>('pending')
  const [query, setQuery] = useState('')

  const list = useMemo(() => {
    const q = query.trim().toLowerCase()
    return events.filter((e) => {
      if (filter === 'pending' && !(e.status === 'new' || e.status === 'reviewing')) return false
      if (filter === 'confirmed' && e.status !== 'confirmed') return false
      if (filter === 'dismissed' && e.status !== 'dismissed') return false
      if (!q) return true
      return [e.camera_name, e.zone, e.student_name ?? '', e.class_name ?? ''].join(' ').toLowerCase().includes(q)
    })
  }, [events, filter, query])

  return (
    <div className="page">
      <div className="page-head">
        <div className="page-title-box">
          <div className="page-icon-badge page-icon-badge--crimson">
            <ShieldAlert size={22} />
          </div>
          <div>
            <h1>Danh sách vi phạm an ninh học đường</h1>
            <p>Hệ thống tự động gộp các phát hiện trùng lặp theo đối tượng và ghi nhận số lần vi phạm.</p>
          </div>
        </div>

        <div className="page-tools">
          <div className="segmented">
            <button className={filter === 'pending' ? 'is-active' : ''} onClick={() => setFilter('pending')}>
              <Clock size={14} />
              <span>Chờ xử lý</span>
            </button>
            <button className={filter === 'confirmed' ? 'is-active' : ''} onClick={() => setFilter('confirmed')}>
              <CheckCircle2 size={14} />
              <span>Đã xác nhận</span>
            </button>
            <button className={filter === 'dismissed' ? 'is-active' : ''} onClick={() => setFilter('dismissed')}>
              <XCircle size={14} />
              <span>Đã bỏ qua</span>
            </button>
            <button className={filter === 'all' ? 'is-active' : ''} onClick={() => setFilter('all')}>
              <Layers size={14} />
              <span>Tất cả</span>
            </button>
          </div>

          <label className="search-box">
            <Search size={15} />
            <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Tìm camera, khu vực, học sinh…" />
          </label>
        </div>
      </div>

      <div className="event-grid">
        {list.map((ev) => (
          <article key={ev.id} className={`event-card sev-${ev.severity}`}>
            <button className="event-card-img-btn" onClick={() => onInspect(ev)}>
              {ev.snapshot_url ? <img src={ev.snapshot_url} alt="Minh chứng" /> : <CameraIcon size={32} />}
              <span className={`sev-tag sev-tag--${ev.severity}`}>
                {ev.severity === 'high' ? 'NGUY CƠ CAO' : ev.severity === 'medium' ? 'CẢNH BÁO' : 'THEO DÕI'}
              </span>
              {ev.repeat_count > 1 && (
                <span className="repeat-badge repeat-badge--large">
                  <Repeat size={12} />
                  <span>Lặp lại {ev.repeat_count} lần</span>
                </span>
              )}
            </button>

            <div className="event-card-body">
              <strong className="event-card-title">
                {ev.student_name ? `${ev.student_name} · Lớp ${ev.class_name ?? ''}` : violationTitle(ev)}
              </strong>

              <div className="event-card-meta">
                <span>
                  <MapPin size={12} />
                  {ev.zone}
                </span>
                <span>
                  <Clock size={12} />
                  {dateTime(ev.last_occurred_at ?? ev.occurred_at)}
                </span>
              </div>

              <div className="event-card-footer">
                <span className={`status-pill status-pill--${ev.status}`}>
                  {ev.status === 'confirmed'
                    ? 'Đã xác nhận'
                    : ev.status === 'dismissed'
                    ? 'Đã bỏ qua'
                    : ev.status === 'reviewing'
                    ? 'Đang xem xét'
                    : 'Chờ xử lý'}
                </span>

                {(ev.status === 'new' || ev.status === 'reviewing') && (
                  <div className="event-card-actions">
                    <button className="btn btn--sm btn--ghost" onClick={() => void onStatus(ev, 'dismissed')}>
                      <X size={13} />
                      <span>Bỏ qua</span>
                    </button>
                    <button className="btn btn--sm btn--primary" onClick={() => void onStatus(ev, 'confirmed')}>
                      <Check size={13} />
                      <span>Xác nhận</span>
                    </button>
                  </div>
                )}
              </div>
            </div>
          </article>
        ))}
      </div>

      {!list.length && (
        <div className="page-empty">
          <CheckCircle2 size={44} className="text-emerald" />
          <strong>Không có sự kiện vi phạm nào phù hợp</strong>
          <p>Tất cả các khu vực trường học đang ổn định.</p>
        </div>
      )}
    </div>
  )
}

/* ======================================================================== */
/* STUDENTS VIEW (TAB HỒ SƠ HỌC SINH)                                       */
/* ======================================================================== */

function StudentsView({
  students,
  onDelete,
  onAdded,
}: {
  students: Student[]
  onDelete: (s: Student) => Promise<void>
  onAdded: () => Promise<void>
}) {
  const [adding, setAdding] = useState(false)
  const [comparing, setComparing] = useState(false)
  const [query, setQuery] = useState('')

  const list = students.filter((s) =>
    `${s.full_name} ${s.class_name} ${s.student_code}`.toLowerCase().includes(query.trim().toLowerCase()),
  )

  return (
    <div className="page">
      <div className="page-head">
        <div className="page-title-box">
          <div className="page-icon-badge page-icon-badge--indigo">
            <UsersRound size={22} />
          </div>
          <div>
            <h1>Hồ sơ học sinh & Nhận diện khuôn mặt</h1>
            <p>{students.length} học sinh trong cơ sở dữ liệu đối soát vi phạm an ninh.</p>
          </div>
        </div>

        <div className="page-tools">
          <label className="search-box">
            <Search size={15} />
            <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Tìm tên, lớp, mã số…" />
          </label>
          <button className="btn btn--amber" onClick={() => setComparing(true)}>
            <ScanFace size={16} />
            <span>Đối soát ảnh</span>
          </button>
          <button className="btn btn--primary" onClick={() => setAdding(true)}>
            <UserRoundPlus size={16} />
            <span>Thêm học sinh</span>
          </button>
        </div>
      </div>

      <div className="student-grid">
        {list.map((s) => (
          <article key={s.id} className="student-card">
            <div className="student-avatar-wrap">
              <img src={s.face_image_url} alt={s.full_name} className="student-avatar" />
              <span className="student-code-tag">{s.student_code}</span>
            </div>

            <div className="student-info">
              <strong>{s.full_name}</strong>
              <span className="student-class">
                <UsersRound size={12} /> Lớp {s.class_name}
              </span>
              <span className="student-date">
                <Clock size={11} /> Cập nhật: {dateTime(s.created_at)}
              </span>
            </div>

            <button
              className="btn btn--icon btn--ghost student-delete-btn"
              title="Xoá hồ sơ học sinh"
              onClick={() => {
                if (confirm(`Xoá hồ sơ học sinh ${s.full_name} (${s.class_name})?`)) void onDelete(s)
              }}
            >
              <Trash2 size={16} />
            </button>
          </article>
        ))}
      </div>

      {!list.length && (
        <div className="page-empty">
          <UsersRound size={44} className="text-muted" />
          <strong>Chưa có hồ sơ học sinh</strong>
          <p>Thêm hồ sơ hoặc chọn ảnh mẫu để kích hoạt tính năng tự động nhận diện.</p>
        </div>
      )}

      {adding && (
        <StudentModal
          onClose={() => setAdding(false)}
          onSaved={async () => {
            setAdding(false)
            await onAdded()
          }}
        />
      )}

      {comparing && <CompareModal onClose={() => setComparing(false)} />}
    </div>
  )
}

/* ======================================================================== */
/* MODALS (CAMERA, EVENT DETAIL, STUDENT, COMPARE)                          */
/* ======================================================================== */

function Modal({
  title,
  subtitle,
  icon: Icon,
  onClose,
  children,
  wide,
}: {
  title: string
  subtitle?: string
  icon?: typeof Video
  onClose: () => void
  children: React.ReactNode
  wide?: boolean
}) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  return (
    <div className="backdrop" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className={`modal ${wide ? 'modal--wide' : ''}`} role="dialog" aria-modal="true">
        <div className="modal-head">
          <div className="modal-title-row">
            {Icon && (
              <div className="modal-icon">
                <Icon size={20} />
              </div>
            )}
            <div>
              <h2>{title}</h2>
              {subtitle && <p>{subtitle}</p>}
            </div>
          </div>
          <button className="btn btn--icon btn--ghost" onClick={onClose} aria-label="Đóng">
            <X size={18} />
          </button>
        </div>
        {children}
      </div>
    </div>
  )
}

/* CAMERA MODAL: ONLY 2 FIELDS (ZONE + PORT) */
function CameraModal({
  camera,
  sources,
  onClose,
  onSubmit,
  onDelete,
}: {
  camera: Camera | null
  sources: CameraSource[]
  onClose: () => void
  onSubmit: (payload: CameraPayload, isNew: boolean) => Promise<void>
  onDelete: (camera: Camera) => Promise<void>
}) {
  const isRtsp = camera ? /^(rtsps?|https?):\/\//i.test(camera.source) : false
  const initialUsb = sources.find((s) => s.kind === 'usb' && s.available)?.value ?? ''
  const initialFile = sources.find((s) => s.kind === 'file' && s.available)?.value ?? ''
  const [zone, setZone] = useState(camera?.zone ?? '')
  const [sourceMode, setSourceMode] = useState<'usb' | 'cctv' | 'file'>(() => {
    if (isRtsp) return 'cctv'
    if (camera?.source && /^\d+$/.test(camera.source)) return 'usb'
    if (camera?.source) return 'file'
    return initialUsb ? 'usb' : 'cctv'
  })
  const [availableSources, setAvailableSources] = useState(sources)
  const [usbSource, setUsbSource] = useState(camera?.source && /^\d+$/.test(camera.source) ? camera.source : initialUsb)
  const [fileSource, setFileSource] = useState(camera && !isRtsp && !/^\d+$/.test(camera.source) ? camera.source : initialFile)
  const [rtsp, setRtsp] = useState(isRtsp && camera ? camera.source : '')
  const [uploadName, setUploadName] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [probing, setProbing] = useState(false)
  const [probeResult, setProbeResult] = useState<{ ok: boolean; detail: string; meta?: string } | null>(null)
  const [error, setError] = useState<string | null>(null)
  const fileRef = useRef<HTMLInputElement | null>(null)

  const usb = availableSources.filter((s) => s.kind === 'usb' && s.available)
  const files = availableSources.filter((s) => s.kind === 'file' && s.available)
  const disconnectedUsb = Boolean(camera?.source && /^\d+$/.test(camera.source) && !usb.some((s) => s.value === camera.source))

  const refreshDevices = async () => {
    setProbing(true)
    setError(null)
    try {
      const next = await api.cameraSources()
      setAvailableSources(next)
      const nextUsb = next.filter((s) => s.kind === 'usb' && s.available)
      if (!nextUsb.some((s) => s.value === usbSource)) setUsbSource(nextUsb[0]?.value ?? '')
    } catch (reason) {
      setError(errText(reason, 'Không thể quét thiết bị camera'))
    } finally {
      setProbing(false)
    }
  }

  const testConnection = async (value: string) => {
    if (!value.trim()) {
      setError(sourceMode === 'cctv' ? 'Vui lòng nhập địa chỉ luồng CCTV' : 'Chưa có camera USB nào được chọn')
      return false
    }
    setProbing(true)
    setError(null)
    setProbeResult(null)
    try {
      const result = await api.probeCameraSource(value.trim())
      const meta = result.ok && result.width && result.height
        ? `${result.width}×${result.height}${result.fps ? ` · ${result.fps} FPS` : ''}`
        : undefined
      setProbeResult({ ok: result.ok, detail: result.detail, meta })
      if (!result.ok) setError(result.detail)
      return result.ok
    } catch (reason) {
      setError(errText(reason, 'Không thể kiểm tra nguồn camera'))
      return false
    } finally {
      setProbing(false)
    }
  }

  const importFile = async (file: File) => {
    setBusy(true)
    setError(null)
    try {
      const res = await api.uploadVideo(file)
      setFileSource(res.source)
      setSourceMode('file')
      setUploadName(file.name)
    } catch (reason) {
      setError(errText(reason, 'Không thể nhập video'))
    } finally {
      setBusy(false)
    }
  }

  const submit = async () => {
    const z = zone.trim()
    if (!z) return setError('Vui lòng nhập tên khu vực')
    const finalSource = sourceMode === 'usb' ? usbSource : sourceMode === 'cctv' ? rtsp.trim() : fileSource
    if (!finalSource) {
      return setError(
        sourceMode === 'usb'
          ? 'Không có camera USB thực nào đang kết nối'
          : sourceMode === 'cctv'
          ? 'Vui lòng nhập địa chỉ luồng CCTV'
          : 'Vui lòng chọn hoặc tải lên video kiểm thử',
      )
    }
    setBusy(true)
    setError(null)
    try {
      if (sourceMode !== 'file' && !(await testConnection(finalSource))) {
        setBusy(false)
        return
      }
      await onSubmit(
        {
          id: camera?.id ?? `${slugify(z)}-${Date.now().toString(36).slice(-4)}`,
          name: `CAM · ${z}`,
          zone: z,
          source: finalSource,
          enabled: true,
          process_every_n: camera?.process_every_n ?? 2,
          min_score: camera?.min_score ?? 0.65,
        },
        !camera,
      )
    } catch (reason) {
      setError(errText(reason, 'Không thể lưu camera'))
      setBusy(false)
    }
  }

  return (
    <Modal
      title={camera ? 'Cấu hình kênh camera' : 'Thêm camera giám sát'}
      subtitle="Chỉ hiển thị thiết bị đang kết nối thực tế, hoặc nhập luồng CCTV của trường"
      icon={camera ? Settings2 : Plus}
      onClose={onClose}
    >
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault()
          void submit()
        }}
      >
        {/* Field 1: Tên khu vực */}
        <label className="field">
          <span className="field-label">
            <MapPin size={14} />
            <strong>1. Tên khu vực giám sát</strong>
            <span className="text-danger">*</span>
          </span>
          <input
            autoFocus
            className="field-input"
            value={zone}
            onChange={(e) => setZone(e.target.value)}
            placeholder="Ví dụ: Khuôn viên sân trường, Cầu thang bộ nhà C..."
          />
        </label>

        {/* Quick Suggestion Pills */}
        <div className="chips">
          <span className="chips-label">Gợi ý nhanh:</span>
          {['Cổng trường chính', 'Cầu thang nhà C', 'Hành lang tầng 2', 'Sân trường', 'Nhà vệ sinh nam', 'Nhà xe học sinh'].map(
            (z) => (
              <button
                type="button"
                key={z}
                className={`chip-btn ${zone === z ? 'is-active' : ''}`}
                onClick={() => setZone(z)}
              >
                {z}
              </button>
            ),
          )}
        </div>

        <fieldset className="source-fieldset">
          <legend className="field-label">
            <CameraIcon size={14} />
            <strong>2. Chọn nguồn camera thực tế</strong>
            <span className="text-danger">*</span>
          </legend>

          <div className="source-mode-grid">
            <button
              type="button"
              className={`source-mode-btn ${sourceMode === 'usb' ? 'is-active' : ''}`}
              aria-pressed={sourceMode === 'usb'}
              onClick={() => {
                setSourceMode('usb')
                setProbeResult(null)
                setError(null)
              }}
            >
              <CameraIcon size={17} />
              <span>USB / Webcam</span>
              <small>{usb.length} thiết bị</small>
            </button>
            <button
              type="button"
              className={`source-mode-btn ${sourceMode === 'cctv' ? 'is-active' : ''}`}
              aria-pressed={sourceMode === 'cctv'}
              onClick={() => {
                setSourceMode('cctv')
                setProbeResult(null)
                setError(null)
              }}
            >
              <Wifi size={17} />
              <span>Camera CCTV</span>
              <small>RTSP / HTTP</small>
            </button>
            <button
              type="button"
              className={`source-mode-btn ${sourceMode === 'file' ? 'is-active' : ''}`}
              aria-pressed={sourceMode === 'file'}
              onClick={() => {
                setSourceMode('file')
                setProbeResult(null)
                setError(null)
              }}
            >
              <Film size={17} />
              <span>Video kiểm thử</span>
              <small>{files.length} tệp</small>
            </button>
          </div>

          {sourceMode === 'usb' && (
            <div className="source-panel">
              {usb.length > 0 ? (
                <>
                  <label className="field">
                    <span className="field-label">Camera hệ thống đang nhận</span>
                    <select className="field-select" value={usbSource} onChange={(e) => setUsbSource(e.target.value)}>
                      {usb.map((device) => (
                        <option key={device.value} value={device.value}>
                          {device.label}
                        </option>
                      ))}
                    </select>
                  </label>
                  <div className="source-device-note">
                    <span className="beacon-dot" />
                    <span>{usb.find((device) => device.value === usbSource)?.detail}</span>
                  </div>
                </>
              ) : (
                <div className="source-empty">
                  <CameraIcon size={24} />
                  <div>
                    <strong>Backend chưa nhận được camera USB</strong>
                    <p>
                      Chỉ thiết bị thật mà tiến trình backend truy cập được mới xuất hiện. Nếu chạy Docker, hãy map
                      <code> /dev/video0</code> vào container rồi khởi động lại.
                    </p>
                    {disconnectedUsb && <small>Camera USB đã cấu hình trước đó hiện không còn kết nối.</small>}
                  </div>
                </div>
              )}
              <button type="button" className="btn btn--ghost source-refresh" onClick={() => void refreshDevices()} disabled={probing}>
                <RefreshCw size={14} className={probing ? 'spin' : ''} />
                <span>Quét lại thiết bị</span>
              </button>
            </div>
          )}

          {sourceMode === 'cctv' && (
            <div className="source-panel">
              <label className="field">
                <span className="field-label">Địa chỉ luồng CCTV</span>
                <input
                  className="field-input"
                  value={rtsp}
                  onChange={(e) => {
                    setRtsp(e.target.value)
                    setProbeResult(null)
                  }}
                  placeholder="rtsp://user:password@192.168.1.100:554/stream1"
                  inputMode="url"
                  autoComplete="off"
                />
                <small className="field-help">
                  Hỗ trợ RTSP/RTSPS và luồng HTTP(S). Máy chủ phải truy cập được cùng mạng với camera.
                </small>
              </label>
              <button
                type="button"
                className="btn btn--ghost source-test"
                onClick={() => void testConnection(rtsp)}
                disabled={probing || !rtsp.trim()}
              >
                {probing ? <RefreshCw className="spin" size={14} /> : <Wifi size={14} />}
                <span>{probing ? 'Đang kiểm tra luồng…' : 'Kiểm tra kết nối CCTV'}</span>
              </button>
            </div>
          )}

          {sourceMode === 'file' && (
            <div className="source-panel">
              {files.length > 0 && (
                <label className="field">
                  <span className="field-label">Video đã có trong hệ thống</span>
                  <select className="field-select" value={fileSource} onChange={(e) => setFileSource(e.target.value)}>
                    {files.map((file) => (
                      <option key={file.value} value={file.value}>
                        {file.label} ({file.value.split('/').pop()})
                      </option>
                    ))}
                  </select>
                </label>
              )}
              <input
                ref={fileRef}
                type="file"
                accept="video/*"
                hidden
                onChange={(e) => e.target.files?.[0] && void importFile(e.target.files[0])}
              />
              <button type="button" className="dropzone-btn" onClick={() => fileRef.current?.click()} disabled={busy}>
                <UploadCloud size={18} />
                <span>{uploadName ? `Tệp đã chọn: ${uploadName}` : 'Tải video kiểm thử từ máy tính'}</span>
              </button>
            </div>
          )}

          {probeResult && (
            <div className={`source-probe ${probeResult.ok ? 'is-success' : 'is-error'}`} role="status">
              {probeResult.ok ? <CheckCircle2 size={15} /> : <AlertTriangle size={15} />}
              <span>
                <strong>{probeResult.ok ? 'Kết nối thành công' : 'Không thể kết nối'}</strong>
                <small>{probeResult.detail}{probeResult.meta ? ` · ${probeResult.meta}` : ''}</small>
              </span>
            </div>
          )}
        </fieldset>

        {error && (
          <div className="form-error" role="alert">
            <AlertTriangle size={15} />
            <span>{error}</span>
          </div>
        )}

        <div className="modal-foot">
          {camera && (
            <button
              type="button"
              className="btn btn--danger-ghost"
              onClick={() => {
                if (confirm(`Xác nhận xoá camera ${camera.name}?`)) void onDelete(camera)
              }}
            >
              <Trash2 size={15} />
              <span>Xoá camera</span>
            </button>
          )}
          <span className="spacer" />
          <button type="button" className="btn btn--ghost" onClick={onClose}>
            Huỷ
          </button>
          <button type="submit" className="btn btn--primary" disabled={busy || probing}>
            {busy || probing ? <RefreshCw className="spin" size={15} /> : camera ? <Check size={15} /> : <Plus size={15} />}
            <span>{camera ? 'Lưu cấu hình' : 'Thêm camera'}</span>
          </button>
        </div>
      </form>
    </Modal>
  )
}

/* EVENT DETAIL MODAL */
function EventModal({
  event,
  onClose,
  onStatus,
  onIdentity,
}: {
  event: DetectionEvent
  onClose: () => void
  onStatus: (status: DetectionEvent['status'], note?: string) => Promise<void>
  onIdentity: (status: 'verified' | 'rejected') => Promise<void>
}) {
  const [note, setNote] = useState(event.note ?? '')

  return (
    <Modal
      title={violationTitle(event)}
      subtitle={`${event.camera_name} · ${event.zone}`}
      icon={Flame}
      onClose={onClose}
      wide
    >
      <div className="detail-layout">
        <div className="detail-preview">
          {event.snapshot_url ? (
            <img src={event.snapshot_url} alt="Ảnh minh chứng" className="detail-img" />
          ) : (
            <div className="detail-ph">
              <CameraIcon size={44} />
              <span>Chưa có ảnh chụp</span>
            </div>
          )}
          <div className="detail-osd">
            <span className={`sev-tag sev-tag--${event.severity}`}>
              {event.severity === 'high' ? 'NGUY CƠ CAO' : 'CẢNH BÁO'}
            </span>
            <span className="detail-time">{dateTime(event.occurred_at)}</span>
          </div>
        </div>

        <div className="detail-body">
          <dl className="detail-meta">
            <div>
              <dt>
                <Clock size={13} /> Thời điểm
              </dt>
              <dd>{dateTime(event.occurred_at)}</dd>
            </div>
            {event.repeat_count > 1 && (
              <div>
                <dt>
                  <Repeat size={13} /> Lặp lại
                </dt>
                <dd className="text-amber">
                  <strong>{event.repeat_count} lần liên tiếp</strong> (gần nhất: {timeOnly(event.last_occurred_at ?? event.occurred_at)})
                </dd>
              </div>
            )}
            <div>
              <dt>
                <MapPin size={13} /> Vị trí
              </dt>
              <dd>{event.zone}</dd>
            </div>
            <div>
              <dt>
                <Zap size={13} /> Độ tin cậy
              </dt>
              <dd>
                <strong>{percent(event.score)}</strong> (Phân tích AI thời gian thực)
              </dd>
            </div>
          </dl>

          {/* Student Identity Box */}
          <div className="detail-identity-box">
            <span className="identity-label">
              <UserCheck size={14} />
              <span>Đối soát hồ sơ học sinh:</span>
            </span>

            {event.student_name ? (
              <div className="identity-result">
                <strong>
                  {event.student_name} · Lớp {event.class_name}
                </strong>
                <small>
                  Độ khớp khuôn mặt: {event.face_match_confidence != null ? percent(event.face_match_confidence) : '—'}
                  {event.identity_status === 'verified'
                    ? ' · Đã xác nhận danh tính'
                    : event.identity_status === 'rejected'
                    ? ' · Không trùng khớp'
                    : ' · Cần đối chiếu xác nhận'}
                </small>

                {event.identity_status !== 'verified' && event.identity_status !== 'rejected' && (
                  <div className="identity-actions">
                    <button className="btn btn--sm btn--danger-ghost" onClick={() => void onIdentity('rejected')}>
                      <X size={13} /> Không phải học sinh này
                    </button>
                    <button className="btn btn--sm btn--primary" onClick={() => void onIdentity('verified')}>
                      <Check size={13} /> Xác nhận đúng học sinh
                    </button>
                  </div>
                )}
              </div>
            ) : (
              <p className="identity-none">Chưa nhận diện được học sinh trong danh bạ.</p>
            )}
          </div>

          <label className="field">
            <span className="field-label">Ghi chú biên bản kỷ luật</span>
            <textarea
              className="field-textarea"
              rows={3}
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder="Nhập ghi chú xử lý của ban giám hiệu hoặc giám thị…"
            />
          </label>

          <div className="modal-foot">
            <button className="btn btn--ghost" onClick={() => void onStatus('dismissed', note).then(onClose)}>
              <X size={14} /> Bỏ qua
            </button>
            <button className="btn btn--amber" onClick={() => void onStatus('reviewing', note)}>
              <Clock size={14} /> Đang xem xét
            </button>
            <button className="btn btn--primary" onClick={() => void onStatus('confirmed', note).then(onClose)}>
              <Check size={14} /> Xác nhận vi phạm
            </button>
          </div>
        </div>
      </div>
    </Modal>
  )
}

/* PHOTO PICKER COMPONENT */
function PhotoPicker({ onPick, preview }: { onPick: (blob: Blob, url: string) => void; preview: string | null }) {
  const [mode, setMode] = useState<'camera' | 'file' | 'sample'>('camera')
  const [samples, setSamples] = useState<SampleStudentTemplate[]>([])
  const [camError, setCamError] = useState<string | null>(null)
  const videoRef = useRef<HTMLVideoElement | null>(null)
  const streamRef = useRef<MediaStream | null>(null)

  const stopCam = () => {
    streamRef.current?.getTracks().forEach((t) => t.stop())
    streamRef.current = null
  }

  useEffect(() => {
    if (mode !== 'camera') return stopCam()
    let cancelled = false
    navigator.mediaDevices
      ?.getUserMedia({ video: { width: 640, height: 480 } })
      .then((stream) => {
        if (cancelled) return stream.getTracks().forEach((t) => t.stop())
        streamRef.current = stream
        if (videoRef.current) {
          videoRef.current.srcObject = stream
          void videoRef.current.play()
        }
        setCamError(null)
      })
      .catch(() => setCamError('Không mở được camera thiết bị. Vui lòng cấp quyền hoặc tải ảnh lên.'))
    return () => {
      cancelled = true
      stopCam()
    }
  }, [mode])

  useEffect(() => {
    if (mode === 'sample' && !samples.length) void api.sampleStudents().then(setSamples).catch(() => {})
  }, [mode, samples.length])

  const snap = () => {
    const video = videoRef.current
    if (!video || !video.videoWidth) return
    const canvas = document.createElement('canvas')
    canvas.width = video.videoWidth
    canvas.height = video.videoHeight
    canvas.getContext('2d')?.drawImage(video, 0, 0)
    canvas.toBlob((blob) => blob && onPick(blob, URL.createObjectURL(blob)), 'image/jpeg', 0.92)
  }

  return (
    <div className="photo-picker">
      <div className="segmented segmented--full">
        <button type="button" className={mode === 'camera' ? 'is-active' : ''} onClick={() => setMode('camera')}>
          <CameraIcon size={14} /> Chụp qua camera
        </button>
        <button type="button" className={mode === 'file' ? 'is-active' : ''} onClick={() => setMode('file')}>
          <UploadCloud size={14} /> Tải ảnh từ máy
        </button>
        <button type="button" className={mode === 'sample' ? 'is-active' : ''} onClick={() => setMode('sample')}>
          <UsersRound size={14} /> Ảnh mẫu có sẵn
        </button>
      </div>

      <div className="picker-body">
        <div className="picker-view">
          {mode === 'camera' && !camError && <video ref={videoRef} playsInline muted className="picker-video" />}
          {mode === 'camera' && camError && <p className="picker-cam-error">{camError}</p>}
          {mode === 'file' && (
            <label className="dropzone-file-card">
              <UploadCloud size={28} />
              <span>Bấm để chọn ảnh học sinh</span>
              <input
                type="file"
                accept="image/*"
                hidden
                onChange={(e) => {
                  const f = e.target.files?.[0]
                  if (f) onPick(f, URL.createObjectURL(f))
                }}
              />
            </label>
          )}
          {mode === 'sample' && (
            <div className="samples-grid">
              {samples.map((s) => (
                <button
                  type="button"
                  key={s.id}
                  className="sample-thumb-btn"
                  onClick={async () => {
                    const blob = await (await fetch(s.image_url)).blob()
                    onPick(blob, s.image_url)
                  }}
                >
                  <img src={s.image_url} alt={s.full_name} />
                  <span>{s.full_name}</span>
                </button>
              ))}
              {!samples.length && <p className="muted small">Không tìm thấy ảnh mẫu.</p>}
            </div>
          )}
        </div>

        <div className="picker-preview-box">
          {preview ? (
            <img src={preview} alt="Ảnh đã chọn" className="preview-img" />
          ) : (
            <div className="preview-empty">
              <CameraIcon size={24} />
              <span>Chưa có ảnh</span>
            </div>
          )}
        </div>
      </div>

      {mode === 'camera' && !camError && (
        <button type="button" className="btn btn--primary btn--block" onClick={snap}>
          <CameraIcon size={15} />
          <span>Chụp ảnh ngay</span>
        </button>
      )}
    </div>
  )
}

/* STUDENT MODAL */
function StudentModal({ onClose, onSaved }: { onClose: () => void; onSaved: () => Promise<void> }) {
  const [name, setName] = useState('')
  const [className, setClassName] = useState('')
  const [photo, setPhoto] = useState<{ blob: Blob; url: string } | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [duplicate, setDuplicate] = useState<FaceCompareResult | null>(null)

  const save = async (force = false) => {
    if (!name.trim() || !className.trim()) return setError('Vui lòng nhập họ tên và lớp học')
    if (!photo) return setError('Vui lòng chụp hoặc tải ảnh chân dung học sinh')
    setBusy(true)
    setError(null)
    try {
      if (!force) {
        const cmp = new FormData()
        cmp.append('face_image', photo.blob, 'face.jpg')
        const result = await api.compareFace(cmp).catch(() => null)
        if (result?.matched && result.best_match) {
          setDuplicate(result)
          setBusy(false)
          return
        }
      }
      const form = new FormData()
      form.append('full_name', name.trim())
      form.append('class_name', className.trim())
      form.append('consent_confirmed', 'true')
      form.append('face_image', photo.blob, 'face.jpg')
      await api.addStudent(form)
      await onSaved()
    } catch (reason) {
      setError(errText(reason, 'Không thể lưu hồ sơ'))
      setBusy(false)
    }
  }

  return (
    <Modal
      title="Thêm hồ sơ học sinh"
      subtitle="Chỉ cần Họ tên, Lớp và 1 ảnh chân dung"
      icon={UserRoundPlus}
      onClose={onClose}
    >
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault()
          void save()
        }}
      >
        <div className="field-row">
          <label className="field">
            <span className="field-label">Họ và tên học sinh</span>
            <input autoFocus className="field-input" value={name} onChange={(e) => setName(e.target.value)} placeholder="VD: Nguyễn Văn A" />
          </label>
          <label className="field field--sm">
            <span className="field-label">Lớp</span>
            <input className="field-input" value={className} onChange={(e) => setClassName(e.target.value)} placeholder="10A1" />
          </label>
        </div>

        <PhotoPicker preview={photo?.url ?? null} onPick={(blob, url) => setPhoto({ blob, url })} />

        {duplicate?.best_match && (
          <div className="warn-box">
            <AlertTriangle size={18} className="text-amber" />
            <div>
              <strong>Cảnh báo khuôn mặt trùng lặp:</strong>
              <p>
                Ảnh này trùng khớp {percent(duplicate.best_match.confidence)} với học sinh{' '}
                <strong>{duplicate.best_match.student_name}</strong> ({duplicate.best_match.class_name}).
              </p>
              <div className="warn-actions">
                <button type="button" className="btn btn--sm btn--ghost" onClick={() => setDuplicate(null)}>
                  Chọn ảnh khác
                </button>
                <button type="button" className="btn btn--sm btn--primary" onClick={() => void save(true)}>
                  Vẫn tiếp tục lưu
                </button>
              </div>
            </div>
          </div>
        )}

        {error && (
          <div className="form-error">
            <AlertTriangle size={15} />
            <span>{error}</span>
          </div>
        )}

        <div className="modal-foot">
          <span className="spacer" />
          <button type="button" className="btn btn--ghost" onClick={onClose}>
            Huỷ
          </button>
          <button type="submit" className="btn btn--primary" disabled={busy}>
            {busy ? <RefreshCw className="spin" size={15} /> : <Check size={15} />}
            <span>Lưu hồ sơ học sinh</span>
          </button>
        </div>
      </form>
    </Modal>
  )
}

/* COMPARE MODAL */
function CompareModal({ onClose }: { onClose: () => void }) {
  const [photo, setPhoto] = useState<{ blob: Blob; url: string } | null>(null)
  const [result, setResult] = useState<FaceCompareResult | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const compare = async () => {
    if (!photo) return setError('Vui lòng chọn hoặc chụp ảnh để đối soát')
    setBusy(true)
    setError(null)
    try {
      const form = new FormData()
      form.append('face_image', photo.blob, 'face.jpg')
      setResult(await api.compareFace(form))
    } catch (reason) {
      setError(errText(reason, 'Không thể đối soát khuôn mặt'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal
      title="Đối soát khuôn mặt học sinh"
      subtitle="Chụp hoặc tải ảnh hiện trường để tìm học sinh khớp nhất trong danh bạ"
      icon={ScanFace}
      onClose={onClose}
    >
      <div className="form">
        <PhotoPicker
          preview={photo?.url ?? null}
          onPick={(blob, url) => {
            setPhoto({ blob, url })
            setResult(null)
          }}
        />

        {result && (
          <div className={`compare-result ${result.matched ? 'compare-result--ok' : 'compare-result--miss'}`}>
            <div className="compare-head">
              {result.matched ? <CheckCircle2 size={20} /> : <HelpCircle size={20} />}
              <strong>
                {result.matched && result.best_match
                  ? `Tìm thấy học sinh: ${result.best_match.student_name} · Lớp ${result.best_match.class_name}`
                  : result.message || 'Không tìm thấy hồ sơ trùng khớp'}
              </strong>
            </div>

            {result.matched && result.best_match && (
              <span className="compare-conf">Độ khớp tin cậy: {percent(result.best_match.confidence)}</span>
            )}

            {result.candidates.length > 0 && (
              <div className="candidates-list">
                <span>Các ứng viên có nét tương đồng:</span>
                {result.candidates.slice(0, 3).map((c) => (
                  <div key={c.student_id} className="candidate-row">
                    <span>
                      {c.student_name} ({c.class_name})
                    </span>
                    <strong>{percent(c.confidence)}</strong>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {error && (
          <div className="form-error">
            <AlertTriangle size={15} />
            <span>{error}</span>
          </div>
        )}

        <div className="modal-foot">
          <span className="spacer" />
          <button className="btn btn--ghost" onClick={onClose}>
            Đóng
          </button>
          <button className="btn btn--primary" onClick={() => void compare()} disabled={busy}>
            {busy ? <RefreshCw className="spin" size={15} /> : <ScanFace size={15} />}
            <span>Thực hiện so sánh</span>
          </button>
        </div>
      </div>
    </Modal>
  )
}
