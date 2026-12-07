import { AnimatePresence, motion } from 'framer-motion'
import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import {
  AlertTriangle, ArrowRightLeft, Banknote, BookOpen, Bug, CalendarRange, CheckCircle2, ClipboardList, FileStack, Gauge, LayoutDashboard,
  Paperclip, Plus, Save, ShieldCheck, Target, Truck, Upload, Users,
} from 'lucide-react'
import { api, fmtDate, fmtDateTime, money } from '../lib/api'
import { useAuth } from '../lib/auth'
import { Burndown, RiskMatrix, Velocity } from '../components/charts'
import { DocumentsPanel, GeneratePanel, KnowledgePanel } from '../components/panels'
import { ResourceTable } from '../components/TeamView'
import PmoForm, { blankPmo } from '../components/PmoForm'
import { Badge, Card, Dropzone, Empty, ErrorBox, Grid, Kpi, Loading, Modal, Page, Progress, Rag, Tabs, useLoad, useToast } from '../components/ui'

const DIMS = [['rag_schedule', 'Schedule'], ['rag_budget', 'Budget'], ['rag_scope', 'Scope'], ['rag_resource', 'Resource']]
const STATUS_COLORS = { COMPLIANT: 'var(--green)', IN_PROGRESS: '#b07a00', NOT_STARTED: 'var(--ink-3)', NON_COMPLIANT: 'var(--red)', NA: 'var(--ink-3)' }

// ------------------------------------------------------------------ overview
function Overview({ p, reload }) {
  const { can } = useAuth()
  const toast = useToast()
  const edit = can('project.update', p.pmo_id)
  const [st, setSt] = useState(false)
  const [f, setF] = useState({ overall_rag: p.rag, accomplishments: '', next_steps: '', escalations: '' })
  const patch = async (b) => { try { await api.patch(`/api/projects/${p.id}`, b); reload() } catch (e) { toast(e.message, 'error') } }
  const submit = async () => { try { await api.post(`/api/projects/${p.id}/status`, f); toast('Status update published'); setSt(false); reload() } catch (e) { toast(e.message, 'error') } }
  const fin = p.budget != null
  return (
    <>
      <Grid cols={4} style={{ marginBottom: 16 }}>
        <Kpi icon={Gauge} label="Complete" value={p.percent_complete} format={(v) => `${v.toFixed(0)}%`} sub={`${p.phase} phase`} />
        {fin && <Kpi icon={Banknote} label="Budget" value={p.budget} format={money} sub={`CapEx ${money(p.budget_capex)} · OpEx ${money(p.budget_opex)}`} />}
        {fin && <Kpi icon={Target} label="Burn" value={p.burn_rate} format={(v) => `${v.toFixed(0)}%`} sub={`Spent ${money(p.actual_spend)} · forecast ${money(p.forecast_spend)}`} tone={p.forecast_spend > p.budget ? 'var(--red)' : undefined} />}
        <Kpi icon={CalendarRange} label="Timeline" value={fmtDate(p.end_date)} sub={`Started ${fmtDate(p.start_date)}`} />
      </Grid>
      <Grid cols={3} style={{ marginBottom: 16 }}>
        <Card title="Health by dimension" className="span2">
          <div className="dims">{DIMS.map(([k, l]) => (
            <div key={k}>{l}<div>{edit ? (
              <select className="input" style={{ marginTop: 6, padding: '4px 8px', fontSize: 12 }} value={p[k]} onChange={(e) => patch({ [k]: e.target.value })}>{['G', 'A', 'R'].map((x) => <option key={x}>{x}</option>)}</select>
            ) : <Rag v={p[k]} />}</div></div>
          ))}</div>
          <div className="small muted" style={{ marginTop: 10 }}>Overall RAG is the worst dimension, raised automatically when burn passes 100% or the schedule gap widens.</div>
          <div style={{ marginTop: 16 }}><div className="row spread small"><b>Progress</b><span>{Math.round(p.percent_complete)}%</span></div><div style={{ marginTop: 6 }}><Progress value={p.percent_complete} /></div></div>
          {edit && <div className="row" style={{ marginTop: 12 }}>
            <label className="field" style={{ flexDirection: 'row', alignItems: 'center' }}>Update %<input type="range" min={0} max={100} defaultValue={p.percent_complete} onMouseUp={(e) => patch({ percent_complete: Number(e.target.value) })} /></label>
          </div>}
        </Card>
        <Card title="Latest status" action={edit && <button className="btn sm primary" onClick={() => setSt(true)}><Plus size={14} />Weekly update</button>}>
          {p.latest_status ? <div className="col" style={{ gap: 8, fontSize: 13.5 }}>
            <div className="row spread"><span className="small muted">Period ending {fmtDate(p.latest_status.period_end)}</span><Rag v={p.latest_status.overall_rag} /></div>
            <div><b className="small">Done</b><div style={{ whiteSpace: 'pre-wrap' }}>{p.latest_status.accomplishments}</div></div>
            <div><b className="small">Next</b><div style={{ whiteSpace: 'pre-wrap' }}>{p.latest_status.next_steps}</div></div>
            {p.latest_status.escalations && <div style={{ color: 'var(--red)' }}><b className="small">Escalations</b><div>{p.latest_status.escalations}</div></div>}
          </div> : <Empty title="No status yet" />}
        </Card>
      </Grid>
      <Grid cols={2}>
        <Card title="Milestones">
          <div className="timeline">{p.milestones.map((m) => (
            <div key={m.id} className={`t ${m.status === 'DONE' ? 'done' : m.slip_days > 0 ? 'late' : ''}`}>
              <div className="row spread"><b style={{ fontSize: 13.5 }}>{m.name}</b><Badge>{m.status}</Badge></div>
              <div className="small muted">Baseline {fmtDate(m.baseline_date)} · forecast {fmtDate(m.forecast_date)}{m.slip_days > 0 && <span style={{ color: 'var(--red)' }}> · +{m.slip_days}d</span>} · {m.owner}</div>
            </div>
          ))}</div>
        </Card>
        <Card title="About">
          <dl className="kv">
            <dt>Type</dt><dd>{p.category_name}</dd><dt>PMO</dt><dd><Link to={`/pmos/${p.pmo_id}`}>{p.pmo}</Link></dd>
            <dt>Manager</dt><dd>{p.manager}</dd><dt>Sponsor</dt><dd>{p.sponsor || '—'}</dd><dt>Business unit</dt><dd>{p.business_unit}</dd>
            <dt>Priority</dt><dd>{p.priority} · strategic score {p.strategic_score}/5</dd>
            {fin && <><dt>Benefits</dt><dd>{money(p.realized_benefit)} realised of {money(p.expected_benefit)}</dd></>}
            {p.external_refs?.jira && <><dt>Jira</dt><dd><span className="code">{p.external_refs.jira}</span></dd></>}
            <dt>Summary</dt><dd>{p.summary}</dd>
          </dl>
        </Card>
      </Grid>
      <Modal open={st} onClose={() => setSt(false)} title="Weekly status update" footer={<><button className="btn" onClick={() => setSt(false)}>Cancel</button><button className="btn primary" onClick={submit}>Publish</button></>}>
        <div className="col" style={{ gap: 12 }}>
          <div className="row">{['G', 'A', 'R'].map((r) => <button key={r} className={`chip ${f.overall_rag === r ? 'selected' : ''}`} onClick={() => setF({ ...f, overall_rag: r })}>{{ G: 'Green', A: 'Amber', R: 'Red' }[r]}</button>)}</div>
          <label className="field">Accomplishments<textarea className="input" value={f.accomplishments} onChange={(e) => setF({ ...f, accomplishments: e.target.value })} /></label>
          <label className="field">Next steps<textarea className="input" value={f.next_steps} onChange={(e) => setF({ ...f, next_steps: e.target.value })} /></label>
          <label className="field">Escalations<input className="input" value={f.escalations} onChange={(e) => setF({ ...f, escalations: e.target.value })} /></label>
        </div>
      </Modal>
    </>
  )
}

// ------------------------------------------------------------------ RAID
function Raid({ p, reload }) {
  const { can } = useAuth()
  const toast = useToast()
  const edit = can('project.update', p.pmo_id)
  const [kind, setKind] = useState('')
  const [open, setOpen] = useState(false)
  const [f, setF] = useState({ kind: 'RISK', title: '', description: '', probability: 3, impact: 3, owner: '', mitigation: '', due_date: '' })
  const rows = p.raid.filter((r) => !kind || r.kind === kind)
  const add = async () => { try { await api.post(`/api/projects/${p.id}/raid`, { ...f, due_date: f.due_date || null, probability: +f.probability, impact: +f.impact }); toast('Added to RAID log'); setOpen(false); reload() } catch (e) { toast(e.message, 'error') } }
  const setStatus = async (r, status) => { await api.patch(`/api/raid/${r.id}`, { status }); reload() }
  const escalate = async (r) => { await api.patch(`/api/raid/${r.id}`, { escalated: true }); toast('Escalated to the PMO lead'); reload() }
  return (
    <Grid cols={3}>
      <Card title="Risk heat map"><RiskMatrix items={p.raid} /><div className="small muted" style={{ marginTop: 10 }}>Open risks by probability (P) and impact (I).</div></Card>
      <Card title="RAID log" className="span2" action={<div className="row">
        {['', 'RISK', 'ISSUE', 'ACTION', 'DECISION', 'DEPENDENCY', 'ASSUMPTION'].map((k) => <button key={k} className={`chip ${kind === k ? 'selected' : ''}`} onClick={() => setKind(k)}>{k ? k[0] + k.slice(1).toLowerCase() : 'All'}</button>)}
        {edit && <button className="btn primary sm" onClick={() => setOpen(true)}><Plus size={14} />Add</button>}
      </div>}>
        <div className="tbl-wrap"><table className="tbl">
          <thead><tr><th>Item</th><th>Type</th><th>Score</th><th>Owner</th><th>Due</th><th>Status</th><th /></tr></thead>
          <tbody>{rows.map((r) => (
            <tr key={r.id}>
              <td><b style={{ fontSize: 13.5 }}>{r.title}</b>{r.mitigation && <div className="small muted">↳ {r.mitigation}</div>}</td>
              <td><Badge>{r.kind}</Badge></td>
              <td><Badge color={r.score >= 15 ? 'var(--red)' : r.score >= 8 ? '#b07a00' : undefined}>{r.score}</Badge></td>
              <td className="small">{r.owner}</td><td className="small">{fmtDate(r.due_date)}</td>
              <td>{edit ? <select className="input" style={{ padding: '4px 8px', fontSize: 12 }} value={r.status} onChange={(e) => setStatus(r, e.target.value)}>{['OPEN', 'IN_PROGRESS', 'CLOSED'].map((s) => <option key={s}>{s}</option>)}</select> : r.status}</td>
              <td>{r.escalated ? <Badge color="var(--red)">Escalated</Badge> : edit && r.status !== 'CLOSED' && <button className="btn ghost sm" onClick={() => escalate(r)} title="Escalate"><AlertTriangle size={14} /></button>}</td>
            </tr>
          ))}</tbody>
        </table></div>
      </Card>
      <Modal open={open} onClose={() => setOpen(false)} title="New RAID item" footer={<><button className="btn" onClick={() => setOpen(false)}>Cancel</button><button className="btn primary" disabled={!f.title} onClick={add}>Add</button></>}>
        <div className="form-grid">
          <label className="field">Type<select className="input" value={f.kind} onChange={(e) => setF({ ...f, kind: e.target.value })}>{['RISK', 'ISSUE', 'ACTION', 'DECISION', 'DEPENDENCY', 'ASSUMPTION'].map((k) => <option key={k}>{k}</option>)}</select></label>
          <label className="field">Owner<input className="input" value={f.owner} onChange={(e) => setF({ ...f, owner: e.target.value })} /></label>
          <label className="field full">Title<input className="input" value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} /></label>
          <label className="field">Probability (1-5)<input type="number" min={1} max={5} className="input" value={f.probability} onChange={(e) => setF({ ...f, probability: e.target.value })} /></label>
          <label className="field">Impact (1-5)<input type="number" min={1} max={5} className="input" value={f.impact} onChange={(e) => setF({ ...f, impact: e.target.value })} /></label>
          <label className="field">Due<input type="date" className="input" value={f.due_date} onChange={(e) => setF({ ...f, due_date: e.target.value })} /></label>
          <label className="field full">Mitigation / response<input className="input" value={f.mitigation} onChange={(e) => setF({ ...f, mitigation: e.target.value })} /></label>
        </div>
      </Modal>
    </Grid>
  )
}

// ------------------------------------------------------------------ delivery
function Delivery({ p }) {
  const d = p.delivery
  return (
    <>
      <Grid cols={4} style={{ marginBottom: 16 }}>
        <Kpi icon={Gauge} label="Say / do" value={d.say_do || 0} format={(v) => `${v.toFixed(0)}%`} />
        <Kpi icon={Bug} label="Open defects" value={d.open_defects || 0} sub={Object.entries(d.defects || {}).map(([k, v]) => `${k}: ${v}`).join(' · ')} />
        <Kpi label="MTTR" value={d.mttr_days || 0} format={(v) => `${v.toFixed(1)} d`} />
        <Kpi icon={ArrowRightLeft} label="Changes in CAB" value={p.changes.filter((c) => c.cab_status === 'SUBMITTED').length} />
      </Grid>
      <Grid cols={2} style={{ marginBottom: 16 }}>
        <Card title="Velocity">{d.velocity?.length ? <Velocity rows={d.velocity} /> : <Empty title="No sprints (non-Agile project)" />}</Card>
        <Card title={`Burndown · ${d.current_sprint?.name || '—'}`}>{d.current_sprint ? <Burndown sprint={d.current_sprint} height={220} /> : <Empty title="No active sprint" />}</Card>
      </Grid>
      <Grid cols={3}>
        <Card title="Open defects">{p.defects.length ? p.defects.map((x) => <div key={x.key} className="list-item"><Badge color={x.priority === 'P1' ? 'var(--red)' : undefined}>{x.priority}</Badge><div style={{ flex: 1 }}><div style={{ fontSize: 13, fontWeight: 600 }}>{x.title}</div><div className="small muted">{x.key} · {x.assignee} · {x.status}</div></div></div>) : <Empty title="No open defects" />}</Card>
        <Card title="Change requests (CAB)">{p.changes.length ? p.changes.map((c) => <div key={c.id} className="list-item"><ArrowRightLeft size={16} color="var(--brand)" /><div style={{ flex: 1 }}><div style={{ fontSize: 13, fontWeight: 600 }}>{c.key} · {c.title}</div><div className="small muted">{c.type} · {c.risk} risk · window {fmtDateTime(c.window_start)}</div></div><Badge>{c.cab_status}</Badge></div>) : <Empty title="No changes" />}</Card>
        <Card title="Procurement">{p.procurement.length ? p.procurement.map((x) => <div key={x.po} className="list-item"><Truck size={16} color={x.sla_breached ? 'var(--red)' : 'var(--brand-2)'} /><div style={{ flex: 1 }}><div style={{ fontSize: 13, fontWeight: 600 }}>{x.item}</div><div className="small muted">{x.po} · {x.vendor} · {money(x.amount)} · ETA {fmtDate(x.expected_date)}</div></div><Badge color={x.sla_breached ? 'var(--red)' : undefined}>{x.sla_breached ? 'SLA breach' : x.status}</Badge></div>) : <Empty title="No purchase orders" />}</Card>
      </Grid>
    </>
  )
}

// ------------------------------------------------------------------ compliance
function ControlModal({ c, onClose, onSaved }) {
  const toast = useToast()
  const [f, setF] = useState({})
  const [file, setFile] = useState(null)
  useEffect(() => { if (c) { setF({ status: c.status, owner: c.owner, evidence_note: c.evidence_note, due_date: c.due_date || '' }); setFile(null) } }, [c])
  const save = async () => {
    const fd = new FormData()
    Object.entries(f).forEach(([k, v]) => v != null && fd.append(k, v))
    if (file) fd.append('evidence', file)
    try { await api.form(`/api/project-controls/${c.id}`, fd, 'PATCH'); toast('Control updated'); onSaved(); onClose() } catch (e) { toast(e.message, 'error') }
  }
  return (
    <Modal open={!!c} onClose={onClose} title={c ? `${c.framework} ${c.ref}` : ''} footer={<><button className="btn" onClick={onClose}>Cancel</button><button className="btn primary" onClick={save}><Save size={15} />Save</button></>}>
      {c && <div className="col" style={{ gap: 12 }}>
        <div style={{ fontWeight: 600 }}>{c.title}</div>
        <div className="small muted">Evidence expected: {c.evidence_required || '—'} · {c.domain} · {c.phase} phase · {c.severity}</div>
        <div className="row wrap">{['NOT_STARTED', 'IN_PROGRESS', 'COMPLIANT', 'NON_COMPLIANT', 'NA'].map((s) => <button key={s} className={`chip ${f.status === s ? 'selected' : ''}`} onClick={() => setF({ ...f, status: s })}>{s.replaceAll('_', ' ').toLowerCase()}</button>)}</div>
        <div className="form-grid">
          <label className="field">Owner<input className="input" value={f.owner || ''} onChange={(e) => setF({ ...f, owner: e.target.value })} /></label>
          <label className="field">Due<input type="date" className="input" value={f.due_date || ''} onChange={(e) => setF({ ...f, due_date: e.target.value })} /></label>
          <label className="field full">Evidence note<textarea className="input" value={f.evidence_note || ''} onChange={(e) => setF({ ...f, evidence_note: e.target.value })} /></label>
        </div>
        <Dropzone onFile={setFile} label={c.evidence_file ? 'Replace evidence file' : 'Attach evidence'} hint="Any file: report, screenshot, signed form" />
      </div>}
    </Modal>
  )
}

export function ComplianceTab({ p }) {
  const { can } = useAuth()
  const toast = useToast()
  const { data, reload } = useLoad(() => api.get(`/api/projects/${p.id}/compliance`), [p.id])
  const fws = useLoad(() => api.get('/api/compliance/frameworks'))
  const [fw, setFw] = useState('')
  const [ctl, setCtl] = useState(null)
  const [add, setAdd] = useState(false)
  const [sel, setSel] = useState([])
  const [custom, setCustom] = useState(false)
  if (!data) return <Loading />
  const applied = new Set(data.frameworks.map((f) => f.id))
  const rows = data.controls.filter((c) => !fw || c.framework === fw)
  const apply = async () => { try { const r = await api.post(`/api/projects/${p.id}/compliance`, { framework_ids: sel, mandatory: true }); toast(`${r.controls_added} controls added`); setAdd(false); setSel([]); reload() } catch (e) { toast(e.message, 'error') } }
  return (
    <>
      <Grid cols={4} style={{ marginBottom: 16 }}>
        <Kpi icon={ShieldCheck} label="Compliance score" value={data.overall.score} format={(v) => `${v.toFixed(1)}%`} tone={data.overall.rag === 'R' ? 'var(--red)' : data.overall.rag === 'A' ? '#b07a00' : 'var(--green)'} />
        <Kpi icon={CheckCircle2} label="Compliant controls" value={data.overall.counts.COMPLIANT || 0} sub={`of ${data.overall.total}`} />
        <Kpi icon={ClipboardList} label="In progress" value={data.overall.counts.IN_PROGRESS || 0} />
        <Kpi icon={AlertTriangle} label="Overdue" value={data.overall.overdue} tone={data.overall.overdue ? 'var(--red)' : undefined} />
      </Grid>
      <Grid cols={Math.min(4, data.frameworks.length || 1)} style={{ marginBottom: 16 }}>
        {data.frameworks.map((f) => (
          <Card key={f.id} onClick={() => setFw(fw === f.code ? '' : f.code)} style={fw === f.code ? { borderColor: 'var(--brand)' } : null}>
            <div className="row spread"><b>{f.code}</b><Rag v={f.rag} word={false} /></div>
            <div className="small muted" style={{ margin: '4px 0 10px' }}>{f.name}{f.mandatory ? ' · required' : ''}{!f.is_builtin ? ' · custom' : ''}</div>
            <Progress value={f.score} /><div className="small" style={{ marginTop: 6 }}>{f.score}% · {f.counts.COMPLIANT || 0}/{f.total} controls</div>
          </Card>
        ))}
      </Grid>
      <Card title={`Controls${fw ? ` · ${fw}` : ''}`} action={can('project.update', p.pmo_id) && <div className="row">
        <button className="btn sm" onClick={() => setCustom(true)}><Upload size={14} />Custom compliance</button>
        <button className="btn primary sm" onClick={() => setAdd(true)}><Plus size={14} />Add framework</button>
      </div>}>
        <div className="tbl-wrap"><table className="tbl">
          <thead><tr><th>Control</th><th>Framework</th><th>Phase</th><th>Severity</th><th>Owner</th><th>Due</th><th>Status</th><th /></tr></thead>
          <tbody>{rows.map((c) => (
            <tr key={c.id} className="click" onClick={() => setCtl(c)}>
              <td><b style={{ fontSize: 13 }}>{c.title}</b><div className="small muted">{c.ref} · evidence: {c.evidence_required}</div></td>
              <td><Badge>{c.framework}</Badge></td><td className="small">{c.phase}</td>
              <td><Badge color={c.severity === 'CRITICAL' ? 'var(--red)' : c.severity === 'HIGH' ? '#b07a00' : undefined}>{c.severity}</Badge></td>
              <td className="small">{c.owner}</td><td className="small">{fmtDate(c.due_date)}</td>
              <td><span className="small" style={{ fontWeight: 700, color: STATUS_COLORS[c.status] }}>{c.status.replaceAll('_', ' ')}</span></td>
              <td>{c.evidence_file && <Paperclip size={14} />}</td>
            </tr>
          ))}</tbody>
        </table></div>
      </Card>
      <ControlModal c={ctl} onClose={() => setCtl(null)} onSaved={reload} />
      <Modal open={add} onClose={() => setAdd(false)} wide title="Apply more compliance frameworks" footer={<><button className="btn" onClick={() => setAdd(false)}>Cancel</button><button className="btn primary" disabled={!sel.length} onClick={apply}>Apply {sel.length || ''}</button></>}>
        <div className="grid g3">{fws.data?.filter((f) => !applied.has(f.id)).map((f) => (
          <label key={f.id} className={`check ${sel.includes(f.id) ? 'on' : ''}`}>
            <input type="checkbox" checked={sel.includes(f.id)} onChange={() => setSel((s) => s.includes(f.id) ? s.filter((x) => x !== f.id) : [...s, f.id])} />
            <div><b>{f.code}</b><div className="small muted">{f.name} · {f.controls_count} controls</div></div>
          </label>
        ))}</div>
      </Modal>
      <CustomFramework open={custom} onClose={() => setCustom(false)} pmoId={p.pmo_id} projectId={p.id} onDone={reload} />
    </>
  )
}

export function CustomFramework({ open, onClose, pmoId, projectId, onDone }) {
  const toast = useToast()
  const [file, setFile] = useState(null)
  const [f, setF] = useState({ name: '', category: 'Custom', description: '' })
  const [busy, setBusy] = useState(false)
  const submit = async () => {
    setBusy(true)
    const fd = new FormData()
    fd.append('file', file); fd.append('pmo_id', pmoId)
    if (projectId) fd.append('project_id', projectId)
    Object.entries(f).forEach(([k, v]) => fd.append(k, v))
    try { const r = await api.form('/api/compliance/frameworks', fd); toast(`${r.name}: ${r.controls_count} controls learned`); onDone?.(r); onClose() } catch (e) { toast(e.message, 'error') } finally { setBusy(false) }
  }
  return (
    <Modal open={open} onClose={onClose} title="Upload custom compliance" footer={<><button className="btn" onClick={onClose}>Cancel</button><button className="btn primary" disabled={!file || !f.name || busy} onClick={submit}><Upload size={15} />{busy ? 'Learning controls…' : 'Upload & train'}</button></>}>
      <div className="col" style={{ gap: 12 }}>
        <div className="small muted">Upload a controls sheet (columns: ref, title, domain, phase, evidence, severity) or a policy document with numbered “shall / must” clauses. The bot extracts controls, tracks them on the project and answers questions from the text.</div>
        <Dropzone accept=".xlsx,.csv,.pdf,.docx,.txt,.md" onFile={(x) => { setFile(x); setF((s) => ({ ...s, name: s.name || x.name.replace(/\.[^.]+$/, '') })) }} />
        <div className="form-grid">
          <label className="field">Name<input className="input" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} placeholder="e.g. Client InfoSec Addendum" /></label>
          <label className="field">Category<input className="input" value={f.category} onChange={(e) => setF({ ...f, category: e.target.value })} /></label>
          <label className="field full">Description<input className="input" value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></label>
        </div>
      </div>
    </Modal>
  )
}

// ------------------------------------------------------------------ transfer
function Transfer({ p, open, onClose }) {
  const toast = useToast()
  const nav = useNavigate()
  const pmos = useLoad(() => api.get('/api/pmos'))
  const [mode, setMode] = useState('existing')
  const [to, setTo] = useState('')
  const [np, setNp] = useState(blankPmo(1))
  const [reason, setReason] = useState('')
  const [moveTeam, setMoveTeam] = useState(true)
  const go = async () => {
    try {
      await api.post(`/api/projects/${p.id}/transfer`, { to_pmo_id: mode === 'existing' ? Number(to) : null, new_pmo: mode === 'new' ? np : null, reason, move_team_home: moveTeam })
      toast('Project moved; templates, SOPs and compliance now follow the new PMO'); onClose(); nav(0)
    } catch (e) { toast(e.message, 'error') }
  }
  return (
    <Modal open={open} onClose={onClose} wide title={`Move ${p.name} to another PMO`} footer={<><button className="btn" onClick={onClose}>Cancel</button><button className="btn primary" disabled={mode === 'existing' ? !to : !np.name} onClick={go}><ArrowRightLeft size={15} />Transfer</button></>}>
      <div className="col" style={{ gap: 14 }}>
        <div className="small muted">Use this when a running project moves between business units or accounts. History is kept in the transfer log.</div>
        <div className="row"><button className={`chip ${mode === 'existing' ? 'selected' : ''}`} onClick={() => setMode('existing')}>Existing PMO</button><button className={`chip ${mode === 'new' ? 'selected' : ''}`} onClick={() => setMode('new')}>Create a new PMO for it</button></div>
        {mode === 'existing' ? <label className="field">Destination<select className="input" value={to} onChange={(e) => setTo(e.target.value)}><option value="">Select…</option>{pmos.data?.filter((x) => x.id !== p.pmo_id).map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}</select></label>
          : <PmoForm value={np} onChange={setNp} pmos={pmos.data} />}
        <label className="field">Reason<input className="input" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. Account moved from BFSI to Healthcare BU" /></label>
        <label className="switch"><input type="checkbox" checked={moveTeam} onChange={(e) => setMoveTeam(e.target.checked)} />Move the team's home PMO too</label>
      </div>
    </Modal>
  )
}

// ------------------------------------------------------------------ page
export default function ProjectPage() {
  const { id } = useParams()
  const [sp, setSp] = useSearchParams()
  const nav = useNavigate()
  const { can } = useAuth()
  const tab = sp.get('tab') || 'overview'
  const setTab = (t) => setSp({ tab: t }, { replace: true })
  const { data: p, error, reload } = useLoad(() => api.get(`/api/projects/${id}`), [id])
  const [docKey, setDocKey] = useState(0)
  const [tr, setTr] = useState(false)
  if (error) return <Page title="Project"><ErrorBox error={error} /></Page>
  if (!p) return <Page title=" "><Loading /></Page>
  const crumbs = p.pmo_path.map((x, i) => <span key={x.id} className="row" style={{ gap: 6 }}>{i > 0 && '›'}<Link to={`/pmos/${x.id}`}>{x.name}</Link></span>)
  return (
    <Page crumbs={crumbs} title={<span className="row">{p.name}<Rag v={p.rag} /></span>}
      subtitle={`${p.code} · ${p.category_name} · ${p.phase} · managed by ${p.manager}`}
      actions={<>
        {can('project.transfer', p.pmo_id) && <button className="btn" onClick={() => setTr(true)}><ArrowRightLeft size={15} />Transfer</button>}
        {can('rrf.create', p.pmo_id) && <button className="btn" onClick={() => nav(`/resources?rrf=${p.id}`)}><Users size={15} />Request resource</button>}
        {can('document.generate', p.pmo_id) && <button className="btn primary" onClick={() => setTab('documents')}><FileStack size={15} />Generate deck</button>}
      </>}>
      <Tabs value={tab} onChange={setTab} tabs={[
        { key: 'overview', label: 'Overview', icon: LayoutDashboard }, { key: 'raid', label: 'RAID', icon: AlertTriangle },
        { key: 'delivery', label: 'Delivery', icon: Gauge }, { key: 'compliance', label: 'Compliance', icon: ShieldCheck },
        { key: 'sow', label: 'SOP & SOW', icon: BookOpen }, { key: 'team', label: 'Team', icon: Users },
        { key: 'documents', label: 'Documents', icon: FileStack }]} />
      <AnimatePresence mode="wait">
        <motion.div key={tab} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -6 }} transition={{ duration: .22 }}>
          {tab === 'overview' && <Overview p={p} reload={reload} />}
          {tab === 'raid' && <Raid p={p} reload={reload} />}
          {tab === 'delivery' && <Delivery p={p} />}
          {tab === 'compliance' && <ComplianceTab p={p} />}
          {tab === 'sow' && <KnowledgePanel pmoId={p.pmo_id} projectId={p.id} title="Project SOP & SOW (the bot runs the project by these)" />}
          {tab === 'team' && <Card title="Allocated team" action={can('rrf.create', p.pmo_id) && <button className="btn primary sm" onClick={() => nav(`/resources?rrf=${p.id}`)}><Plus size={14} />Raise RRF</button>}><ResourceTable rows={p.team} /></Card>}
          {tab === 'documents' && <Grid cols={2}><GeneratePanel pmoId={p.pmo_id} projectId={p.id} onGenerated={() => setDocKey((k) => k + 1)} /><DocumentsPanel projectId={p.id} refreshKey={docKey} /></Grid>}
        </motion.div>
      </AnimatePresence>
      <Transfer p={p} open={tr} onClose={() => setTr(false)} />
    </Page>
  )
}
