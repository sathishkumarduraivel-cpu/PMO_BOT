import { AnimatePresence, motion } from 'framer-motion'
import { useEffect, useMemo, useState } from 'react'
import { NavLink, useLocation, useNavigate } from 'react-router-dom'
import {
  BookOpen, Briefcase, Building2, CalendarClock, FileStack, FolderKanban, LayoutDashboard, LogOut, Network,
  Plus, Search, ShieldCheck, Settings2, Users,
} from 'lucide-react'
import { api } from '../lib/api'
import { useAuth } from '../lib/auth'
import Bot from './Bot'

const NAV = [
  { section: 'Portfolio' },
  { to: '/', label: 'EPMO dashboard', icon: LayoutDashboard },
  { to: '/hierarchy', label: 'PMO hierarchy', icon: Network },
  { to: '/accounts', label: 'Accounts', icon: Building2 },
  { to: '/projects', label: 'Projects', icon: FolderKanban },
  { section: 'Operations' },
  { to: '/resources', label: 'Resources & RRF', icon: Users, perm: 'resource.view' },
  { to: '/meetings', label: 'Meetings', icon: CalendarClock, perm: 'meeting.view' },
  { section: 'Governance' },
  { to: '/templates', label: 'Template studio', icon: FileStack, perm: 'template.view' },
  { to: '/knowledge', label: 'SOP & SOW', icon: BookOpen, perm: 'sop.view' },
  { to: '/compliance', label: 'Compliance', icon: ShieldCheck },
  { section: 'Admin', perm: 'user.manage' },
  { to: '/admin', label: 'Admin & integrations', icon: Settings2, perm: 'user.manage', alt: 'audit.view' },
]

function Palette({ open, onClose }) {
  const nav = useNavigate()
  const [q, setQ] = useState('')
  const [data, setData] = useState({ pmos: [], projects: [] })
  const [sel, setSel] = useState(0)
  useEffect(() => {
    if (!open) return
    setQ(''); setSel(0)
    Promise.all([api.get('/api/pmos'), api.get('/api/projects')]).then(([pmos, projects]) => setData({ pmos, projects })).catch(() => {})
  }, [open])
  const items = useMemo(() => {
    const s = q.toLowerCase()
    const all = [
      ...data.projects.map((p) => ({ label: `${p.code} · ${p.name}`, sub: p.pmo, to: `/projects/${p.id}`, icon: FolderKanban })),
      ...data.pmos.map((p) => ({ label: p.name, sub: p.pmo_type, to: `/pmos/${p.id}`, icon: Network })),
      ...NAV.filter((n) => n.to).map((n) => ({ label: n.label, sub: 'Page', to: n.to, icon: n.icon })),
    ]
    return all.filter((i) => !s || (i.label + i.sub).toLowerCase().includes(s)).slice(0, 12)
  }, [q, data])
  const go = (i) => { if (i) { nav(i.to); onClose() } }
  return (
    <AnimatePresence>
      {open && (
        <motion.div className="palette" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onMouseDown={onClose}>
          <motion.div className="palette-box" initial={{ y: -16, scale: .98 }} animate={{ y: 0, scale: 1 }} exit={{ y: -10, opacity: 0 }} onMouseDown={(e) => e.stopPropagation()}>
            <input autoFocus className="input" placeholder="Jump to a project, PMO or page…" value={q}
              onChange={(e) => { setQ(e.target.value); setSel(0) }}
              onKeyDown={(e) => {
                if (e.key === 'ArrowDown') { e.preventDefault(); setSel((s) => Math.min(items.length - 1, s + 1)) }
                if (e.key === 'ArrowUp') { e.preventDefault(); setSel((s) => Math.max(0, s - 1)) }
                if (e.key === 'Enter') go(items[sel])
                if (e.key === 'Escape') onClose()
              }} />
            <div className="res">
              {items.map((i, n) => (
                <div key={i.to + n} className={n === sel ? 'on' : ''} onMouseEnter={() => setSel(n)} onClick={() => go(i)}>
                  <i.icon size={16} color="var(--brand)" /><span style={{ flex: 1 }}>{i.label}</span><span className="small muted">{i.sub}</span>
                </div>
              ))}
              {!items.length && <div className="muted">No matches</div>}
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  )
}

export default function Layout({ children }) {
  const { me, logout, can, refresh } = useAuth()
  const loc = useLocation()
  const nav = useNavigate()
  const [menu, setMenu] = useState(false)
  const [palette, setPalette] = useState(false)

  useEffect(() => {
    const k = (e) => { if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); setPalette(true) } }
    window.addEventListener('keydown', k)
    return () => window.removeEventListener('keydown', k)
  }, [])
  useEffect(() => setMenu(false), [loc.pathname])

  const visible = NAV.filter((n) => !n.perm || can(n.perm) || (n.alt && can(n.alt)))
  const active = (to) => (to === '/' ? loc.pathname === '/' : loc.pathname.startsWith(to))
  const initials = me.full_name.split(' ').map((w) => w[0]).join('').slice(0, 2)
  const setLang = async (l) => { await api.patch('/api/me', { preferred_language: l }); refresh() }

  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="logo"><div className="logo-mark">P</div><div><b>PMO Command</b><small>Agentic PMO platform</small></div></div>
        {visible.map((n, i) => n.section
          ? <div key={i} className="nav-section">{n.section}</div>
          : (
            <NavLink key={n.to} to={n.to} className={`nav-link ${active(n.to) ? 'active' : ''}`}>
              {active(n.to) && <motion.div layoutId="nav-pill" className="pill" transition={{ type: 'spring', stiffness: 420, damping: 36 }} />}
              <n.icon size={17} /><span>{n.label}</span>
            </NavLink>
          ))}
        <div className="sidebar-foot">
          <div style={{ color: '#fff', fontWeight: 600 }}>{me.full_name}</div>
          <div style={{ color: '#8ea0c4' }}>{me.global_role.replaceAll('_', ' ').toLowerCase()}</div>
          {me.memberships?.length > 0 && <div style={{ marginTop: 6, color: '#8ea0c4' }}>{me.memberships.length} PMO role{me.memberships.length > 1 ? 's' : ''}</div>}
        </div>
      </aside>
      <div className="main">
        <header className="topbar">
          <div className="search" onClick={() => setPalette(true)}><Search size={16} /> Search projects, PMOs, pages… <span className="code" style={{ marginLeft: 'auto' }}>Ctrl K</span></div>
          <div className="spacer" />
          {can('project.create') && <button className="btn primary sm" onClick={() => nav('/projects/new')}><Plus size={15} />New project</button>}
          <select className="input lang" value={me.preferred_language || 'en'} onChange={(e) => setLang(e.target.value)} title="Bot reply language">
            <option value="en">English</option><option value="ta">தமிழ்</option><option value="hi">हिन्दी</option>
          </select>
          <div style={{ position: 'relative' }}>
            <button className="avatar" style={{ border: 0, cursor: 'pointer' }} onClick={() => setMenu((m) => !m)}>{initials}</button>
            <AnimatePresence>
              {menu && (
                <motion.div className="menu" initial={{ opacity: 0, y: -6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -6 }}>
                  <div style={{ padding: '8px 10px' }}><b>{me.full_name}</b><div className="small muted">{me.email}</div></div>
                  {me.memberships?.map((m) => (
                    <div key={m.pmo_id} className="item" onClick={() => nav(`/pmos/${m.pmo_id}`)}><Briefcase size={14} />{m.pmo}<span className="small muted" style={{ marginLeft: 'auto' }}>{m.role}</span></div>
                  ))}
                  <div className="item" onClick={logout}><LogOut size={14} />Sign out</div>
                </motion.div>
              )}
            </AnimatePresence>
          </div>
        </header>
        <main className="content">{children}</main>
      </div>
      <Palette open={palette} onClose={() => setPalette(false)} />
      {can('bot.use') && <Bot />}
    </div>
  )
}
