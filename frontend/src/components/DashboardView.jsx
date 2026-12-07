import { motion } from 'framer-motion'
import { useNavigate } from 'react-router-dom'
import { AlertTriangle, Banknote, CalendarClock, Gauge, GitPullRequest, ShieldCheck, Target, TrendingUp } from 'lucide-react'
import { fmtDate, fmtDateTime, money, PMO_COLORS } from '../lib/api'
import { Badge, Card, Empty, Grid, Kpi, Progress, Rag } from './ui'
import { BudgetBars, Burndown, RagDonut, SimpleBars, Velocity } from './charts'

const catName = (c) => (c || 'GENERAL').replaceAll('_', ' ').toLowerCase().replace(/^\w/, (m) => m.toUpperCase())

export function ProjectTable({ projects, finance = true, compact }) {
  const nav = useNavigate()
  if (!projects?.length) return <Empty title="No projects yet">Create one with the New project button.</Empty>
  return (
    <div className="tbl-wrap">
      <table className="tbl">
        <thead><tr><th>Project</th><th>PMO</th><th>Type</th><th>Phase</th><th>RAG</th><th style={{ width: 140 }}>Progress</th>{finance && <th>Budget</th>}{finance && !compact && <th>Burn</th>}<th>End</th></tr></thead>
        <tbody>
          {projects.map((p) => (
            <tr key={p.id} className="click" onClick={() => nav(`/projects/${p.id}`)}>
              <td><b>{p.name}</b><div className="small muted">{p.code} · {p.manager || '—'}</div></td>
              <td className="small">{p.pmo}</td>
              <td><Badge>{catName(p.category)}</Badge></td>
              <td className="small">{p.phase}</td>
              <td><Rag v={p.rag} /></td>
              <td><div className="row" style={{ gap: 8 }}><div style={{ flex: 1 }}><Progress value={p.percent_complete} /></div><span className="small">{Math.round(p.percent_complete)}%</span></div></td>
              {finance && <td>{money(p.budget)}</td>}
              {finance && !compact && <td style={{ color: p.burn_rate > 100 ? 'var(--red)' : undefined }}>{p.burn_rate ?? '—'}%</td>}
              <td className="small">{fmtDate(p.end_date)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function RiskList({ risks }) {
  const nav = useNavigate()
  if (!risks?.length) return <Empty title="No open risks or issues" />
  return risks.map((r) => (
    <div key={r.id} className="list-item" style={{ cursor: 'pointer' }} onClick={() => nav(`/projects/${r.project_id}?tab=raid`)}>
      <div className="kpi-icon" style={{ background: r.severity === 'HIGH' || r.severity === 'CRITICAL' ? '#fdeaea' : '#fff4d6', color: r.severity === 'HIGH' || r.severity === 'CRITICAL' ? 'var(--red)' : '#b07a00' }}><AlertTriangle size={16} /></div>
      <div style={{ flex: 1, minWidth: 0 }}>
        <div style={{ fontWeight: 600, fontSize: 13.5 }}>{r.title}</div>
        <div className="small muted">{r.project} · {r.kind} · owner {r.owner || '—'}</div>
      </div>
      <Badge>{r.score}</Badge>
    </div>
  ))
}

export function ComplianceHeat({ comp }) {
  const nav = useNavigate()
  if (!comp?.rows?.length) return <Empty title="No compliance packs applied" />
  const fws = comp.frameworks
  const bg = (v) => v == null ? 'transparent' : v >= 85 ? '#d7f3e5' : v >= 60 ? '#fff1c7' : '#fddcdc'
  const fg = (v) => v == null ? '' : v >= 85 ? '#137a4b' : v >= 60 ? '#8a6100' : '#b3261e'
  return (
    <div className="tbl-wrap">
      <table className="tbl heat matrix">
        <thead><tr><th style={{ writingMode: 'initial', transform: 'none', height: 'auto' }}>Project</th>{fws.map((f) => <th key={f}>{f}</th>)}<th>Score</th></tr></thead>
        <tbody>
          {comp.rows.map((r) => (
            <tr key={r.project_id} className="click" onClick={() => nav(`/projects/${r.project_id}?tab=compliance`)}>
              <td style={{ textAlign: 'left', fontWeight: 600 }}>{r.project}</td>
              {fws.map((f) => <td key={f} style={{ background: bg(r.cells[f]), color: fg(r.cells[f]) }}>{r.cells[f] != null ? Math.round(r.cells[f]) : ''}</td>)}
              <td><Rag v={r.rag} word={false} /> {Math.round(r.score)}%</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export default function DashboardView({ data, hero = true }) {
  const nav = useNavigate()
  const s = data.summary
  const fin = data.finance_visible
  const budgetRows = data.children?.length
    ? data.children.map((c) => ({ name: c.name.replace(' PMO', ''), budget: c.budget, spend: c.budget * c.burn_rate / 100, forecast: null }))
    : data.projects.map((p) => ({ name: p.code, budget: p.budget, spend: p.actual_spend, forecast: p.forecast_spend }))
  return (
    <>
      {hero && (
        <motion.div className="hero" initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} style={{ marginBottom: 18 }}>
          <div className="row spread wrap" style={{ alignItems: 'flex-end' }}>
            <div>
              <div className="small" style={{ opacity: .8, textTransform: 'uppercase', letterSpacing: '.1em' }}>{data.pmo.pmo_type} · {data.pmo.account_name || 'Portfolio view'}</div>
              <h1 style={{ marginTop: 6 }}>{data.pmo.name}</h1>
              <div style={{ opacity: .85, marginTop: 6 }}>{s.project_count} projects · {s.rag.R} red, {s.rag.A} amber · average completion {s.avg_completion}%</div>
            </div>
            <div className="row wrap">
              <div className="stat"><span>Health index</span><b>{s.health_index}</b></div>
              {fin && <div className="stat"><span>Budget</span><b>{money(s.budget)}</b></div>}
              <div className="stat"><span>Compliance</span><b>{data.compliance?.avg_score ?? '—'}%</b></div>
            </div>
          </div>
        </motion.div>
      )}
      <Grid cols={4} style={{ marginBottom: 16 }}>
        <Kpi icon={Target} label="Active projects" value={s.project_count} sub={`${s.rag.G} green · ${s.rag.A} amber · ${s.rag.R} red`} />
        {fin ? <Kpi icon={Banknote} label="Spend to date" value={s.actual_spend} format={money} sub={`Burn ${s.burn_rate}% · variance ${money(s.variance)}`} tone={s.variance < 0 ? 'var(--red)' : undefined} />
          : <Kpi icon={Gauge} label="Avg completion" value={s.avg_completion} format={(v) => `${v.toFixed(0)}%`} />}
        {fin ? <Kpi icon={TrendingUp} label="Benefit realised" value={s.benefit_realization} format={(v) => `${v.toFixed(1)}%`} sub={`${money(s.realized_benefit)} of ${money(s.expected_benefit)}`} />
          : <Kpi icon={GitPullRequest} label="Say / do" value={data.delivery?.say_do || 0} format={(v) => `${v.toFixed(0)}%`} />}
        <Kpi icon={ShieldCheck} label="Compliance score" value={data.compliance?.avg_score || 0} format={(v) => `${v.toFixed(1)}%`} sub={`${data.compliance?.non_compliant_projects || 0} projects below 60%`} tone={data.compliance?.avg_score < 60 ? 'var(--red)' : undefined} />
      </Grid>

      <Grid cols={3} style={{ marginBottom: 16 }}>
        <Card title="Portfolio RAG"><RagDonut rag={s.rag} /></Card>
        {fin ? <Card title={data.children?.length ? 'Budget by sub-PMO' : 'Budget by project'} className="span2"><BudgetBars rows={budgetRows} /></Card>
          : <Card title="Velocity" className="span2"><Velocity rows={data.delivery?.velocity || []} /></Card>}
      </Grid>

      {data.children?.length > 0 && (
        <Grid cols={Math.min(4, data.children.length)} style={{ marginBottom: 16 }}>
          {data.children.map((c) => (
            <Card key={c.id} className="pmo-card" style={{ borderTopColor: PMO_COLORS[c.pmo_type] }} onClick={() => nav(`/pmos/${c.id}`)}>
              <div className="row spread"><span className="node-type" style={{ background: PMO_COLORS[c.pmo_type] }}>{c.pmo_type}</span><span className="small muted">{c.projects} projects</span></div>
              <h3 style={{ margin: '10px 0 4px' }}>{c.name}</h3>
              <div className="small muted">{c.account || 'Internal'}</div>
              <div className="row" style={{ margin: '12px 0 8px', gap: 6 }}>{['G', 'A', 'R'].map((k) => c.rag[k] > 0 && <Rag key={k} v={k} word={false} />)}<span className="small" style={{ marginLeft: 'auto' }}>Health <b>{c.health_index}</b></span></div>
              <Progress value={c.health_index} />
            </Card>
          ))}
        </Grid>
      )}

      <Grid cols={3} style={{ marginBottom: 16 }}>
        <Card title="Top risks & issues" className="span2"><div style={{ maxHeight: 340, overflow: 'auto' }}><RiskList risks={data.top_risks} /></div></Card>
        <Card title="Next 45 days">
          <div className="timeline" style={{ maxHeight: 340, overflow: 'auto' }}>
            {data.upcoming_milestones.map((m) => (
              <div key={m.id} className={`t ${m.slip_days > 0 ? 'late' : ''}`}>
                <div style={{ fontWeight: 600, fontSize: 13.5 }}>{m.name}</div>
                <div className="small muted">{m.project} · {fmtDate(m.forecast_date)}{m.slip_days > 0 && <span style={{ color: 'var(--red)' }}> · +{m.slip_days}d</span>}</div>
              </div>
            ))}
            {!data.upcoming_milestones.length && <div className="muted small">Nothing due.</div>}
          </div>
        </Card>
      </Grid>

      <Grid cols={3} style={{ marginBottom: 16 }}>
        <Card title="Delivery velocity"><Velocity rows={data.delivery?.velocity || []} height={200} /><div className="row small muted spread"><span>Say/do {data.delivery?.say_do}%</span><span>Open defects {data.delivery?.open_defects}</span><span>MTTR {data.delivery?.mttr_days}d</span></div></Card>
        <Card title={`Current sprint · ${data.delivery?.current_sprint?.name || '—'}`}><Burndown sprint={data.delivery?.current_sprint} /></Card>
        <Card title="Projects by type"><SimpleBars rows={data.by_category.map((c) => ({ ...c, category: catName(c.category) }))} x="category" y="count" color="#7b5cff" /></Card>
      </Grid>

      <Grid cols={3} style={{ marginBottom: 16 }}>
        <Card title="Compliance heatmap" className="span2"><ComplianceHeat comp={data.compliance} /></Card>
        <div className="col">
          <Card title="CAB changes">
            {data.changes.length ? data.changes.map((c) => (
              <div key={c.key} className="list-item"><GitPullRequest size={16} color="var(--brand)" /><div style={{ flex: 1 }}><div style={{ fontWeight: 600, fontSize: 13 }}>{c.key} · {c.title}</div><div className="small muted">{c.project} · {c.risk} risk</div></div><Badge>{c.cab_status}</Badge></div>
            )) : <div className="muted small">No pending changes.</div>}
          </Card>
          <Card title="Upcoming meetings">
            {data.meetings.length ? data.meetings.map((m) => (
              <div key={m.id} className="list-item"><CalendarClock size={16} color="var(--brand-2)" /><div style={{ flex: 1 }}><div style={{ fontWeight: 600, fontSize: 13 }}>{m.title}</div><div className="small muted">{fmtDateTime(m.start)}</div></div><Badge>{m.type}</Badge></div>
            )) : <div className="muted small">Nothing scheduled.</div>}
          </Card>
        </div>
      </Grid>

      <Card title="All projects"><ProjectTable projects={data.projects} finance={fin} /></Card>
    </>
  )
}
