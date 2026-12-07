import { useEffect, useMemo, useState } from 'react'
import { Library, ShieldCheck, Upload } from 'lucide-react'
import { api } from '../lib/api'
import { ComplianceHeat } from '../components/DashboardView'
import { CustomFramework } from './ProjectPage'
import PmoPicker, { usePmoPick } from '../components/PmoPicker'
import { Badge, Card, Grid, Kpi, Loading, Modal, Page, Tabs, useLoad } from '../components/ui'

const CAT_COLORS = { Healthcare: '#0e7c86', Finance: '#2f6db5', Security: '#7b5cff', Privacy: '#c04cff', 'IT Service': '#e0622d', Quality: '#22a06b', Accessibility: '#f2a900' }

function FrameworkDetail({ id, onClose }) {
  const [f, setF] = useState(null)
  useEffect(() => { if (id) { setF(null); api.get(`/api/compliance/frameworks/${id}`).then(setF) } }, [id])
  return (
    <Modal open={!!id} onClose={onClose} wide title={f ? `${f.code} · ${f.name}` : 'Framework'}>
      {!f ? <Loading rows={1} /> : <>
        <div className="small muted" style={{ marginBottom: 12 }}>{f.description} · {f.version}</div>
        <table className="tbl"><thead><tr><th>Ref</th><th>Control</th><th>Domain</th><th>Phase</th><th>Evidence</th><th>Severity</th></tr></thead>
          <tbody>{f.controls.map((c) => <tr key={c.id}><td className="small"><span className="code">{c.ref}</span></td><td style={{ fontSize: 13 }}>{c.title}</td><td className="small">{c.domain}</td><td className="small">{c.phase}</td><td className="small">{c.evidence}</td><td><Badge color={c.severity === 'CRITICAL' ? 'var(--red)' : undefined}>{c.severity}</Badge></td></tr>)}</tbody></table>
        <div className="small muted" style={{ marginTop: 10 }}>Control text is a paraphrased checklist for project governance, not the official standard. Confirm scope with your compliance team.</div>
      </>}
    </Modal>
  )
}

export default function Compliance() {
    const [tab, setTab] = useState('portfolio')
  const fws = useLoad(() => api.get('/api/compliance/frameworks'))
  const dash = useLoad(() => api.get('/api/dashboards/epmo'))
  const types = useLoad(() => api.get('/api/catalog/project-types'))
  const pick = usePmoPick('sop.manage', 'comp')
  const [open, setOpen] = useState(null)
  const [up, setUp] = useState(false)
  const groups = useMemo(() => {
    const g = {}
    ;(fws.data || []).forEach((f) => { (g[f.is_builtin ? f.category : 'Custom'] ||= []).push(f) })
    return g
  }, [fws.data])
  const comp = dash.data?.compliance
  return (
    <Page title="Compliance" subtitle="Built-in packs by project type, your own uploaded standards, and live control status across the portfolio."
      actions={pick.pmos.length > 0 && <><PmoPicker pick={pick} /><button className="btn primary" onClick={() => setUp(true)}><Upload size={15} />Upload custom compliance</button></>}>
      <Tabs value={tab} onChange={setTab} tabs={[{ key: 'portfolio', label: 'Portfolio status', icon: ShieldCheck }, { key: 'library', label: 'Framework library', icon: Library }, { key: 'types', label: 'Project types' }]} />
      {tab === 'portfolio' && (!comp ? <Loading /> : <>
        <Grid cols={3} style={{ marginBottom: 16 }}>
          <Kpi icon={ShieldCheck} label="Average score" value={comp.avg_score} format={(v) => `${v.toFixed(1)}%`} />
          <Kpi label="Projects below 60%" value={comp.non_compliant_projects} tone={comp.non_compliant_projects ? 'var(--red)' : undefined} />
          <Kpi label="Frameworks in use" value={comp.frameworks.length} />
        </Grid>
        <Card title="Score by project and framework"><ComplianceHeat comp={comp} /></Card>
      </>)}
      {tab === 'library' && (!fws.data ? <Loading /> : Object.entries(groups).map(([cat, list]) => (
        <div key={cat} style={{ marginBottom: 18 }}>
          <h3 style={{ marginBottom: 10 }}>{cat}</h3>
          <Grid cols={4}>{list.map((f) => (
            <Card key={f.id} onClick={() => setOpen(f.id)} className="pmo-card" style={{ borderTopColor: CAT_COLORS[f.category] || '#7b8799' }}>
              <div className="row spread"><b>{f.code}</b><Badge>{f.controls_count} controls</Badge></div>
              <div style={{ fontWeight: 600, fontSize: 13.5, margin: '6px 0' }}>{f.name}</div>
              <div className="small muted">{f.description?.slice(0, 110)}</div>
            </Card>
          ))}</Grid>
        </div>
      )))}
      {tab === 'types' && (!types.data ? <Loading /> : <Card><table className="tbl">
        <thead><tr><th>Project type</th><th>Required</th><th>Recommended</th><th>Methodology</th><th>Ceremonies</th></tr></thead>
        <tbody>{types.data.map((t) => <tr key={t.code}><td><b>{t.name}</b><div className="small muted">{t.description}</div></td>
          <td><div className="tag-list">{t.required.map((x) => <Badge key={x} color="var(--brand)">{x}</Badge>)}</div></td>
          <td><div className="tag-list">{t.recommended.map((x) => <Badge key={x}>{x}</Badge>)}</div></td>
          <td className="small">{t.methodology}</td><td className="small">{t.ceremonies.join(', ')}</td></tr>)}</tbody></table></Card>)}
      <FrameworkDetail id={open} onClose={() => setOpen(null)} />
      <CustomFramework open={up && !!pick.id} onClose={() => setUp(false)} pmoId={pick.id} onDone={() => fws.reload()} />
    </Page>
  )
}
