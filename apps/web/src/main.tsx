import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { check, gib, type Inventory } from './status'
import './style.css'
import { Shell } from './Workspace'

function Meter({ title, total, free }: {
  title: string; total?: number | null; free?: number | null
}) {
  const percent = total && free != null ? Math.max(0, Math.min(100, free / total * 100)) : 0
  return <article>
    <h2>{title}</h2>
    <strong>{gib(free)}</strong> <small>available</small>
    <div className="bar"><div style={{width: percent + '%'}} /></div>
    <small>{gib(total)} total</small>
  </article>
}

function App() {
  const [data, setData] = useState<Inventory>()
  const [loading, setLoading] = useState(true)
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    const timer = setTimeout(() => controller.abort(), 10000)
    let current = true
    check(controller.signal)
      .then(value => { if (current) setData(value) })
      .catch(() => { if (current) setData(undefined) })
      .finally(() => {
        clearTimeout(timer)
        if (current) setLoading(false)
      })
    return () => { current = false; clearTimeout(timer); controller.abort() }
  }, [attempt])

  return <>
    <header><div>
      <svg viewBox="0 0 36 36" width="34" aria-hidden="true">
        <rect width="36" height="36" rx="10" fill="currentColor" />
        <path d="M8 16v4m5-10v16m5-20v24m5-17v10m5-7v4"
          stroke="#101514" strokeWidth="2.6" strokeLinecap="round"/>
      </svg>
      DubStudio <span>A1</span>
      <small>Local workspace</small>
    </div></header>
    <Shell system={<main>
      <section className="title">
        <h1>System check</h1>
        <button disabled={loading} onClick={() => { setLoading(true); setAttempt(n => n + 1) }}>
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor"
            strokeWidth="2" aria-hidden="true">
            <path d="M21 3v6h-6M3 21v-6h6M3.5 9a9 9 0 0 1 17-1M20.5 15a9 9 0 0 1-17 1"/>
          </svg>{loading ? 'Checking…' : 'Refresh'}
        </button>
      </section>
      <div role="status" className={loading ? '' : data ? 'ok' : 'warn'}>
        {loading ? 'Checking local services' : data ? 'API online' :
          'Check failed. Verify that the local API is running and try again.'}
      </div>
      <section className="grid">
        <article>
          <h2>Compute profile</h2>
          <strong>{data ? (data.profile === 'cpu' ? 'CPU' : 'CUDA candidate') : '—'}</strong>
          <p>{data ? [data.os, data.arch, (data.logical_cpus ?? '—') + ' logical CPUs'].join(' · ') : 'Awaiting system details'}</p>
        </article>
        <Meter title="Memory" total={data?.memory_bytes.total} free={data?.memory_bytes.available}/>
        <Meter title="Storage" total={data?.disk_bytes.total} free={data?.disk_bytes.free}/>
      </section>
      <h3>Runtime components</h3>
      <dl>
        <div><dt>CUDA devices</dt><dd>{!data ? '—' : data.cuda_devices === null ?
          'Unverified' : data.cuda_devices.map(d => (d.name ?? 'GPU') + ' · ' + gib(d.vram_bytes)).join(', ') || 'None detected'}</dd></div>
        {(['ffmpeg', 'ffprobe'] as const).map(key =>
          <div key={key}><dt>{key === 'ffmpeg' ? 'FFmpeg' : 'FFprobe'}</dt>
            <dd className={data && !data.tools[key] ? 'warn' : ''}>
              {data ? data.tools[key] ?? 'Unavailable' : '—'}
            </dd></div>)}
      </dl>
    </main>}/>
    <footer>Local processing · Audio preparation only</footer>
  </>
}

createRoot(document.getElementById('root')!).render(<App />)
