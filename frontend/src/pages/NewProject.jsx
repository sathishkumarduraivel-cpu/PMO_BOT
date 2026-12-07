import { AnimatePresence, motion } from 'framer-motion'
import { useEffect, useMemo, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import {
  ArrowLeft, ArrowRight, Brain, Briefcase, Building, Check, CheckCircle2, Code, FileText, HeartPulse, Landmark, PartyPopper,
  Rocket, Server, Shield, ShieldCheck, ShoppingCart, Trash2, Upload,
} from 'lucide-react'
import { api, money, PMO_COLORS } from '../lib/api'
import { useAuth } from '../lib/auth'
import PmoForm, { blankPmo } from '../components/PmoForm'
import { Badge, Card, Dropzone, Loading, Page, useToast } from '../components/ui'

const ICONS = { 'heart-pulse': HeartPulse, landmark: Landmark, shield: Shield, code: Code, server: Server, brain: Brain, building: Building, 'shopping-cart': ShoppingCart, briefcase: Briefcase }
const STEPS = ['Project type', 'Project PMO', 'Compliance', 'Details', 'SOW & SOP', 'Review']
const slide = { initial: (d) => ({ opacity: 0, x: d * 40 }), animate: { opacity: 1, x: 0, transition: { duration: .3, ease: [.2, .8, .2, 1] } }, exit: (d) => ({ opacity: 0, x: d * -40, transition: { duration: .18 } }) }

export default function NewProject() {
  const nav = useNavigate()
  const toast = useToast()
  const { can, me } = useAuth()
  const [sp] = useSearchParams()
  const [step, setStep] = useState(0)
  const [dir, setDir] = useState(1)
  const [types, setTypes] = useState(null)
  const [pmos, setPmos] = useState([])
  const [frameworks, setFrameworks] = useState([])
  const [users, setUsers] = useState([])
  const [cat, setCat] = useState(null)
  const [pmoMode, setPmoMode] = useState(sp.get('pmo') ? 'existing' : 'new')
  const [pmoId, setPmoId] = useState(sp.get('pmo') || '')
  const [newPmo, setNewPmo] = useState(blankPmo(null))
  const [fids, setFids] = useState([])
  const [customFw, setCustomFw] = useState([])
  const [docs, setDocs] = useState([])
  const [d, setD] = useState({ name: '', business_unit: '', sponsor: '', manager_id: me.id, start_date: '', end_date: '', budget_capex: 0, budget_opex: 0, expected_benefit: 0, priority: 'P2', strategic_score: 3, summary: '', jira_key: '' })
  const [busy, setBusy] = useState(false)
  const [done, setDone] = useState(null)

  useEffect(() => {
    api.get('/api/catalog/project-types').then(setTypes)
    api.get('/api/pmos').then(setPmos)
    api.get('/api/compliance/frameworks').then(setFrameworks)
    api.get('/api/users/directory').then(setUsers).catch(() => {})
  }, [])
  const t = types?.find((x) => x.code === cat)
  const creatable = pmos.filter((p) => can('project.create', p.id))
  const parents = pmos.filter((p) => can('pmo.create', p.id))

  const pickType = (x) => {
    setCat(x.code)
    setFids(x.required_frameworks.map((f) => f.id))
    const parent = parents.find((p) => p.pmo_type === (x.delivery === 'INFRA' ? 'INFRA' : 'DEV')) || parents[0]
    setNewPmo((n) => ({ ...n, pmo_type: x.pmo_type || 'PROJECT', methodology: x.methodology, parent_id: n.parent_id || parent?.id }))
  }
  const go = (n) => { setDir(n > step ? 1 : -1); setStep(n) }
  const valid = [!!cat, pmoMode === 'existing' ? !!pmoId : !!newPmo.name && !!newPmo.parent_id, true, !!d.name, true, true]
  const toggle = (id) => setFids((s) => s.includes(id) ? s.filter((x) => x !== id) : [...s, id])
  const others = useMemo(() => frameworks.filter((f) => t && ![...t.required_frameworks, ...t.recommended_frameworks].some((x) => x.id === f.id)), [frameworks, t])

  const create = async () => {
    setBusy(true)
    try {
      const body = { ...d, category: cat, framework_ids: fids, start_date: d.start_date || null, end_date: d.end_date || null, manager_id: d.manager_id ? Number(d.manager_id) : null,
        budget_capex: +d.budget_capex, budget_opex: +d.budget_opex, expected_benefit: +d.expected_benefit, strategic_score: +d.strategic_score,
        pmo_id: pmoMode === 'existing' ? Number(pmoId) : null, new_pmo: pmoMode === 'new' ? newPmo : null }
      const p = await api.post('/api/projects', body)
      const results = []
      for (const c of customFw) {
        const fd = new FormData(); fd.append('file', c.file); fd.append('name', c.name); fd.append('pmo_id', p.pmo_id); fd.append('project_id', p.id); fd.append('category', 'Custom')
        try { const r = await api.form('/api/compliance/frameworks', fd); results.push(`${r.name}: ${r.controls_count} controls`) } catch (e) { results.push(`${c.name}: ${e.message}`) }
      }
      for (const x of docs) {
        const fd = new FormData(); fd.append('file', x.file); fd.append('doc_type', x.doc_type); fd.append('title', x.file.name.replace(/\.[^.]+$/, '')); fd.append('project_id', p.id)
        try { const r = await api.form(`/api/pmos/${p.pmo_id}/knowledge`, fd); results.push(`${r.doc_type} indexed`); if (r.doc_type === 'SOW') await api.post(`/api/knowledge/${r.id}/apply`).then((a) => results.push(`SOW applied: ${a.created.milestones} milestones, ${a.created.actions} actions`)).catch(() => {}) } catch (e) { results.push(`${x.file.name}: ${e.message}`) }
      }
      setDone({ p, results })
    } catch (e) { toast(e.message, 'error') } finally { setBusy(false) }
  }

  if (!types) return <Page title="New project"><Loading /></Page>
  if (done) return (
    <Page title="Project created">
      <motion.div className="card" initial={{ scale: .95, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} style={{ textAlign: 'center', padding: 40 }}>
        <motion.div initial={{ rotate: -20, scale: 0 }} animate={{ rotate: 0, scale: 1 }} transition={{ type: 'spring', stiffness: 260, damping: 14 }}><PartyPopper size={54} color="var(--brand-2)" /></motion.div>
        <h1 style={{ marginTop: 12 }}>{done.p.name} is live</h1>
        <div className="muted" style={{ marginTop: 8 }}>{done.p.code} in {done.p.pmo} · {done.p.controls_created} compliance controls scheduled · initiation milestones and ceremonies set up</div>
        {done.results.length > 0 && <div className="col" style={{ margin: '18px auto', maxWidth: 520, textAlign: 'left' }}>{done.results.map((r, i) => <div key={i} className="row small"><CheckCircle2 size={15} color="var(--green)" />{r}</div>)}</div>}
        <div className="row" style={{ justifyContent: 'center', marginTop: 18 }}>
          <button className="btn" onClick={() => nav(`/pmos/${done.p.pmo_id}`)}>Open PMO</button>
          <button className="btn primary" onClick={() => nav(`/projects/${done.p.id}`)}><Rocket size={15} />Open project</button>
        </div>
      </motion.div>
    </Page>
  )

  return (
    <Page title="New project" subtitle="Pick the type, give it a PMO, confirm compliance, and the bot sets up governance for you.">
      <div className="steps">{STEPS.map((s, i) => (
        <button key={s} className={`step ${i === step ? 'on' : i < step ? 'done' : ''}`} onClick={() => i < step && go(i)} style={{ cursor: i < step ? 'pointer' : 'default' }}>
          <span className="step-n">{i < step ? <Check size={13} /> : i + 1}</span>{s}
        </button>
      ))}</div>
      <div style={{ minHeight: 420, position: 'relative' }}>
        <AnimatePresence mode="wait" custom={dir}>
          <motion.div key={step} custom={dir} variants={slide} initial="initial" animate="animate" exit="exit">
            {step === 0 && (
              <div className="grid g3">{types.map((x, i) => {
                const I = ICONS[x.icon] || Briefcase
                return (
                  <motion.div key={x.code} className={`type-card ${cat === x.code ? 'sel' : ''}`} onClick={() => pickType(x)} initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * .04 }}>
                    <div className="row spread"><div className="kpi-icon"><I size={19} /></div>{cat === x.code && <CheckCircle2 color="var(--brand)" />}</div>
                    <h3 style={{ margin: '12px 0 4px' }}>{x.name}</h3>
                    <div className="small muted" style={{ minHeight: 34 }}>{x.description}</div>
                    <div className="tag-list" style={{ marginTop: 10 }}>{x.required.map((r) => <Badge key={r} color="var(--brand)">{r}</Badge>)}{x.recommended.slice(0, 2).map((r) => <Badge key={r}>{r}</Badge>)}</div>
                    <div className="small muted" style={{ marginTop: 8 }}>{x.methodology} · {x.ceremonies.length} ceremonies</div>
                  </motion.div>
                )
              })}</div>
            )}
            {step === 1 && (
              <Card>
                <div className="row" style={{ marginBottom: 16 }}>
                  <button className={`chip ${pmoMode === 'new' ? 'selected' : ''}`} onClick={() => setPmoMode('new')} disabled={!parents.length}>Create a dedicated {t?.name} PMO</button>
                  <button className={`chip ${pmoMode === 'existing' ? 'selected' : ''}`} onClick={() => setPmoMode('existing')}>Use an existing PMO</button>
                </div>
                {pmoMode === 'existing' ? (
                  <div className="grid g3">{creatable.map((p) => (
                    <div key={p.id} className={`type-card ${String(pmoId) === String(p.id) ? 'sel' : ''}`} onClick={() => setPmoId(p.id)} style={{ padding: 14 }}>
                      <span className="node-type" style={{ background: PMO_COLORS[p.pmo_type] }}>{p.pmo_type}</span>
                      <div style={{ fontWeight: 700, marginTop: 8 }}>{p.name}</div>
                      <div className="small muted">{p.account_name || p.business_unit || 'Internal'} · {p.stats.projects} projects</div>
                    </div>
                  ))}</div>
                ) : <PmoForm value={newPmo} onChange={setNewPmo} pmos={parents} />}
              </Card>
            )}
            {step === 2 && t && (
              <div className="col" style={{ gap: 16 }}>
                <Card title={<span className="row" style={{ gap: 8 }}><ShieldCheck size={17} color="var(--brand)" />Built-in compliance for {t.name}</span>}>
                  <div className="small muted" style={{ marginBottom: 12 }}>Required packs are pre-selected. Each adds controls with owners and due dates by project phase; the bot tracks evidence and flags gaps.</div>
                  <h4 style={{ margin: '4px 0 8px' }}>Required</h4>
                  <div className="grid g3">{t.required_frameworks.map((f) => <FwCheck key={f.id} f={f} on={fids.includes(f.id)} toggle={toggle} />)}</div>
                  <h4 style={{ margin: '16px 0 8px' }}>Recommended</h4>
                  <div className="grid g3">{t.recommended_frameworks.map((f) => <FwCheck key={f.id} f={f} on={fids.includes(f.id)} toggle={toggle} />)}</div>
                  {others.length > 0 && <><h4 style={{ margin: '16px 0 8px' }}>Other packs</h4><div className="grid g3">{others.map((f) => <FwCheck key={f.id} f={{ ...f, controls: f.controls_count }} on={fids.includes(f.id)} toggle={toggle} />)}</div></>}
                </Card>
                <Card title="Custom compliance (optional)">
                  <div className="small muted" style={{ marginBottom: 10 }}>Client security addendum, internal policy or regulator checklist? Upload it and the bot learns its controls for this project. Happy with the built-in packs? Skip this.</div>
                  <Dropzone accept=".xlsx,.csv,.pdf,.docx,.txt,.md" onFile={(f) => setCustomFw((s) => [...s, { file: f, name: f.name.replace(/\.[^.]+$/, '') }])} label="Add a controls sheet or policy document" />
                  {customFw.map((c, i) => (
                    <div key={i} className="list-item"><FileText size={16} /><input className="input" value={c.name} onChange={(e) => setCustomFw((s) => s.map((x, j) => j === i ? { ...x, name: e.target.value } : x))} /><button className="btn ghost sm" onClick={() => setCustomFw((s) => s.filter((_, j) => j !== i))}><Trash2 size={14} /></button></div>
                  ))}
                </Card>
              </div>
            )}
            {step === 3 && (
              <Card>
                <div className="form-grid">
                  <label className="field full">Project name<input className="input" autoFocus value={d.name} onChange={(e) => setD({ ...d, name: e.target.value })} placeholder="e.g. Clinical Trials Data Platform" /></label>
                  <label className="field">Start<input type="date" className="input" value={d.start_date} onChange={(e) => setD({ ...d, start_date: e.target.value })} /></label>
                  <label className="field">End<input type="date" className="input" value={d.end_date} onChange={(e) => setD({ ...d, end_date: e.target.value })} /></label>
                  <label className="field">Project manager<select className="input" value={d.manager_id} onChange={(e) => setD({ ...d, manager_id: e.target.value })}>{users.map((u) => <option key={u.id} value={u.id}>{u.full_name}</option>)}</select></label>
                  <label className="field">Sponsor<input className="input" value={d.sponsor} onChange={(e) => setD({ ...d, sponsor: e.target.value })} /></label>
                  <label className="field">CapEx budget<input type="number" className="input" value={d.budget_capex} onChange={(e) => setD({ ...d, budget_capex: e.target.value })} /></label>
                  <label className="field">OpEx budget<input type="number" className="input" value={d.budget_opex} onChange={(e) => setD({ ...d, budget_opex: e.target.value })} /></label>
                  <label className="field">Expected benefit<input type="number" className="input" value={d.expected_benefit} onChange={(e) => setD({ ...d, expected_benefit: e.target.value })} /></label>
                  <label className="field">Priority<select className="input" value={d.priority} onChange={(e) => setD({ ...d, priority: e.target.value })}>{['P1', 'P2', 'P3'].map((x) => <option key={x}>{x}</option>)}</select></label>
                  <label className="field">Strategic score (1-5)<input type="number" min={1} max={5} className="input" value={d.strategic_score} onChange={(e) => setD({ ...d, strategic_score: e.target.value })} /></label>
                  <label className="field">Jira project key<input className="input" value={d.jira_key} onChange={(e) => setD({ ...d, jira_key: e.target.value.toUpperCase() })} /></label>
                  <label className="field full">Summary<textarea className="input" value={d.summary} onChange={(e) => setD({ ...d, summary: e.target.value })} /></label>
                </div>
              </Card>
            )}
            {step === 4 && (
              <Card title="Give the bot its rulebook (optional)">
                <div className="small muted" style={{ marginBottom: 12 }}>Upload the SOW and any project SOP. The bot reads them, builds milestones, deliverable actions and assumption logs from the SOW, and follows the SOP when it reports, escalates and schedules.</div>
                <div className="grid g2">
                  {['SOW', 'SOP'].map((k) => (
                    <div key={k}><b>{k === 'SOW' ? 'Statement of work' : 'Project SOP'}</b><div style={{ marginTop: 8 }}><Dropzone accept=".pdf,.docx,.txt,.md" onFile={(f) => setDocs((s) => [...s.filter((x) => x.doc_type !== k), { doc_type: k, file: f }])} label={docs.find((x) => x.doc_type === k)?.file.name || `Drop the ${k} here`} /></div></div>
                  ))}
                </div>
              </Card>
            )}
            {step === 5 && t && (
              <Card title="Review">
                <dl className="kv">
                  <dt>Project</dt><dd><b>{d.name}</b> · {d.priority} · {d.start_date || '—'} → {d.end_date || '—'}</dd>
                  <dt>Type</dt><dd>{t.name} · {t.methodology}</dd>
                  <dt>PMO</dt><dd>{pmoMode === 'existing' ? pmos.find((p) => String(p.id) === String(pmoId))?.name : <>New {newPmo.pmo_type.toLowerCase()} PMO <b>{newPmo.name}</b> under {pmos.find((p) => p.id === newPmo.parent_id)?.name}</>}</dd>
                  <dt>Budget</dt><dd>{money(+d.budget_capex + +d.budget_opex)}</dd>
                  <dt>Compliance</dt><dd className="tag-list">{frameworks.filter((f) => fids.includes(f.id)).map((f) => <Badge key={f.id}>{f.code}</Badge>)}{customFw.map((c) => <Badge key={c.name} color="var(--brand-2)">{c.name}</Badge>)}</dd>
                  <dt>Documents</dt><dd>{docs.length ? docs.map((x) => `${x.doc_type}: ${x.file.name}`).join(', ') : 'None'}</dd>
                  <dt>Set up for you</dt><dd>Initiation milestones, recurring ceremonies ({t.ceremonies.join(', ')}), compliance controls with due dates by phase</dd>
                </dl>
              </Card>
            )}
          </motion.div>
        </AnimatePresence>
      </div>
      <div className="row spread" style={{ marginTop: 18 }}>
        <button className="btn" onClick={() => (step ? go(step - 1) : nav(-1))}><ArrowLeft size={15} />{step ? 'Back' : 'Cancel'}</button>
        {step < STEPS.length - 1
          ? <button className="btn primary" disabled={!valid[step]} onClick={() => go(step + 1)}>{step === 2 && !customFw.length ? 'Continue with built-in packs' : step === 4 && !docs.length ? 'Skip for now' : 'Next'}<ArrowRight size={15} /></button>
          : <button className="btn primary" disabled={busy} onClick={create}><Rocket size={15} />{busy ? 'Creating…' : 'Create project'}</button>}
      </div>
    </Page>
  )
}

function FwCheck({ f, on, toggle }) {
  return (
    <label className={`check ${on ? 'on' : ''}`}>
      <input type="checkbox" checked={on} onChange={() => toggle(f.id)} />
      <div><b>{f.code}</b><div className="small muted">{f.name} · {f.controls} controls</div></div>
    </label>
  )
}
