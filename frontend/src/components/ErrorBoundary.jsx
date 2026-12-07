import { Component } from 'react'
import { AlertTriangle, RefreshCw } from 'lucide-react'

/** Catches render errors so a page never goes blank; stale JS chunks after a redeploy trigger one reload. */
export default class ErrorBoundary extends Component {
  constructor(props) { super(props); this.state = { error: null } }
  static getDerivedStateFromError(error) { return { error } }
  componentDidCatch(error) {
    const chunk = /Loading chunk|dynamically imported module|Failed to fetch module|Importing a module script failed/i.test(String(error?.message))
    if (chunk && !sessionStorage.getItem('pmo_chunk_reload')) { sessionStorage.setItem('pmo_chunk_reload', '1'); window.location.reload() }
    console.error('[PMO] page error', error)
  }
  componentDidUpdate(prev) { if (prev.resetKey !== this.props.resetKey && this.state.error) this.setState({ error: null }) }
  render() {
    if (!this.state.error) return this.props.children
    return (
      <div className="card" style={{ textAlign: 'center', padding: 40, marginTop: 20 }}>
        <AlertTriangle size={36} color="var(--amber)" />
        <h2 style={{ marginTop: 10 }}>This page hit a problem</h2>
        <div className="muted small" style={{ margin: '8px auto 16px', maxWidth: 520 }}>{String(this.state.error?.message || this.state.error)}</div>
        <button className="btn primary" onClick={() => window.location.reload()}><RefreshCw size={15} />Reload</button>
      </div>
    )
  }
}
