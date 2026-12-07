import { useEffect, useState } from 'react'
import { api } from '../lib/api'

export const PMO_TYPES = [
  ['ACCOUNT', 'Account PMO', 'A client account or business unit'],
  ['PROJECT', 'Project PMO', 'A dedicated PMO for one large programme'],
  ['TEAM', 'Team PMO', 'A squad or delivery team'],
  ['INFRA', 'Infrastructure PMO', 'Hardware, cloud, network, ITIL change'],
  ['DEV', 'Development PMO', 'Software delivery, Agile / SAFe'],
]

export const blankPmo = (parent_id) => ({
  name: '', pmo_type: 'ACCOUNT', parent_id, business_unit: '', account_name: '', description: '',
  methodology: 'Hybrid', reporting_cadence: 'Weekly', brand_color: '#1F3B57', lead_user_id: null, copy_templates_from_parent: true,
})

export default function PmoForm({ value, onChange, pmos, hideParent }) {
  const [users, setUsers] = useState([])
  useEffect(() => { api.get('/api/users/directory').then(setUsers).catch(() => {}) }, [])
  const set = (k) => (e) => onChange({ ...value, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value })
  return (
    <div className="col" style={{ gap: 14 }}>
      <div className="grid g3" style={{ gap: 10 }}>
        {PMO_TYPES.map(([k, l, d]) => (
          <div key={k} className={`type-card ${value.pmo_type === k ? 'sel' : ''}`} style={{ padding: 12 }} onClick={() => onChange({ ...value, pmo_type: k })}>
            <b style={{ fontSize: 13.5 }}>{l}</b><div className="small muted">{d}</div>
          </div>
        ))}
      </div>
      <div className="form-grid">
        <label className="field">PMO name<input className="input" value={value.name} onChange={set('name')} placeholder="e.g. Contoso Retail Account PMO" /></label>
        {!hideParent && <label className="field">Parent PMO<select className="input" value={value.parent_id || ''} onChange={(e) => onChange({ ...value, parent_id: Number(e.target.value) })}>
          {pmos?.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></label>}
        <label className="field">Account / client<input className="input" value={value.account_name} onChange={set('account_name')} /></label>
        <label className="field">Business unit<input className="input" value={value.business_unit} onChange={set('business_unit')} /></label>
        <label className="field">Methodology<select className="input" value={value.methodology} onChange={set('methodology')}>{['Hybrid', 'Agile', 'SAFe', 'Waterfall', 'ITIL', 'PRINCE2'].map((m) => <option key={m}>{m}</option>)}</select></label>
        <label className="field">Reporting cadence<select className="input" value={value.reporting_cadence} onChange={set('reporting_cadence')}>{['Weekly', 'Fortnightly', 'Monthly'].map((m) => <option key={m}>{m}</option>)}</select></label>
        <label className="field">PMO lead<select className="input" value={value.lead_user_id || ''} onChange={(e) => onChange({ ...value, lead_user_id: e.target.value ? Number(e.target.value) : null })}>
          <option value="">— assign later —</option>{users.map((u) => <option key={u.id} value={u.id}>{u.full_name}</option>)}</select></label>
        <label className="field">Brand colour<input className="input" type="color" value={value.brand_color} onChange={set('brand_color')} style={{ height: 40, padding: 4 }} /></label>
        <label className="field full">Description<input className="input" value={value.description} onChange={set('description')} /></label>
        <label className="switch full"><input type="checkbox" checked={value.copy_templates_from_parent} onChange={set('copy_templates_from_parent')} />Copy the parent PMO's templates into this PMO</label>
      </div>
    </div>
  )
}
