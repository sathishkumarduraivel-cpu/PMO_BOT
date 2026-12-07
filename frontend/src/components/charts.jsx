import { Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { money } from '../lib/api'

export const RAG_COLORS = { G: '#22a06b', A: '#f2a900', R: '#e5484d' }
const axis = { fontSize: 11, fill: '#7b8799' }
const tip = { contentStyle: { borderRadius: 12, border: '1px solid #e4e8f0', fontSize: 12, boxShadow: '0 8px 24px rgba(16,24,40,.08)' } }

export function RagDonut({ rag, height = 190 }) {
  const data = ['G', 'A', 'R'].map((k) => ({ name: { G: 'Green', A: 'Amber', R: 'Red' }[k], key: k, value: rag?.[k] || 0 }))
  const total = data.reduce((s, d) => s + d.value, 0)
  return (
    <div style={{ position: 'relative', height }}>
      <ResponsiveContainer>
        <PieChart>
          <Pie data={data} dataKey="value" innerRadius="62%" outerRadius="90%" paddingAngle={3} stroke="none" animationDuration={900}>
            {data.map((d) => <Cell key={d.key} fill={RAG_COLORS[d.key]} />)}
          </Pie>
          <Tooltip {...tip} />
        </PieChart>
      </ResponsiveContainer>
      <div style={{ position: 'absolute', inset: 0, display: 'grid', placeItems: 'center', pointerEvents: 'none', textAlign: 'center' }}>
        <div><div style={{ fontSize: 28, fontWeight: 800 }}>{total}</div><div className="small muted">projects</div></div>
      </div>
    </div>
  )
}

export function BudgetBars({ rows, height = 240 }) {
  return (
    <ResponsiveContainer height={height}>
      <BarChart data={rows} margin={{ left: 0, right: 8, top: 8 }}>
        <CartesianGrid vertical={false} stroke="#eef1f6" />
        <XAxis dataKey="name" tick={axis} interval={0} tickFormatter={(v) => (v.length > 14 ? v.slice(0, 13) + '…' : v)} />
        <YAxis tick={axis} tickFormatter={money} width={58} />
        <Tooltip {...tip} formatter={(v) => money(v)} />
        <Legend wrapperStyle={{ fontSize: 12 }} />
        <Bar dataKey="budget" name="Budget" fill="#336cff" radius={[6, 6, 0, 0]} />
        <Bar dataKey="spend" name="Actual" fill="#7b5cff" radius={[6, 6, 0, 0]} />
        <Bar dataKey="forecast" name="Forecast" fill="#c9d4ff" radius={[6, 6, 0, 0]} />
      </BarChart>
    </ResponsiveContainer>
  )
}

export function Velocity({ rows, height = 220 }) {
  return (
    <ResponsiveContainer height={height}>
      <BarChart data={rows} margin={{ left: -18, right: 8, top: 8 }}>
        <CartesianGrid vertical={false} stroke="#eef1f6" />
        <XAxis dataKey="sprint" tick={axis} tickFormatter={(v) => v.replace('Sprint ', 'S')} />
        <YAxis tick={axis} />
        <Tooltip {...tip} />
        <Legend wrapperStyle={{ fontSize: 12 }} />
        <Bar dataKey="committed" name="Committed" fill="#c9d4ff" radius={[6, 6, 0, 0]} />
        <Bar dataKey="completed" name="Completed" fill="#336cff" radius={[6, 6, 0, 0]} />
      </BarChart>
    </ResponsiveContainer>
  )
}

export function Burndown({ sprint, height = 200 }) {
  if (!sprint?.burndown) return null
  const n = sprint.burndown.length
  const data = sprint.burndown.map((v, i) => ({ day: `D${i + 1}`, remaining: v, ideal: Math.round(sprint.committed * (1 - i / Math.max(1, n - 1))) }))
  return (
    <ResponsiveContainer height={height}>
      <AreaChart data={data} margin={{ left: -18, right: 8, top: 8 }}>
        <defs><linearGradient id="bd" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#7b5cff" stopOpacity={.35} /><stop offset="1" stopColor="#7b5cff" stopOpacity={0} /></linearGradient></defs>
        <CartesianGrid vertical={false} stroke="#eef1f6" />
        <XAxis dataKey="day" tick={axis} /><YAxis tick={axis} />
        <Tooltip {...tip} />
        <Area dataKey="remaining" name="Remaining" stroke="#7b5cff" strokeWidth={2.5} fill="url(#bd)" />
        <Line dataKey="ideal" name="Ideal" stroke="#a5b0c2" strokeDasharray="5 5" dot={false} />
      </AreaChart>
    </ResponsiveContainer>
  )
}

export function SimpleBars({ rows, x, y, color = '#336cff', height = 200, format }) {
  return (
    <ResponsiveContainer height={height}>
      <BarChart data={rows} layout="vertical" margin={{ left: 10, right: 16 }}>
        <XAxis type="number" tick={axis} tickFormatter={format} hide />
        <YAxis type="category" dataKey={x} tick={axis} width={120} />
        <Tooltip {...tip} formatter={format} />
        <Bar dataKey={y} fill={color} radius={[0, 6, 6, 0]} barSize={14} />
      </BarChart>
    </ResponsiveContainer>
  )
}

export function Trend({ rows, keys, height = 180 }) {
  return (
    <ResponsiveContainer height={height}>
      <LineChart data={rows} margin={{ left: -18, right: 8, top: 8 }}>
        <CartesianGrid vertical={false} stroke="#eef1f6" />
        <XAxis dataKey="x" tick={axis} /><YAxis tick={axis} />
        <Tooltip {...tip} />
        {keys.map((k, i) => <Line key={k} dataKey={k} stroke={['#336cff', '#e5484d', '#22a06b'][i]} strokeWidth={2} dot={false} />)}
      </LineChart>
    </ResponsiveContainer>
  )
}

/** Probability × impact matrix for RAID risks. */
export function RiskMatrix({ items }) {
  const cell = (p, i) => items.filter((r) => r.kind === 'RISK' && r.status !== 'CLOSED' && r.probability === p && r.impact === i).length
  const color = (p, i) => { const s = p * i; return s >= 15 ? '#e5484d' : s >= 8 ? '#f2a900' : '#22a06b' }
  return (
    <div className="raid-grid">
      {[5, 4, 3, 2, 1].map((p) => [
        <div key={'a' + p} className="ax">P{p}</div>,
        ...[1, 2, 3, 4, 5].map((i) => { const n = cell(p, i); return <div key={p + '-' + i} style={{ background: color(p, i), opacity: n ? 1 : .18 }}>{n || ''}</div> }),
      ])}
      <div className="ax" />{[1, 2, 3, 4, 5].map((i) => <div key={'i' + i} className="ax">I{i}</div>)}
    </div>
  )
}
