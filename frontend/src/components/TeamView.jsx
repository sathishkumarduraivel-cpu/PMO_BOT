import { Users } from 'lucide-react'
import { fmtDate } from '../lib/api'
import { Badge, Card, Empty, Grid, Kpi, Progress } from './ui'

export function ResourceTable({ rows, showProjects = true }) {
  if (!rows?.length) return <Empty icon={Users} title="No people here yet" />
  return (
    <div className="tbl-wrap">
      <table className="tbl">
        <thead><tr><th>Name</th><th>Role</th><th>Skills</th><th style={{ width: 160 }}>Allocation</th>{showProjects && <th>Assignments</th>}<th>Roll-off</th></tr></thead>
        <tbody>{rows.map((r) => (
          <tr key={r.id}>
            <td><b>{r.name}</b><div className="small muted">{r.location} · {r.employment_type?.toLowerCase()}</div></td>
            <td className="small">{r.role}<div className="muted">{r.grade}</div></td>
            <td><div className="tag-list">{r.skills.slice(0, 4).map((s) => <Badge key={s}>{s}</Badge>)}</div></td>
            <td><div className="row" style={{ gap: 8 }}><div style={{ flex: 1 }}><Progress value={r.allocated} tone={r.over_allocated ? 'bad' : r.on_bench ? 'warn' : 'good'} /></div><span className="small">{r.allocated}%</span></div>
              {r.on_bench && <span className="small" style={{ color: '#b07a00', fontWeight: 700 }}>On bench</span>}{r.over_allocated && <span className="small" style={{ color: 'var(--red)', fontWeight: 700 }}>Over-allocated</span>}</td>
            {showProjects && <td className="small">{r.assignments.map((a) => <div key={a.project_id}>{a.project} · {a.percent}%</div>)}</td>}
            <td className="small">{fmtDate(r.rolloff_date)}</td>
          </tr>
        ))}</tbody>
      </table>
    </div>
  )
}

export default function TeamView({ data }) {
  return (
    <>
      <Grid cols={4} style={{ marginBottom: 16 }}>
        <Kpi icon={Users} label="Headcount" value={data.headcount} />
        <Kpi label="Avg utilisation" value={data.avg_utilization} format={(v) => `${v.toFixed(0)}%`} />
        <Kpi label="Over-allocated" value={data.over_allocated.length} tone={data.over_allocated.length ? 'var(--red)' : undefined} />
        <Kpi label="Rolling off in 30 days" value={data.rolling_off_30d.length} tone={data.rolling_off_30d.length ? '#b07a00' : undefined} />
      </Grid>
      <Card title="Team"><ResourceTable rows={data.members} /></Card>
    </>
  )
}
