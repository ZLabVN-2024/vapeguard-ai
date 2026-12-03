export type CameraStatus = 'online' | 'offline' | 'starting' | 'error' | 'disabled'

export interface CameraSource {
  kind: 'usb' | 'file'
  value: string
  label: string
  available: boolean
  detail: string
}

export interface CameraSourceProbeResult {
  ok: boolean
  detail: string
  width: number | null
  height: number | null
  fps: number | null
}

export interface Camera {
  id: string
  name: string
  zone: string
  source: string
  enabled: boolean
  process_every_n: number
  min_score: number
  status: CameraStatus
  fps: number
  last_seen: string | null
  error: string | null
}

export interface SignalScores {
  device: number
  hand_mouth: number
  smoke: number
  temporal: number
  conflict: number
}

export interface DetectionEvent {
  id: string
  camera_id: string
  camera_name: string
  zone: string
  track_id: number
  occurred_at: string
  severity: 'low' | 'medium' | 'high'
  score: number
  status: 'new' | 'reviewing' | 'confirmed' | 'dismissed'
  state: string
  signals: SignalScores
  snapshot_url: string | null
  note: string | null
  student_id: string | null
  student_name: string | null
  class_name: string | null
  face_match_confidence: number | null
  identity_status: 'disabled' | 'unknown' | 'possible_match' | 'verified' | 'rejected'
  repeat_count: number
  last_occurred_at: string | null
}

export interface FaceMatchCandidate {
  student_id: string
  student_code: string
  student_name: string
  class_name: string
  confidence: number
  is_match: boolean
}

export interface FaceCompareResult {
  face_detected: boolean
  message: string
  matched: boolean
  confidence: number
  best_match: FaceMatchCandidate | null
  candidates: FaceMatchCandidate[]
}

export interface SampleStudentTemplate {
  id: string
  full_name: string
  class_name: string
  image_url: string
  description: string
}

export interface Student {
  id: string
  student_code: string
  full_name: string
  class_name: string
  face_image_url: string
  consent_at: string
  active: boolean
  created_at: string
}

export interface Stats {
  cameras_total: number
  cameras_online: number
  events_today: number
  high_risk_today: number
  avg_score_today: number
  gpu_name: string | null
  gpu_memory_used_mb: number | null
  gpu_memory_total_mb: number | null
  model_ready: boolean
  model_path: string
  students_enrolled: number
  face_recognition_enabled: boolean
}

export interface TrainingState {
  running: boolean
  return_code: number | null
  logs: string[]
}

export type Page = 'overview' | 'cameras' | 'events' | 'students' | 'training'

