import { motion } from 'framer-motion'
import { useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Check, ClipboardList, Grid3x3, Hourglass, Plus, Search, UserCheck, Users, X } from 'lucide-react'
import { api, fmtDate } from '../lib/api'
import { useAuth } from '../lib/auth'
import { ResourceTable } from '../components/TeamView'
import { Badge, Card, Empty, Grid, Kpi, Loading, Modal, Page, Progress, Tabs, useLoad, useToast } from '../components/ui'

const STATUS = { DRAFT: 'var(--ink-3)', SUBMITTED: 'var(--brand)', PROPOSED: 'var(--brand-2)', APPROVED: 'var(--green)', ALLOCATED: 'var(--green)', HIRING: '#b07a00', REJECTED: 'var(--red)' }

function Candidates({ list, pick, picked }) {
  if (!list) return null
  if (!list.length) return <Empty title="No internal match: consider hiring" />
  return list.map((c, i) => (
    <motion.div key={c.resource_id} className="list-item" initial={{ opacity: 0, x: -8 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: i * .04 }}
      style={{ cursor: pick ? 'pointer' : 'default', background: picked === c.resource_id ? 'var(--brand-soft)' : undefined, borderRadius: 10, padding: 10 }} onClick={() => pick?.(c.resource_id)}>
      <div className="avatar" style={{ background: c.fits ? 'var(--grad)' : '#c6cfdf' }}>{Math.round(c.score)}</div>
      <div style={{ flex: 1, minWidth: 0 }}>
        <div style={{ fontWeight: 700, fontSize: 13.5 }}>{c.name} <span className="muted small">· {c.role} · {c.grade} · {c.location}</span></div>
        <div className="small muted">{c.why}</div>
        <div className="tag-list" style={{ marginTop: 4 }}>{c.skills.slice(0, 5).map((s) => <Badge key={s}>{s}</Badge>)}</div>
      </div>
      {c.on_bench && <Badge color="#b07a00">Bench</Badge>}<Badge color={c.fits ? 'var(--green)' : 'var(--red)'}>{c.free_pct}% free</Badge>
    </motion.div>
  ))
}

function RaiseRRF({ open, onClose, projectId, onDone }) {
  const toast = useToast()
  const projects = useLoad(() => api.get('/api/projects'))
  const today = new Date().toISOString().slice(0, 10)
  const in3 = new Date(Date.now() + 90 * 864e5).toISOString().slice(0, 10)
  const [f, setF] = useState({ project_id: projectId || '', role_title: '', skills: '', grade: '', count: 1, percent: 100, start_date: today, end_date: in3, billable: true, priority: 'P2', justification: '' })
  const [matches, setMatches] = useState(null)
  useEffect(() => { if (projectId) setF((s) => ({ ...s, project_id: projectId })) }, [projectId])
  const skills = f.skills.split(',').map((s) => s.trim()).filter(Boolean)
  useEffect(() => {
    if (!open || (!skills.length && !f.role_title)) { setMatches(null); return }
    const h = setTimeout(() => api.post('/api/resources/match', { skills, role_title: f.role_title, percent: +f.percent, start_date: f.start_date, end_date: f.end_date, grade: f.grade }).then(setMatches).catch(() => {}), 350)
    return () => clearTimeout(h)
  }, [open, f.skills, f.role_title, f.percent, f.start_date, f.end_date, f.grade])
  const submit = async () => {
    try { const r = await api.post('/api/rrfs', { ...f, project_id: Number(f.project_id), skills, count: +f.count, percent: +f.percent }); toast(`${r.code} raised${r.proposed_resource ? `; ${r.proposed_resource} proposed` : ''}`); onDone(); onClose() } catch (e) { toast(e.message, 'error') }
  }
  const set = (k) => (e) => setF({ ...f, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value })
  return (
    <Modal open={open} onClose={onClose} wide title="Raise a resource request (RRF)" footer={<><button className="btn" onClick={onClose}>Cancel</button><button className="btn primary" disabled={!f.project_id || !f.role_title} onClick={submit}><Plus size={15} />Raise RRF</button></>}>
      <div className="grid g2">
        <div className="form-grid">
          <label className="field full">Project<select className="input" value={f.project_id} onChange={set('project_id')}><option value="">Select…</option>{projects.data?.map((p) => <option key={p.id} value={p.id}>{p.code} · {p.name}</option>)}</select></label>
          <label className="field">Role<input className="input" value={f.role_title} onChange={set('role_title')} placeholder="React developer" /></label>
          <label className="field">Grade<select className="input" value={f.grade} onChange={set('grade')}>{['', 'Junior', 'Mid', 'Senior', 'Lead', 'Architect'].map((g) => <option key={g} value={g}>{g || 'Any'}</option>)}</select></label>
          <label className="field full">Skills (comma separated)<input className="input" value={f.skills} onChange={set('skills')} placeholder="React, TypeScript, FHIR" /></label>
          <label className="field">Start<input type="date" className="input" value={f.start_date} onChange={set('start_date')} /></label>
          <label className="field">End<input type="date" className="input" value={f.end_date} onChange={set('end_date')} /></label>
          <label className="field">Allocation %<input type="number" className="input" value={f.percent} onChange={set('percent')} /></label>
          <label className="field">Priority<select className="input" value={f.priority} onChange={set('priority')}>{['P1', 'P2', 'P3'].map((x) => <option key={x}>{x}</option>)}</select></label>
          <label className="switch"><input type="checkbox" checked={f.billable} onChange={set('billable')} />Billable</label>
          <label className="field full">Justification<input className="input" value={f.justification} onChange={set('justification')} /></label>
        </div>
        <div><h3 style={{ marginBottom: 8 }}><Search size={15} /> Live matches from the pool</h3>{matches ? <Candidates list={matches} /> : <div className="small muted">Type a role or skills to see who is free.</div>}</div>
      </div>
    </Modal>
  )
}

function Decide({ rrf, onClose, onDone }) {
  const toast = useToast()
  const [detail, setDetail] = useState(null)
  const [pick, setPick] = useState(null)
  const [notes, setNotes] = useState('')
  useEffect(() => { if (rrf) { setDetail(null); setPick(rrf.proposed_resource_id); api.post(`/api/rrfs/${rrf.id}/match`).then(setDetail) } }, [rrf])
  const decide = async (decision) => {
    try { await api.post(`/api/rrfs/${rrf.id}/decision`, { decision, resource_id: pick, notes }); toast(`RRF ${decision.toLowerCase()}d`); onDone(); onClose() } catch (e) { toast(e.message, 'error') }
  }
  return (
    <Modal open={!!rrf} onClose={onClose} wide title={rrf ? `${rrf.code} · ${rrf.role_title} for ${rrf.project}` : ''}
      footer={<><button className="btn danger" onClick={() => decide('REJECT')}><X size={15} />Reject</button><button className="btn" onClick={() => decide('HIRE')}><Hourglass size={15} />Hire externally</button><button className="btn primary" disabled={!pick} onClick={() => decide('APPROVE')}><Check size={15} />Approve & allocate</button></>}>
      {rrf && <>
        <div className="small muted" style={{ marginBottom: 12 }}>{rrf.percent}% from {fmtDate(rrf.start_date)} to {fmtDate(rrf.end_date)} · {rrf.priority} · {rrf.billable ? 'billable' : 'non-billable'} · skills {rrf.skills.join(', ')}</div>
        {detail ? <Candidates list={detail.candidates} pick={setPick} picked={pick} /> : <Loading rows={1} />}
        <label className="field" style={{ marginTop: 12 }}>Notes<input className="input" value={notes} onChange={(e) => setNotes(e.target.value)} /></label>
      </>}
    </Modal>
  )
}

export default function Resources() {
  const { can } = useAuth()
  const [sp, setSp] = useSearchParams()
  const [tab, setTab] = useState(sp.get('rrf') ? 'rrf' : 'pool')
  const pool = useLoad(() => api.get('/api/resources'))
  const heat = useLoad(() => api.get('/api/resources/heatmap'))
  const rrfs = useLoad(() => api.get('/api/rrfs'))
  const [q, setQ] = useState('')
  const [filter, setFilter] = useState('')
  const [raise, setRaise] = useState(!!sp.get('rrf'))
  const [dec, setDec] = useState(null)
  const rows = useMemo(() => (pool.data || []).filter((r) => (!q || `${r.name} ${r.role} ${r.skills.join(' ')}`.toLowerCase().includes(q.toLowerCase()))
    && (!filter || (filter === 'bench' ? r.on_bench : filter === 'over' ? r.over_allocated : r.rolloff_date && new Date(r.rolloff_date) < new Date(Date.now() + 30 * 864e5)))), [pool.data, q, filter])
  const d = pool.data || []
  if (pool.error) return <Page title="Resources & RRF"><Empty icon={Users} title="No access to the resource pool">{pool.error}</Empty></Page>
  return (
    <Page title="Resources & RRF" subtitle="Pool, bench, capacity and the resource request workflow: PM raises, the bot matches, RM approves, Graph notifies."
      actions={can('rrf.create') && <button className="btn primary" onClick={() => setRaise(true)}><Plus size={15} />Raise RRF</button>}>
      <Grid cols={4} style={{ marginBottom: 16 }}>
        <Kpi icon={Users} label="People" value={d.length} />
        <Kpi icon={UserCheck} label="On bench" value={d.filter((r) => r.on_bench).length} tone="#b07a00" />
        <Kpi label="Avg utilisation" value={d.length ? d.reduce((s, r) => s + r.allocated, 0) / d.length : 0} format={(v) => `${v.toFixed(0)}%`} />
        <Kpi icon={ClipboardList} label="Open RRFs" value={(rrfs.data || []).filter((r) => !['ALLOCATED', 'REJECTED'].includes(r.status)).length} />
      </Grid>
      <Tabs value={tab} onChange={setTab} tabs={[{ key: 'pool', label: 'Resource pool', icon: Users }, { key: 'heat', label: 'Capacity heatmap', icon: Grid3x3 }, { key: 'rrf', label: 'RRF queue', icon: ClipboardList }]} />
      {tab === 'pool' && <Card>
        <div className="row wrap" style={{ marginBottom: 12 }}>
          <input className="input" style={{ maxWidth: 320 }} placeholder="Search name, role, skill" value={q} onChange={(e) => setQ(e.target.value)} />
          {[['', 'Everyone'], ['bench', 'Bench'], ['over', 'Over-allocated'], ['roll', 'Rolling off ≤30d']].map(([k, l]) => <button key={k} className={`chip ${filter === k ? 'selected' : ''}`} onClick={() => setFilter(k)}>{l}</button>)}
        </div>
        {pool.loading && !pool.data ? <Loading rows={1} /> : <ResourceTable rows={rows} />}
      </Card>}
      {tab === 'heat' && <Card title="Supply vs demand by role (FTE)">
        {!heat.data ? <Loading rows={1} /> : <div className="tbl-wrap"><table className="tbl heat">
          <thead><tr><th>Role</th>{heat.data.months.map((m) => <th key={m}>{m}</th>)}</tr></thead>
          <tbody>{heat.data.rows.map((r) => (
            <tr key={r.role}><td style={{ textAlign: 'left', fontWeight: 600 }}>{r.role}</td>{r.cells.map((c, i) => (
              <td key={i} title={`supply ${c.supply} · demand ${c.demand}`} style={{ background: c.gap < -0.4 ? '#fddcdc' : c.gap > 0.4 ? '#fff1c7' : '#d7f3e5', color: c.gap < -0.4 ? '#b3261e' : c.gap > 0.4 ? '#8a6100' : '#137a4b' }}>
                {c.gap > 0 ? '+' : ''}{c.gap}</td>))}</tr>
          ))}</tbody></table>
          <div className="small muted" style={{ marginTop: 8 }}>Green: balanced · Amber: spare capacity (bench risk) · Red: shortfall (raise RRFs or hire)</div></div>}
      </Card>}
      {tab === 'rrf' && <Card>
        {!rrfs.data?.length ? <Empty icon={ClipboardList} title="No RRFs" /> : <table className="tbl">
          <thead><tr><th>RRF</th><th>Project</th><th>Role & skills</th><th>Window</th><th>Proposed</th><th>Status</th><th /></tr></thead>
          <tbody>{rrfs.data.map((r) => (
            <tr key={r.id}>
              <td><b>{r.code}</b><div className="small muted">{r.priority} · {r.percent}%</div></td><td className="small">{r.project}</td>
              <td><b style={{ fontSize: 13 }}>{r.role_title}</b><div className="tag-list">{r.skills.map((s) => <Badge key={s}>{s}</Badge>)}</div></td>
              <td className="small">{fmtDate(r.start_date)} → {fmtDate(r.end_date)}</td>
              <td className="small">{r.proposed_resource || '—'}</td>
              <td><span className="small" style={{ fontWeight: 700, color: STATUS[r.status] }}>{r.status}</span></td>
              <td>{['SUBMITTED', 'PROPOSED', 'DRAFT'].includes(r.status) && can('rrf.approve') && <button className="btn sm primary" onClick={() => setDec(r)}>Review</button>}</td>
            </tr>
          ))}</tbody></table>}
      </Card>}
      <RaiseRRF open={raise} projectId={sp.get('rrf')} onClose={() => { setRaise(false); sp.delete('rrf'); setSp(sp, { replace: true }) }} onDone={() => { rrfs.reload(); setTab('rrf') }} />
      <Decide rrf={dec} onClose={() => setDec(null)} onDone={() => { rrfs.reload(); pool.reload() }} />
    </Page>
  )
}
