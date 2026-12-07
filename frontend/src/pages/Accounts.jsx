import { useNavigate } from 'react-router-dom'
import { Building2 } from 'lucide-react'
import { api, money } from '../lib/api'
import { Card, Empty, ErrorBox, Grid, Loading, Page, Progress, Rag, useLoad } from '../components/ui'
import { RagDonut } from '../components/charts'

export default function Accounts() {
  const nav = useNavigate()
  const { data, loading, error } = useLoad(() => api.get('/api/dashboards/accounts'))
  return (
    <Page title="Account dashboards" subtitle="One card per client account PMO: delivery health, budget, compliance and people.">
      <ErrorBox error={error} />
      {loading && !data ? <Loading rows={1} /> : !data?.length ? <Empty icon={Building2} title="No account PMOs you can see" /> : (
        <Grid cols={3}>
          {data.map((a) => (
            <Card key={a.id} onClick={() => nav(`/pmos/${a.id}`)} className="pmo-card" style={{ borderTopColor: '#0e7c86' }}>
              <div className="row spread"><div><h2>{a.account || a.name}</h2><div className="small muted">{a.business_unit} · {a.name}</div></div><Building2 color="#0e7c86" /></div>
              <div className="grid g2" style={{ marginTop: 10, alignItems: 'center' }}>
                <RagDonut rag={a.rag} height={150} />
                <dl className="kv" style={{ gridTemplateColumns: '1fr auto' }}>
                  <dt>Health</dt><dd><b>{a.health_index}</b></dd>
                  <dt>Budget</dt><dd>{money(a.budget)}</dd>
                  <dt>People</dt><dd>{a.headcount}</dd>
                  <dt>Compliance</dt><dd><Rag v={a.compliance >= 85 ? 'G' : a.compliance >= 60 ? 'A' : 'R'} word={false} /> {a.compliance}%</dd>
                </dl>
              </div>
              <Progress value={a.compliance} />
            </Card>
          ))}
        </Grid>
      )}
    </Page>
  )
}
