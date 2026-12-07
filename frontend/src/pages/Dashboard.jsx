import { RefreshCw } from 'lucide-react'
import { api } from '../lib/api'
import DashboardView from '../components/DashboardView'
import { ErrorBox, Loading, Page, useLoad } from '../components/ui'

export default function Dashboard() {
  const { data, loading, error, reload } = useLoad(() => api.get('/api/dashboards/epmo'))
  return (
    <Page title={data && data.pmo.pmo_type !== 'EPMO' ? 'My portfolio' : 'Enterprise dashboard'} subtitle="Every account, PMO and project in one view, scoped to what your role can see."
      actions={<button className="btn" onClick={reload}><RefreshCw size={15} />Refresh</button>}>
      <ErrorBox error={error} />
      {loading && !data ? <Loading /> : data && <DashboardView data={data} />}
    </Page>
  )
}
