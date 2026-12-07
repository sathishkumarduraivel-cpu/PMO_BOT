import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { BookOpen, FileStack, FolderKanban, LayoutDashboard, Plus, Save, Settings2, Trash2, UserPlus, Users } from 'lucide-react'
import { api, PMO_COLORS } from '../lib/api'
import { useAuth } from '../lib/auth'
import DashboardView, { ProjectTable } from '../components/DashboardView'
import TeamView from '../components/TeamView'
import { DocumentsPanel, GeneratePanel, KnowledgePanel, TemplatesPanel } from '../components/panels'
import { CreatePmoModal } from './Hierarchy'
import { Badge, Card, ErrorBox, Grid, Loading, Modal, Page, Tabs, useLoad, useToast } from '../components/ui'

function Members({ pmo, reload }) {
  const { can } = useAuth()
  const toast = useToast()
  const [users, setUsers] = useState([])
  const [roles, setRoles] = useState([])
  const [f, setF] = useState({ user_id: '', role: 'PROJECT_MANAGER' })
  const [open, setOpen] = useState(false)
  useEffect(() => { api.get('/api/users/directory').then(setUsers); api.get('/api/catalog/roles').then((r) => setRoles(r.filter((x) => x.scope === 'PMO'))) }, [])
  const manage = can('member.manage', pmo.id)
  const add = async () => {
    try { await api.post(`/api/pmos/${pmo.id}/members`, { user_id: Number(f.user_id), role: f.role }); toast('Member added'); setOpen(false); reload() } catch (e) { toast(e.message, 'error') }
  }
  const remove = async (m) => { try { await api.del(`/api/pmos/${pmo.id}/members/${m.user_id}`); toast('Member removed'); reload() } catch (e) { toast(e.message, 'error') } }
  return (
    <Card title="Members & roles" action={manage && <button className="btn primary sm" onClick={() => setOpen(true)}><UserPlus size={14} />Add member</button>}>
      <div className="small muted" style={{ marginBottom: 10 }}>Roles granted here also apply to every sub-PMO below {pmo.name}.</div>
      <table className="tbl"><thead><tr><th>Name</th><th>Email</th><th>Role</th><th /></tr></thead>
        <tbody>{pmo.members.map((m) => (
          <tr key={m.user_id}><td><b>{m.name}</b></td><td className="small">{m.email}</td><td><Badge>{m.role.replaceAll('_', ' ')}</Badge></td>
            <td style={{ textAlign: 'right' }}>{manage && <button className="btn ghost sm danger" onClick={() => remove(m)}><Trash2 size={14} /></button>}</td></tr>
        ))}</tbody></table>
      <Modal open={open} onClose={() => setOpen(false)} title={`Add a member to ${pmo.name}`}
        footer={<><button className="btn" onClick={() => setOpen(false)}>Cancel</button><button className="btn primary" disabled={!f.user_id} onClick={add}>Add</button></>}>
        <div className="form-grid">
          <label className="field">Person<select className="input" value={f.user_id} onChange={(e) => setF({ ...f, user_id: e.target.value })}><option value="">Select…</option>{users.map((u) => <option key={u.id} value={u.id}>{u.full_name} ({u.email})</option>)}</select></label>
          <label className="field">Role<select className="input" value={f.role} onChange={(e) => setF({ ...f, role: e.target.value })}>{roles.map((r) => <option key={r.name} value={r.name}>{r.label}</option>)}</select></label>
          <div className="full small muted">{roles.find((r) => r.name === f.role)?.description}</div>
        </div>
      </Modal>
    </Card>
  )
}

function Settings({ pmo, reload }) {
  const toast = useToast()
  const { can } = useAuth()
  const [v, setV] = useState({ name: pmo.name, description: pmo.description, methodology: pmo.methodology, reporting_cadence: pmo.reporting_cadence, brand_color: pmo.brand_color, business_unit: pmo.business_unit, account_name: pmo.account_name, status: pmo.status })
  const set = (k) => (e) => setV({ ...v, [k]: e.target.value })
  const save = async () => { try { await api.patch(`/api/pmos/${pmo.id}`, v); toast('PMO updated'); reload() } catch (e) { toast(e.message, 'error') } }
  const ok = can('pmo.update', pmo.id)
  return (
    <Card title="PMO settings">
      <div className="form-grid">
        <label className="field">Name<input className="input" value={v.name} onChange={set('name')} disabled={!ok} /></label>
        <label className="field">Account<input className="input" value={v.account_name} onChange={set('account_name')} disabled={!ok} /></label>
        <label className="field">Business unit<input className="input" value={v.business_unit} onChange={set('business_unit')} disabled={!ok} /></label>
        <label className="field">Methodology<input className="input" value={v.methodology} onChange={set('methodology')} disabled={!ok} /></label>
        <label className="field">Reporting cadence<input className="input" value={v.reporting_cadence} onChange={set('reporting_cadence')} disabled={!ok} /></label>
        <label className="field">Status<select className="input" value={v.status} onChange={set('status')} disabled={!ok}><option>ACTIVE</option><option>ARCHIVED</option></select></label>
        <label className="field">Brand colour<input type="color" className="input" style={{ height: 40, padding: 4 }} value={v.brand_color} onChange={set('brand_color')} disabled={!ok} /></label>
        <label className="field full">Description<textarea className="input" value={v.description} onChange={set('description')} disabled={!ok} /></label>
      </div>
      {ok && <div className="row" style={{ marginTop: 14 }}><button className="btn primary" onClick={save}><Save size={15} />Save</button></div>}
    </Card>
  )
}

export default function PmoPage() {
  const { id } = useParams()
  const [sp, setSp] = useSearchParams()
  const nav = useNavigate()
  const { can } = useAuth()
  const tab = sp.get('tab') || 'overview'
  const setTab = (t) => setSp({ tab: t }, { replace: true })
  const pmo = useLoad(() => api.get(`/api/pmos/${id}`), [id])
  const dash = useLoad(() => api.get(`/api/dashboards/pmo/${id}`), [id])
  const team = useLoad(() => tab === 'team' ? api.get(`/api/dashboards/team/${id}`) : Promise.resolve(null), [id, tab])
  const pmos = useLoad(() => api.get('/api/pmos'))
  const [docKey, setDocKey] = useState(0)
  const [sub, setSub] = useState(false)
  const p = pmo.data
  if (pmo.error) return <Page title="PMO"><ErrorBox error={pmo.error} /></Page>
  if (!p) return <Page title=" "><Loading /></Page>
  const crumbs = p.path.map((x, i) => <span key={x.id} className="row" style={{ gap: 6 }}>{i > 0 && '›'}<Link to={`/pmos/${x.id}`}>{x.name}</Link></span>)
  return (
    <Page crumbs={crumbs} title={<span className="row"><span className="node-type" style={{ background: PMO_COLORS[p.pmo_type], fontSize: 12 }}>{p.pmo_type}</span>{p.name}</span>}
      subtitle={[p.account_name, p.business_unit, p.methodology, `${p.reporting_cadence} reporting`, p.lead && `Lead ${p.lead}`].filter(Boolean).join(' · ')}
      actions={<>
        {can('pmo.create', p.id) && <button className="btn" onClick={() => setSub(true)}><Plus size={15} />Sub-PMO</button>}
        {can('project.create', p.id) && <button className="btn primary" onClick={() => nav(`/projects/new?pmo=${p.id}`)}><Plus size={15} />Project</button>}
      </>}>
      <Tabs value={tab} onChange={setTab} tabs={[
        { key: 'overview', label: 'Dashboard', icon: LayoutDashboard }, { key: 'projects', label: 'Projects', icon: FolderKanban },
        { key: 'team', label: 'Team', icon: Users }, { key: 'templates', label: 'Templates & docs', icon: FileStack },
        { key: 'knowledge', label: 'SOP & SOW', icon: BookOpen }, { key: 'members', label: 'Members', icon: UserPlus },
        { key: 'settings', label: 'Settings', icon: Settings2 }]} />
      {tab === 'overview' && (dash.data ? <DashboardView data={dash.data} hero={false} /> : <Loading />)}
      {tab === 'projects' && <Card title={`${dash.data?.projects.length ?? ''} projects in this PMO and below`}>{dash.data ? <ProjectTable projects={dash.data.projects} finance={dash.data.finance_visible} /> : <Loading rows={1} />}</Card>}
      {tab === 'team' && (team.data ? <TeamView data={team.data} /> : <Loading />)}
      {tab === 'templates' && <div className="col" style={{ gap: 16 }}>
        <TemplatesPanel pmoId={p.id} />
        <Grid cols={2}><GeneratePanel pmoId={p.id} onGenerated={() => setDocKey((k) => k + 1)} /><DocumentsPanel pmoId={p.id} refreshKey={docKey} /></Grid>
      </div>}
      {tab === 'knowledge' && <KnowledgePanel pmoId={p.id} />}
      {tab === 'members' && <Members pmo={p} reload={pmo.reload} />}
      {tab === 'settings' && <Settings pmo={p} reload={pmo.reload} />}
      <CreatePmoModal parent={p} open={sub} onClose={() => setSub(false)} pmos={pmos.data} onDone={(x) => nav(`/pmos/${x.id}`)} />
    </Page>
  )
}
