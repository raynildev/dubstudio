export type Inventory = {
  os: string
  arch: string
  logical_cpus: number | null
  memory_bytes: { total: number | null; available: number | null }
  disk_bytes: { total: number; free: number }
  cuda_devices: { name: string | null; vram_bytes: number | null }[] | null
  profile: 'cpu' | 'cuda-candidate'
  tools: { ffmpeg: string | null; ffprobe: string | null }
}

export const gib = (bytes?: number | null) =>
  bytes == null ? '—' : (bytes / 2 ** 30).toFixed(1) + ' GiB'

const isBytes = (value: unknown) =>
  typeof value === 'number' && Number.isFinite(value) && value >= 0
const optionalBytes = (value: unknown) => value === null || isBytes(value)
const optionalText = (value: unknown) => value === null || typeof value === 'string'

function isInventory(value: unknown): value is Inventory {
  if (!value || typeof value !== 'object') return false
  const item = value as Partial<Inventory>
  const devices = item.cuda_devices
  return typeof item.os === 'string' && typeof item.arch === 'string' &&
    (item.logical_cpus === null || (Number.isInteger(item.logical_cpus) && Number(item.logical_cpus) > 0)) &&
    optionalBytes(item.memory_bytes?.total) && optionalBytes(item.memory_bytes?.available) &&
    isBytes(item.disk_bytes?.total) && isBytes(item.disk_bytes?.free) &&
    optionalText(item.tools?.ffmpeg) && optionalText(item.tools?.ffprobe) &&
    (devices === null || (Array.isArray(devices) && devices.every(device =>
      optionalText(device?.name) && optionalBytes(device?.vram_bytes)))) &&
    item.profile === (devices?.length ? 'cuda-candidate' : 'cpu')
}

export async function check(signal: AbortSignal): Promise<Inventory> {
  const read = async (url: string) => {
    const response = await fetch(url, { signal, cache: 'no-store' })
    if (!response.ok) throw new Error('Request failed')
    return response.json()
  }
  const [api, system] = await Promise.all([read('/health'), read('/api/system')])
  if (api?.service !== 'dubstudio' || api.status !== 'ok' || api.stage !== 'A0' ||
      !isInventory(system)) {
    throw new Error('Unexpected response')
  }
  return system
}
