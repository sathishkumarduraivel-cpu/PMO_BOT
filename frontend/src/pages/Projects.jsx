import { useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Plus } from 'lucide-react'
import { api } from '../lib/api'
import { useAuth } from '../lib/auth'
import { ProjectTable } from '../components/DashboardView'
import { Card, ErrorBox, Loading, Page, useLoad } from '../components/ui'

export default function Projects() {
  const nav = useNavigate()
  const { can } = useAuth()
  const { data, loading, error } = useLoad(() => api.get('/api/projects'))
  const [q, setQ] = useState('')
  const [rag, setRag] = useState('')
  const [cat, setCat] = useState('')
  const cats = [...new Set((data || []).map((p) => p.category))]
  const rows = useMemo(() => (data || []).filter((p) => (!q || `${p.name} ${p.code} ${p.pmo} ${p.manager}`.toLowerCase().includes(q.toLowerCase()))
    && (!rag || p.rag === rag) && (!cat || p.category === cat)), [data, q, rag, cat])
  return (
    <Page title="Projects" subtitle="Every project you can see, across all PMOs."
      actions={can('project.create') && <button className="btn primary" onClick={() => nav('/projects/new')}><Plus size={15} />New project</button>}>
      <ErrorBox error={error} />
      <Card>
        <div className="row wrap" style={{ marginBottom: 14 }}>
          <input className="input" style={{ maxWidth: 320 }} placeholder="Filter by name, code, PMO, manager" value={q} onChange={(e) => setQ(e.target.value)} />
          {['', 'G', 'A', 'R'].map((r) => <button key={r} className={`chip ${rag === r ? 'selected' : ''}`} onClick={() => setRag(r)}>{r ? { G: 'Green', A: 'Amber', R: 'Red' }[r] : 'All RAG'}</button>)}
          <select className="input" style={{ width: 'auto' }} value={cat} onChange={(e) => setCat(e.target.value)}><option value="">All types</option>{cats.map((c) => <option key={c}>{c}</option>)}</select>
        </div>
        {loading && !data ? <Loading rows={1} /> : <ProjectTable projects={rows} finance={rows.some((p) => p.budget != null)} />}
      </Card>
    </Page>
  )
}
