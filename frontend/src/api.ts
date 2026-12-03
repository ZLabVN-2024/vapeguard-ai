import type {
  Camera,
  CameraSource,
  CameraSourceProbeResult,
  DetectionEvent,
  FaceCompareResult,
  SampleStudentTemplate,
  Stats,
  Student,
  TrainingState,
} from './types'

const errorMessage = (detail: unknown, fallback: string) => {
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    return detail
      .map((item) => {
        if (!item || typeof item !== 'object') return String(item)
        const entry = item as { loc?: Array<string | number>; msg?: string }
        const field = entry.loc?.at(-1)
        return `${field ? `${field}: ` : ''}${entry.msg ?? 'Dữ liệu không hợp lệ'}`
      })
      .join(' · ')
  }
  return fallback
}

const request = async <T>(url: string, options?: RequestInit): Promise<T> => {
  const response = await fetch(url, {
    ...options,
    headers: options?.body instanceof FormData
      ? options?.headers
      : { 'Content-Type': 'application/json', ...(options?.headers ?? {}) },
  })
  if (!response.ok) {
    const body = await response.json().catch(() => ({ detail: response.statusText }))
    throw new Error(errorMessage(body.detail, 'Yêu cầu thất bại'))
  }
  if (response.status === 204) return undefined as T
  return response.json()
}

export const api = {
  stats: () => request<Stats>('/api/stats'),
  cameras: () => request<Camera[]>('/api/cameras'),
  cameraSources: () => request<CameraSource[]>('/api/camera-sources'),
  probeCameraSource: (source: string) =>
    request<CameraSourceProbeResult>('/api/camera-sources/probe', {
      method: 'POST',
      body: JSON.stringify({ source }),
    }),
  events: () => request<DetectionEvent[]>('/api/events?limit=100'),
  students: () => request<Student[]>('/api/students'),
  addCamera: (camera: Omit<Camera, 'status' | 'fps' | 'last_seen' | 'error'>) =>
    request<Camera>('/api/cameras', { method: 'POST', body: JSON.stringify(camera) }),
  updateCamera: (id: string, camera: Partial<Omit<Camera, 'id' | 'status' | 'fps' | 'last_seen' | 'error'>>) =>
    request<Camera>(`/api/cameras/${id}`, { method: 'PATCH', body: JSON.stringify(camera) }),
  startCamera: (id: string) => request<Camera>(`/api/cameras/${id}/start`, { method: 'POST' }),
  stopCamera: (id: string) => request<Camera>(`/api/cameras/${id}/stop`, { method: 'POST' }),
  startAllCameras: () => request<Camera[]>('/api/cameras/start-all', { method: 'POST' }),
  stopAllCameras: () => request<Camera[]>('/api/cameras/stop-all', { method: 'POST' }),
  captureEvidence: (id: string) => request<DetectionEvent>(`/api/cameras/${id}/capture`, { method: 'POST' }),
  deleteCamera: (id: string) => request<void>(`/api/cameras/${id}`, { method: 'DELETE' }),
  uploadVideo: (file: File) => {
    const form = new FormData()
    form.append('file', file)
    return request<{ source: string; name: string }>('/api/videos/upload', { method: 'POST', body: form })
  },
  updateEvent: (id: string, status: DetectionEvent['status'], note?: string) =>
    request<DetectionEvent>(`/api/events/${id}`, {
      method: 'PATCH',
      body: JSON.stringify({ status, note: note || null }),
    }),
  verifyIdentity: (id: string, studentId: string | null, status: 'verified' | 'rejected') =>
    request<DetectionEvent>(`/api/events/${id}/identity`, {
      method: 'PATCH',
      body: JSON.stringify({ student_id: studentId, status }),
    }),
  addStudent: (form: FormData) => request<Student>('/api/students', { method: 'POST', body: form }),
  compareFace: (form: FormData) =>
    request<FaceCompareResult>('/api/students/compare-face', { method: 'POST', body: form }),
  sampleStudents: () => request<SampleStudentTemplate[]>('/api/sample-students'),
  deleteStudent: (id: string) => request<void>(`/api/students/${id}`, { method: 'DELETE' }),
  training: () => request<TrainingState>('/api/training'),
  startTraining: (epochs: number, batch: number, model: string) =>
    request<TrainingState>('/api/training/start', {
      method: 'POST',
      body: JSON.stringify({ epochs, batch, model }),
    }),
  stopTraining: () => request<TrainingState>('/api/training/stop', { method: 'POST' }),
}

