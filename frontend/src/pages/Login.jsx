import { motion } from 'framer-motion'
import { useState } from 'react'
import { ArrowRight, Bot, FileStack, Network, ShieldCheck } from 'lucide-react'
import { useAuth } from '../lib/auth'

const DEMO = [
  ['admin@pmo.local', 'Super admin'], ['epmo@pmo.local', 'EPMO head'], ['vp@pmo.local', 'Executive'],
  ['rm@pmo.local', 'Resource mgr'], ['infra.lead@pmo.local', 'Infra PMO lead'], ['dev.lead@pmo.local', 'Dev PMO lead'],
  ['health.pm@pmo.local', 'Apollo PM'], ['bank.pm@pmo.local', 'Northwind PM'], ['dev@pmo.local', 'Team member'],
  ['auditor@pmo.local', 'Auditor'], ['client@pmo.local', 'Client stakeholder'],
]
const FEATURES = [
  [Network, 'EPMO → sub-PMO hierarchy', 'Account, project and team PMOs with cascading RBAC'],
  [FileStack, 'Your templates, filled', 'Upload any PPT, Word, Excel or PDF and the bot fills it in place'],
  [ShieldCheck, 'Compliance built in', 'HIPAA, OWASP, PCI DSS, SOX, GDPR and your own packs'],
  [Bot, 'Agentic PMO assistant', 'Runs the project by your SOP and SOW, in Teams or here'],
]

export default function Login() {
  const { login } = useAuth()
  const [email, setEmail] = useState('epmo@pmo.local')
  const [password, setPassword] = useState('Demo@123')
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  const submit = async (e) => {
    e?.preventDefault()
    setBusy(true); setErr('')
    try { await login(email, password) } catch (x) { setErr(x.message) } finally { setBusy(false) }
  }
  return (
    <div className="login">
      <div className="login-art">
        {[['#336cff', 420, '-8%', '10%', 0], ['#7b5cff', 360, '40%', '50%', 2], ['#c04cff', 260, '10%', '70%', 4]].map(([c, s, l, t, d], i) => (
          <motion.div key={i} className="blob" style={{ background: c, width: s, height: s, left: l, top: t }}
            animate={{ x: [0, 40, -20, 0], y: [0, -30, 20, 0] }} transition={{ duration: 16, repeat: Infinity, delay: d, ease: 'easeInOut' }} />
        ))}
        <div className="logo" style={{ position: 'relative' }}><div className="logo-mark">P</div><div><b>PMO Command</b><small>Agentic PMO platform</small></div></div>
        <div style={{ position: 'relative', maxWidth: 520 }}>
          <motion.h1 initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} style={{ fontSize: 40, lineHeight: 1.1 }}>
            One PMO brain for every account, project and team.
          </motion.h1>
          <motion.div className="col" style={{ marginTop: 30, gap: 16 }} initial="initial" animate="animate" variants={{ animate: { transition: { staggerChildren: .1, delayChildren: .2 } } }}>
            {FEATURES.map(([Icon, t, s]) => (
              <motion.div key={t} className="row" variants={{ initial: { opacity: 0, x: -16 }, animate: { opacity: 1, x: 0 } }}>
                <div className="kpi-icon" style={{ background: 'rgba(255,255,255,.12)', color: '#fff' }}><Icon size={18} /></div>
                <div><b>{t}</b><div className="small" style={{ color: '#a9b6d3' }}>{s}</div></div>
              </motion.div>
            ))}
          </motion.div>
        </div>
        <div className="small" style={{ color: '#8ea0c4', position: 'relative' }}>Microsoft Teams · Graph · Jira · Power BI ready</div>
      </div>
      <div className="login-form">
        <motion.form onSubmit={submit} className="card" style={{ width: 'min(430px, 100%)', padding: 30 }} initial={{ opacity: 0, y: 24 }} animate={{ opacity: 1, y: 0 }}>
          <h2 style={{ fontSize: 24 }}>Welcome back</h2>
          <div className="muted" style={{ margin: '6px 0 22px' }}>Sign in with your organisation account.</div>
          <div className="col" style={{ gap: 14 }}>
            <label className="field">Email<input className="input" value={email} onChange={(e) => setEmail(e.target.value)} /></label>
            <label className="field">Password<input className="input" type="password" value={password} onChange={(e) => setPassword(e.target.value)} /></label>
            {err && <div className="small" style={{ color: 'var(--red)' }}>{err}</div>}
            <button className="btn primary" disabled={busy} style={{ justifyContent: 'center', padding: 12 }}>{busy ? 'Signing in…' : <>Sign in <ArrowRight size={16} /></>}</button>
          </div>
          <div className="small muted" style={{ margin: '22px 0 8px' }}>Demo personas (password Demo@123) show how RBAC changes the app:</div>
          <div className="tag-list">
            {DEMO.map(([e, l]) => <button type="button" key={e} className={`chip ${email === e ? 'selected' : ''}`} onClick={() => { setEmail(e); setPassword('Demo@123') }}>{l}</button>)}
          </div>
        </motion.form>
      </div>
    </div>
  )
}
