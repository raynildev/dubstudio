import { useEffect, useState, type ReactNode } from 'react'
import { active, api, label, stages, transfer, type Asset, type Project, type Job, type Queue, type Detail } from './studio'

const size = (n: number) => n >= 2 ** 20 ? (n / 2 ** 20).toFixed(1) + ' MiB' : (n / 1024).toFixed(1) + ' KiB'
const date = (seconds: number) => new Date(seconds * 1000).toLocaleString()
const message = (err: unknown) => err instanceof Error ? err.message : 'Request failed'

function usePoll<T>(path: string, interval = 2500) {
  const [data, set] = useState<T>()
  const [error, fail] = useState('')
  const [revision, change] = useState(0)
  useEffect(() => {
    if (!path) return
    const controller = new AbortController()
    let timer: number
    async function update() {
      try {
        const value = await api<T>(path, undefined, controller.signal)
        if (!controller.signal.aborted) { set(value); fail('') }
      } catch (e) {
        if (!controller.signal.aborted) { fail(message(e)); set(undefined) }
      } finally {
        if (!controller.signal.aborted) timer = window.setTimeout(update, interval)
      }
    }
    void update()
    return () => { controller.abort(); clearTimeout(timer) }
  }, [path, revision, interval])
  return { data, error, refresh: () => change(x => x + 1) }
}

function useAction() {
  const [busy, setBusy] = useState(false)
  const [error, fail] = useState('')
  async function run(operation: () => Promise<void>) {
    setBusy(true)
    fail('')
    try { await operation() } catch (err) { fail(message(err)) } finally { setBusy(false) }
  }
  return { run, busy, error }
}

function Alert({ text }: { text: string }) {
  return text ? <p role="alert" className="warn">{text}</p> : null
}

function Badge({ state }: { state: Project['status'] }) {
  return <span className={'badge ' + state}>{label(state)}</span>
}

function Projects() {
  const projects = usePoll<Project[]>('projects')
  const [name, setName] = useState('')
  const action = useAction()
  return <main>
    <div className="title"><h1>Projects</h1><small>{projects.data?.length ?? '—'} local</small></div>
    <p>Keep one original recording and its analysis files together.</p>
    <form className="panel create" onSubmit={event => {
      event.preventDefault()
      void action.run(async () => {
        const project = await api<Project>('projects', {name})
        location.hash = 'projects/' + project.id
      })
    }}>
      <label>Project name<input value={name} onChange={e => setName(e.target.value)}
        required maxLength={100} placeholder="Name your project" /></label>
      <button type="submit" disabled={action.busy || !name.trim()}>+ Create project</button>
    </form>
    <Alert text={action.error || projects.error}/>
    <h3>Recent projects</h3>
    <section className="list">
      {projects.data?.length === 0 && <p>Create your first project to add a recording.</p>}
      {projects.data?.map(p => <a className="row" href={'#projects/' + p.id} key={p.id}>
        <div><b>{p.name}</b><small>{date(p.updated_at)}</small></div>
        <Badge state={p.status}/>
      </a>)}
    </section>
  </main>
}

function Source({ pid, queue, ready }: { pid: string; queue?: Queue; ready: () => void }) {
  const [percent, progress] = useState(0)
  const action = useAction()
  return <section className="panel">
    <h3>Source media</h3>
    <label className="picker">
      <svg viewBox="0 0 24 24" width="32" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden="true">
        <path d="M12 16V3m-5 5 5-5 5 5M4 14v5q0 2 2 2h12q2 0 2-2v-5"/>
      </svg>
      {action.busy ? percent === 100 ? 'Validating media…' : 'Uploading ' + percent + '%' : 'Choose video or audio'}
      <small>MP4 · MKV · WebM · MOV · WAV · MP3 · FLAC · M4A · OGG</small>
      <input type="file" aria-label="Choose video or audio" disabled={action.busy}
        accept=".mp4,.mkv,.webm,.mov,.wav,.mp3,.flac,.m4a,.ogg" onChange={e => {
          const file = e.target.files?.[0]
          e.target.value = ''
          if (!file) return
          progress(0)
          void action.run(async () => { await transfer(pid, file, progress); ready() })
        }}/>
    </label>
    {action.busy && <progress aria-label="Upload" max={100} value={percent}/>}
    <small>{queue && size(queue.upload_bytes) + ' limit · '}Only upload media you have permission to process. The original stays on the local server.</small>
    <Alert text={action.error}/>
  </section>
}

function Metadata({ pid }: {pid: string}) {
  const { data, error } = usePoll<Asset>('projects/' + pid + '/media', 60000)
  if (!data) return <Alert text={error}/>
  return <section className="panel">
    <h3>Source media</h3>
    <p>{data.extension.toUpperCase()} · {data.metadata.duration.toFixed(2)} s · {size(data.size)}</p>
    <dl>{data.metadata.tracks.map(t => <div key={t.index}>
      <dt>{t.kind === 'video' ? 'Video' : 'Audio'} {t.index + 1}</dt>
      <dd>{t.codec} · {t.kind === 'video' ?
        t.width + ' × ' + t.height + (t.fps ? ' · ' + t.fps.toFixed(2) + ' fps' : '') :
        t.sample_rate + ' Hz · ' + t.channels + ' ch'}</dd>
    </div>)}</dl>
    {!data.metadata.has_audio && <p className="warn">No audio track. Audio preparation requires sound.</p>}
    <details><summary>Original SHA-256</summary><code>{data.sha256}</code></details>
  </section>
}

function Pipeline({ latest, pid, refresh }: { latest?: Job; pid: string; refresh: () => void }) {
  const detail = usePoll<Detail>(latest ? 'jobs/' + latest.id : '', 1500)
  const current = latest && detail.data?.id === latest.id ? detail.data : undefined
  const job = current ?? latest
  const done = current?.checkpoints ?? []
  const outputs = current?.artifacts ?? []
  const action = useAction()
  const send = (path: string) => void action.run(async () => {
    await api(path, {})
    refresh()
    detail.refresh()
  })
  return <section className="panel">
    <div className="between"><h3>Audio preparation</h3>{job && <Badge state={job.status}/>}</div>
    <p>16 kHz · Mono · PCM WAV for analysis</p>
    {job && <><progress aria-label="Job progress" value={job.progress} max={100}/>
      <small>{job.progress}% · Attempt {job.attempt_count} of {job.max_attempts}</small></>}
    <ol>{Object.entries(stages).slice(0, 5).map(([key, text], i) => {
      const complete = done.some(cp => cp.step === key)
      return <li key={key} className={complete ? 'done' : job?.current_step === key ? 'current' : ''}>
        <span>{complete ? '✓' : i+1}</span>{text}</li>
    })}</ol>
    <Alert text={action.error || detail.error || job?.error_message || ''}/>
    {job && active(job.status) ?
      <button className="secondary" disabled={action.busy || job.status === 'CANCEL_REQUESTED'}
        onClick={() => send('jobs/' + job.id + '/cancel')}>Cancel job</button> :
      job?.status === 'FAILED' ?
        <button disabled={action.busy} onClick={() => send('jobs/' + job.id + '/retry')}>Retry job</button> :
        job?.status !== 'SUCCEEDED' &&
        <button disabled={action.busy} onClick={() => send('projects/' + pid + '/jobs')}>Prepare audio</button>}
    {outputs.map(a => <details key={a.id}>
      <summary>{a.role === 'extract' ? 'Extracted WAV' : 'Analysis WAV'} · {size(a.size)}</summary>
      <small>{a.metadata.tracks[0].samples} samples · SHA-256</small><code>{a.sha256}</code>
    </details>)}
  </section>
}

function Workspace({ pid, queue }: { pid: string; queue?: Queue }) {
  const project = usePoll<Project>('projects/' + pid)
  const jobs = usePoll<Job[]>('jobs?project_id=' + pid, 1500)
  return <main>
    <a className="back" href="#projects">← Projects</a>
    <h1>{project.data?.name || 'Workspace'}</h1>
    <Alert text={project.error || jobs.error}/>
    {queue?.workers === 0 && <p className="warn">Worker offline. Queued jobs will wait for a local worker.</p>}
    {project.data && <div className="workspace">
      {project.data.status === 'EMPTY' ? <Source pid={pid} queue={queue} ready={project.refresh}/> :
        <Metadata pid={pid}/>}
      {project.data.status === 'EMPTY' ? <section className="panel">
        <h3>Audio preparation</h3><p>Add a recording first. DubStudio will preserve your original and prepare a separate 16 kHz mono WAV for analysis.</p>
      </section> : jobs.data && <Pipeline latest={jobs.data[0]} pid={pid} refresh={jobs.refresh}/>}
    </div>}
  </main>
}

function Jobs() {
  const jobs = usePoll<Job[]>('jobs', 1500)
  const projects = usePoll<Project[]>('projects')
  const [filter, set] = useState('All')
  return <main><div className="title"><h1>Jobs</h1>
    <select aria-label="Filter jobs" value={filter} onChange={e => set(e.target.value)}>
      {['All','Queued','Running','Cancelling','Completed','Failed','Cancelled'].map(x => <option key={x}>{x}</option>)}
    </select></div>
    <Alert text={jobs.error || projects.error}/>
    <section className="list">
      {jobs.data && !jobs.data.some(j => filter === 'All' || label(j.status) === filter) && <p>No jobs in this view.</p>}
      {jobs.data?.filter(j => filter === 'All' || label(j.status) === filter).map(j =>
        <a className="row" key={j.id} href={'#projects/' + j.project_id}>
          <div><b>{projects.data?.find(p => p.id === j.project_id)?.name || j.project_id}</b>
            <small>{stages[j.current_step]} · {j.progress}% · {date(j.created_at)}</small>
            {j.error_message && <small className="warn">{j.error_message}</small>}
          </div><Badge state={j.status}/>
        </a>)}
    </section>
  </main>
}

export function Shell({ system }: {system: ReactNode}) {
  const [route, change] = useState(location.hash.slice(1) || 'system')
  const {data, error} = usePoll<Queue>('queue')
  useEffect(() => {
    const update = () => { change(location.hash.slice(1) || 'system'); window.scrollTo(0, 0) }
    window.addEventListener('hashchange', update)
    return () => window.removeEventListener('hashchange', update)
  }, [])
  const [tab, id] = route.split('/')
  return <>
    <nav><div>
      {['Projects','Jobs','System'].map(x => <a key={x} href={'#'+x.toLowerCase()}
        aria-current={tab === x.toLowerCase() ? 'page' : undefined}>{x}</a>)}
      <small className={data?.workers ? 'ok' : 'warn'}>
        {data ? data.workers ? 'Worker online' : 'Worker offline' : error ? 'Queue unavailable' : 'Checking worker'}
      </small>
    </div></nav>
    {tab === 'projects' ? id ? <Workspace key={id} pid={id} queue={data}/> : <Projects/> :
      tab === 'jobs' ? <Jobs/> : <>{system}
        <section className="queue panel"><h3>Local queue</h3>
          <Alert text={error}/>
          {data && <p>{data.workers} online · {data.counts.QUEUED ?? 0} queued · {(data.counts.RUNNING ?? 0) +
            (data.counts.CANCEL_REQUESTED ?? 0)} active · {data.concurrency} processing slot(s)</p>}
        </section></>}
  </>
}
