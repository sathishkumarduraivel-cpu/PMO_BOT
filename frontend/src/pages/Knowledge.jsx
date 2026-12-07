import { useState } from 'react'
import { Search } from 'lucide-react'
import { api } from '../lib/api'
import PmoPicker, { usePmoPick } from '../components/PmoPicker'
import { KnowledgePanel } from '../components/panels'
import { Badge, Card, Empty, Grid, Page } from '../components/ui'

export default function Knowledge() {
  const pick = usePmoPick('sop.view', 'kn')
  const [q, setQ] = useState('')
  const [hits, setHits] = useState(null)
  const search = async () => { if (q.trim()) setHits(await api.get(`/api/knowledge-search?q=${encodeURIComponent(q)}`)) }
  return (
    <Page title="SOP & SOW library" subtitle="Everything the bot reads before it acts: PMO SOPs, project SOWs, contracts, policies and custom compliance."
      actions={<PmoPicker pick={pick} />}>
      <Grid cols={3}>
        <div className="span2">{pick.id ? <KnowledgePanel key={pick.id} pmoId={pick.id} /> : <Empty title="No SOP access" />}</div>
        <Card title="Ask the library">
          <div className="row"><input className="input" placeholder="e.g. escalation path for red projects" value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && search()} /><button className="btn primary" onClick={search}><Search size={15} /></button></div>
          <div style={{ marginTop: 12, maxHeight: 520, overflow: 'auto' }}>
            {hits && !hits.length && <Empty title="No passages found" />}
            {hits?.map((h, i) => (
              <div key={i} className="list-item" style={{ alignItems: 'flex-start' }}>
                <Badge>{h.score}</Badge>
                <div><div style={{ fontWeight: 600, fontSize: 13 }}>{h.title}</div><div className="small muted" style={{ whiteSpace: 'pre-wrap' }}>{h.text.slice(0, 320)}{h.text.length > 320 ? '…' : ''}</div></div>
              </div>
            ))}
          </div>
        </Card>
      </Grid>
    </Page>
  )
}
