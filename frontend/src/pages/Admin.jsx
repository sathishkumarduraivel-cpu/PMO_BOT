import { Fragment, useState } from 'react'
import { Activity, Boxes, MessageSquare, Plug, Plus, Save, ShieldCheck, Users, Workflow } from 'lucide-react'
import { ConnectorsTab, ItsmTab, TeamsTab } from '../components/Integrations'
import { api, fmtDateTime } from '../lib/api'
import { useAuth } from '../lib/auth'
import { Badge, Card, Empty, Grid, Loading, Modal, Page, Tabs, useLoad, useToast } from '../components/ui'

function UsersTab() {
  const toast = useToast()
  const { data, reload } = useLoad(() => api.get('/api/admin/users'))
  const roles = useLoad(() => api.get('/api/catalog/roles'))
  const [open, setOpen] = useState(false)
  const [f, setF] = useState({ email: '', full_name: '', global_role: 'EMPLOYEE', password: 'Welcome@123' })
  const globalRoles = roles.data?.filter((r) => r.scope === 'GLOBAL') || []
  const patch = async (u, b) => { try { await api.patch(`/api/admin/users/${u.id}`, b); reload() } catch (e) { toast(e.message, 'error') } }
  const create = async () => { try { await api.post('/api/admin/users', f); toast('User created'); setOpen(false); reload() } catch (e) { toast(e.message, 'error') } }
  if (!data) return <Loading rows={1} />
  return (
    <Card title="Users" action={<button className="btn primary sm" onClick={() => setOpen(true)}><Plus size={14} />Add user</button>}>
      <table className="tbl"><thead><tr><th>Name</th><th>Global role</th><th>PMO roles (cascade down the tree)</th><th>Active</th></tr></thead>
        <tbody>{data.map((u) => (
          <tr key={u.id}>
            <td><b>{u.full_name}</b><div className="small muted">{u.email}</div></td>
            <td><select className="input" style={{ padding: '5px 8px', fontSize: 13 }} value={u.global_role} onChange={(e) => patch(u, { global_role: e.target.value })}>{globalRoles.map((r) => <option key={r.name} value={r.name}>{r.label}</option>)}</select></td>
            <td><div className="tag-list">{u.memberships.map((m) => <Badge key={m.pmo_id}>{m.pmo}: {m.role.replaceAll('_', ' ').toLowerCase()}</Badge>)}</div></td>
            <td><input type="checkbox" checked={u.is_active} onChange={(e) => patch(u, { is_active: e.target.checked })} /></td>
          </tr>
        ))}</tbody></table>
      <Modal open={open} onClose={() => setOpen(false)} title="Add user" footer={<><button className="btn" onClick={() => setOpen(false)}>Cancel</button><button className="btn primary" onClick={create}>Create</button></>}>
        <div className="form-grid">
          <label className="field">Full name<input className="input" value={f.full_name} onChange={(e) => setF({ ...f, full_name: e.target.value })} /></label>
          <label className="field">Email<input className="input" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} /></label>
          <label className="field">Global role<select className="input" value={f.global_role} onChange={(e) => setF({ ...f, global_role: e.target.value })}>{globalRoles.map((r) => <option key={r.name} value={r.name}>{r.label}</option>)}</select></label>
          <label className="field">Temporary password<input className="input" value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} /></label>
          <div className="full small muted">Give PMO-level roles from the PMO's Members tab. With Entra ID SSO, users are created on first sign-in.</div>
        </div>
      </Modal>
    </Card>
  )
}

function RbacTab() {
  const toast = useToast()
  const { can } = useAuth()
  const { data, reload } = useLoad(() => api.get('/api/admin/roles'))
  const [edits, setEdits] = useState({})
  if (!data) return <Loading rows={1} />
  const editable = can('rbac.manage')
  const perms = Object.keys(data.permissions)
  const groups = perms.reduce((g, p) => { (g[p.split('.')[0]] ||= []).push(p); return g }, {})
  const has = (r, p) => (edits[r.name] || r.permissions).includes(p)
  const flip = (r, p) => { const cur = edits[r.name] || r.permissions; setEdits({ ...edits, [r.name]: cur.includes(p) ? cur.filter((x) => x !== p) : [...cur, p] }) }
  const save = async () => {
    try {
      for (const [name, permissions] of Object.entries(edits)) { const r = data.roles.find((x) => x.name === name); await api.put('/api/admin/roles', { ...r, permissions }) }
      toast('Role matrix saved'); setEdits({}); reload()
    } catch (e) { toast(e.message, 'error') }
  }
  return (
    <Card title="Role × permission matrix" action={editable && <button className="btn primary sm" disabled={!Object.keys(edits).length} onClick={save}><Save size={14} />Save changes</button>}>
      <div className="small muted" style={{ marginBottom: 10 }}>Global roles apply everywhere; PMO roles apply in the PMO where they are granted and every sub-PMO beneath it.</div>
      <div className="tbl-wrap" style={{ maxHeight: 640 }}>
        <table className="tbl matrix">
          <thead><tr><th style={{ writingMode: 'initial', transform: 'none', height: 'auto' }}>Permission</th>{data.roles.map((r) => <th key={r.name}>{r.label}<br /><span style={{ fontWeight: 400 }}>{r.scope}</span></th>)}</tr></thead>
          <tbody>{Object.entries(groups).map(([g, ps]) => (
            <Fragment key={g}>
              <tr><td colSpan={data.roles.length + 1} style={{ background: 'var(--surface-2)', fontWeight: 800, textTransform: 'uppercase', fontSize: 11, letterSpacing: '.06em' }}>{g}</td></tr>
              {ps.map((p) => (
                <tr key={p}><td><span className="code">{p}</span><div className="small muted">{data.permissions[p]}</div></td>
                  {data.roles.map((r) => <td key={r.name} style={{ textAlign: 'center' }}><input type="checkbox" disabled={!editable} checked={has(r, p)} onChange={() => flip(r, p)} style={{ accentColor: 'var(--brand)' }} /></td>)}</tr>
              ))}
            </Fragment>
          ))}</tbody>
        </table>
      </div>
    </Card>
  )
}

function AuditTab() {
  const { data } = useLoad(() => api.get('/api/admin/audit'))
  if (!data) return <Loading rows={1} />
  return (
    <Card title="Audit log"><div className="tbl-wrap"><table className="tbl"><thead><tr><th>When</th><th>Who</th><th>Action</th><th>Entity</th><th>Detail</th></tr></thead>
      <tbody>{data.map((a, i) => <tr key={i}><td className="small">{fmtDateTime(a.at)}</td><td className="small">{a.user}</td><td><span className="code">{a.action}</span></td><td className="small">{a.entity} {a.entity_id ?? ''}</td><td className="small muted">{JSON.stringify(a.detail).slice(0, 140)}</td></tr>)}</tbody></table></div></Card>
  )
}

function IntegrationsTab() {
  const { data } = useLoad(() => api.get('/api/admin/integrations'))
  if (!data) return <Loading rows={1} />
  const items = [
    ['Claude (agent LLM)', data.llm.enabled ? `on · ${data.llm.model}` : 'off: rule-based fallback', data.llm.enabled],
    ['Microsoft Graph (Teams, Outlook, calendars)', data.graph, data.graph === 'live'],
    ['Jira / Azure DevOps', data.jira, data.jira === 'live'],
    ['Translator (Tamil, Hindi…)', data.translator, data.translator === 'azure'],
    ['LibreOffice (previews, PDF export)', data.libreoffice ? 'installed' : 'missing', data.libreoffice],
  ]
  return (
    <Grid cols={2}>
      <Card title="Connectors">{items.map(([n, s, ok]) => <div key={n} className="list-item"><Plug size={16} color={ok ? 'var(--green)' : 'var(--ink-3)'} /><div style={{ flex: 1 }}>{n}</div><Badge color={ok ? 'var(--green)' : undefined}>{s}</Badge></div>)}
        <div className="small muted" style={{ marginTop: 10 }}>Mode: <b>{data.mode}</b>. Set PMO_INTEGRATION_MODE=live with Graph and Jira credentials to go live (see README).</div></Card>
      <Card title="Outbox (mock mode)">{data.outbox.length ? data.outbox.slice(-20).reverse().map((o, i) => <div key={i} className="list-item"><Badge>{o.kind}</Badge><div className="small" style={{ flex: 1 }}>{o.subject || o.title || o.text || JSON.stringify(o).slice(0, 100)}</div></div>) : <div className="small muted">Emails, invites and Teams posts the bot sends appear here in mock mode.</div>}</Card>
    </Grid>
  )
}

export default function Admin() {
  const { can, me } = useAuth()
  const sa = me.global_role === 'SUPER_ADMIN'
  const tabs = [
    sa && { key: 'conn', label: 'Integrations', icon: Boxes },
    sa && { key: 'itsm', label: 'ITSM by PMO', icon: Workflow },
    sa && { key: 'teams', label: 'Microsoft Teams', icon: MessageSquare },
    can('user.manage') && { key: 'users', label: 'Users', icon: Users },
    can('user.manage') && { key: 'rbac', label: 'Roles & permissions', icon: ShieldCheck },
    can('audit.view') && { key: 'audit', label: 'Audit', icon: Activity },
    can('user.manage') && { key: 'int', label: 'Status & outbox', icon: Plug },
  ].filter(Boolean)
  const [tab, setTab] = useState(tabs[0]?.key)
  if (!tabs.length) return <Page title="Users & RBAC"><Empty icon={ShieldCheck} title="You don't have admin access">Ask a Super Admin to grant user.manage or audit.view.</Empty></Page>
  return (
    <Page title="Admin" subtitle="Integrations, users, roles and audit. Integration settings are visible to Super Admins only.">
      <Tabs value={tab} onChange={setTab} tabs={tabs} />
      {tab === 'conn' && <ConnectorsTab />}{tab === 'itsm' && <ItsmTab />}{tab === 'teams' && <TeamsTab />}{tab === 'users' && <UsersTab />}{tab === 'rbac' && <RbacTab />}{tab === 'audit' && <AuditTab />}{tab === 'int' && <IntegrationsTab />}
    </Page>
  )
}
