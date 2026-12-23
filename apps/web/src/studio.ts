export type State = 'QUEUED' | 'RUNNING' | 'CANCEL_REQUESTED' | 'SUCCEEDED' | 'FAILED' | 'CANCELLED'
export type Queue = { workers: number; concurrency: number; counts: Partial<Record<State, number>>; upload_bytes: number }
export type Project = { id: string; name: string; updated_at: number; status: State | 'EMPTY' | 'READY' }
export const stages = {
  validate: 'Validate source', metadata: 'Read metadata', extract: 'Extract audio',
  prepare: 'Prepare mono WAV', verify: 'Verify output', completed: 'Completed'
}
type Track = {
  index: number; kind: 'audio' | 'video'; codec: string; sample_rate?: number; channels?: number
  width?: number; height?: number; fps?: number; samples?: number
}
export type Asset = {
  id: string; size: number; extension: string; sha256: string
  metadata: { tracks: Track[]; has_audio: boolean; duration: number; format: string }
}
export type Job = {
  id: string; project_id: string; status: State; current_step: keyof typeof stages
  progress: number; error_message: string | null; attempt_count: number; max_attempts: number
  created_at: number
}
export type Detail = Job & {
  checkpoints: {step: keyof typeof stages}[]
  artifacts: (Omit<Asset, 'extension'> & {role: 'extract' | 'prepare'})[]
}

export const active = (state: State) => ['QUEUED','RUNNING','CANCEL_REQUESTED'].includes(state)
export const label = (state: Project['status']) => ({
  EMPTY: 'No source', READY: 'Ready', QUEUED: 'Queued', RUNNING: 'Running',
  CANCEL_REQUESTED: 'Cancelling', CANCELLED: 'Cancelled', SUCCEEDED: 'Completed', FAILED: 'Failed'
})[state]

export async function api<T>(url: string, body?: object, signal?: AbortSignal): Promise<T> {
  const response = await fetch('/api/' + url, {
    method: body ? 'POST' : 'GET', cache: 'no-store', signal,
    headers: body ? {'Content-Type':'application/json', 'X-DubStudio':'1'} : {},
    body: body && JSON.stringify(body)
  })
  const data = await response.json().catch(() => null)
  if (!response.ok || !data) throw new Error(data?.message || 'Local API unavailable')
  return data
}

export function transfer(pid: string, file: File, progress: (percent: number) => void) {
  return new Promise<Asset>((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open('POST', '/api/projects/' + pid + '/media')
    xhr.setRequestHeader('X-DubStudio', '1')
    xhr.setRequestHeader('X-Filename', encodeURIComponent(file.name))
    xhr.setRequestHeader('Content-Type', 'application/octet-stream')
    xhr.responseType = 'json'
    xhr.upload.onprogress = e => {
      if (e.lengthComputable && e.total) progress(Math.floor(100 * e.loaded / e.total))
    }
    xhr.onerror = xhr.onabort = () => reject(new Error('Upload interrupted'))
    xhr.onload = () => xhr.status === 201 && xhr.response ? resolve(xhr.response) :
      reject(new Error(xhr.response?.message || 'Upload failed'))
    xhr.send(file)
  })
}
