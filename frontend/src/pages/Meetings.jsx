import { useMemo, useState } from 'react'
import { CalendarClock, ExternalLink, FileText, Plus, Sparkles } from 'lucide-react'
import { api, fmtDateTime } from '../lib/api'
import { useAuth } from '../lib/auth'
import { Badge, Card, Empty, Grid, Loading, Modal, Page, useLoad, useToast } from '../components/ui'

const TYPES = ['STATUS', 'STEERING', 'CAB', 'CUTOVER', 'SPRINT_REVIEW', 'RETRO', 'KICKOFF', 'CLIENT']
const SAMPLE = `Priya: Sprint 16 is at 55%. The FHIR sandbox is still down, which blocks the appointment API.
Daniel: Decision - we will mock the FHIR endpoints until Friday and keep the UAT date.
Rahul: Action for Rahul to raise a P1 with the client's integration team by tomorrow.
Sara: Risk that UX sign-off slips another week; Anita to set up a review with the client on Monday.`

export default function Meetings() {
  const { can } = useAuth()
  const toast = useToast()
  const { data, loading, reload } = useLoad(() => api.get('/api/meetings'))
  const pmos = useLoad(() => api.get('/api/pmos'))
  const projects = useLoad(() => api.get('/api/projects'))
  const [open, setOpen] = useState(false)
  const [mom, setMom] = useState(null)
  const [transcript, setTranscript] = useState(SAMPLE)
  const [view, setView] = useState(null)
  const tomorrow = new Date(Date.now() + 864e5); tomorrow.setHours(10, 0, 0, 0)
  const [f, setF] = useState({ title: '', meeting_type: 'STATUS', pmo_id: '', project_id: '', start: tomorrow.toISOString().slice(0, 16), duration_minutes: 30, attendees: '' })
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value })
  const schedule = async () => {
    try {
      const m = await api.post('/api/meetings', { ...f, pmo_id: Number(f.pmo_id), project_id: f.project_id ? Number(f.project_id) : null, duration_minutes: +f.duration_minutes, attendees: f.attendees.split(/[,;\s]+/).filter(Boolean) })
      toast(`Scheduled ${fmtDateTime(m.start)}; Teams invite sent`); setOpen(false); reload()
    } catch (e) { toast(e.message, 'error') }
  }
  const minutes = async () => {
    try { const m = await api.post(`/api/meetings/${mom.id}/minutes`, { transcript, create_actions: true, email_minutes: true }); toast('Minutes captured; actions added to RAID'); setMom(null); setView(m); reload() } catch (e) { toast(e.message, 'error') }
  }
  const [upcoming, past] = useMemo(() => {
    const now = Date.now(); const d = data || []
    return [d.filter((m) => new Date(m.start) >= now), d.filter((m) => new Date(m.start) < now)]
  }, [data])
  const pname = (id) => projects.data?.find((p) => p.id === id)?.name
  const row = (m) => (
    <div key={m.id} className="list-item">
      <div className="kpi-icon"><CalendarClock size={17} /></div>
      <div style={{ flex: 1, minWidth: 0 }}><div style={{ fontWeight: 700, fontSize: 13.5 }}>{m.title}</div><div className="small muted">{fmtDateTime(m.start)} · {pname(m.project_id) || 'PMO-wide'} · {m.attendees.length} attendees</div></div>
      <Badge>{m.meeting_type}</Badge><Badge color={m.status === 'COMPLETED' ? 'var(--green)' : undefined}>{m.status}</Badge>
      {m.join_url && <a className="btn sm" href={m.join_url} target="_blank" rel="noreferrer"><ExternalLink size={13} />Join</a>}
      {m.minutes?.summary ? <button className="btn sm" onClick={() => setView(m)}><FileText size={13} />MoM</button>
        : can('meeting.schedule', m.pmo_id) && <button className="btn sm primary" onClick={() => setMom(m)}><Sparkles size={13} />Minutes</button>}
    </div>
  )
  return (
    <Page title="Meetings" subtitle="The meeting agent books Teams calls at a free slot, then turns the transcript into minutes, decisions and RAID actions."
      actions={can('meeting.schedule') && <button className="btn primary" onClick={() => setOpen(true)}><Plus size={15} />Schedule</button>}>
      {loading && !data ? <Loading /> : (
        <Grid cols={2}>
          <Card title="Upcoming">{upcoming.length ? upcoming.map(row) : <Empty title="Nothing scheduled" />}</Card>
          <Card title="Past">{past.length ? past.map(row) : <Empty title="No past meetings" />}</Card>
        </Grid>
      )}
      <Modal open={open} onClose={() => setOpen(false)} title="Schedule a meeting" footer={<><button className="btn" onClick={() => setOpen(false)}>Cancel</button><button className="btn primary" disabled={!f.title || !f.pmo_id} onClick={schedule}>Schedule</button></>}>
        <div className="form-grid">
          <label className="field full">Title<input className="input" value={f.title} onChange={set('title')} /></label>
          <label className="field">PMO<select className="input" value={f.pmo_id} onChange={set('pmo_id')}><option value="">Select…</option>{pmos.data?.filter((p) => can('meeting.schedule', p.id)).map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></label>
          <label className="field">Project<select className="input" value={f.project_id} onChange={set('project_id')}><option value="">PMO-wide</option>{projects.data?.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></label>
          <label className="field">Type<select className="input" value={f.meeting_type} onChange={set('meeting_type')}>{TYPES.map((t) => <option key={t}>{t}</option>)}</select></label>
          <label className="field">Duration (min)<input type="number" className="input" value={f.duration_minutes} onChange={set('duration_minutes')} /></label>
          <label className="field full">Preferred start (the agent moves it to the next common free slot)<input type="datetime-local" className="input" value={f.start} onChange={set('start')} /></label>
          <label className="field full">Attendees (emails)<input className="input" value={f.attendees} onChange={set('attendees')} placeholder="health.pm@pmo.local, dev@pmo.local" /></label>
        </div>
      </Modal>
      <Modal open={!!mom} onClose={() => setMom(null)} wide title={`Minutes for ${mom?.title || ''}`} footer={<><button className="btn" onClick={() => setMom(null)}>Cancel</button><button className="btn primary" onClick={minutes}><Sparkles size={15} />Extract minutes</button></>}>
        <div className="small muted" style={{ marginBottom: 8 }}>Paste the Teams transcript (in production the bot pulls it from Graph after the call).</div>
        <textarea className="input" style={{ minHeight: 220 }} value={transcript} onChange={(e) => setTranscript(e.target.value)} />
      </Modal>
      <Modal open={!!view} onClose={() => setView(null)} wide title={`MoM · ${view?.title || ''}`}>
        {view?.minutes && <div className="col" style={{ gap: 12 }}>
          <div>{view.minutes.summary}</div>
          {[['Decisions', view.minutes.decisions], ['Risks', view.minutes.risks]].map(([t, xs]) => xs?.length > 0 && <div key={t}><h4>{t}</h4><ul>{xs.map((x, i) => <li key={i}>{x}</li>)}</ul></div>)}
          {view.minutes.actions?.length > 0 && <div><h4>Actions</h4><table className="tbl"><tbody>{view.minutes.actions.map((a, i) => <tr key={i}><td>{a.title}</td><td className="small">{a.owner}</td><td className="small">{a.due}</td></tr>)}</tbody></table></div>}
        </div>}
      </Modal>
    </Page>
  )
}
