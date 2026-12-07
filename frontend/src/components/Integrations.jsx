import { AnimatePresence, motion } from 'framer-motion'
import { useEffect, useMemo, useState } from 'react'
import { CheckCircle2, Circle, Copy, Download, ExternalLink, PlugZap, Save, Star, XCircle } from 'lucide-react'
import { api, download, fmtDateTime, PMO_COLORS } from '../lib/api'
import { Badge, Card, Empty, Grid, Kpi, Loading, Modal, useLoad, useToast } from './ui'

/** App / environment icon: a brand-coloured monogram tile. */
export function AppIcon({ p, size = 42 }) {
  return (
    <div style={{ width: size, height: size, borderRadius: size * .28, background: p.color, color: '#fff', display: 'grid', placeItems: 'center',
      fontWeight: 800, fontSize: size * (p.mono.length > 2 ? .27 : .36), letterSpacing: '-.02em', boxShadow: `0 6px 16px ${p.color}55`, flexShrink: 0 }}>{p.mono}</div>
  )
}

function ConnectorModal({ p, onClose, onSaved }) {
  const toast = useToast()
  const [vals, setVals] = useState({})
  const [enabled, setEnabled] = useState(true)
  const [busy, setBusy] = useState('')
  const [result, setResult] = useState(null)
  useEffect(() => { if (p) { setVals({ ...p.values }); setEnabled(p.enabled || !p.updated_at); setResult(p.last_test?.message ? p.last_test : null) } }, [p])
  if (!p) return null
  const save = async () => {
    setBusy('save')
    try { const r = await api.put(`/api/admin/connectors/${p.id}`, { enabled, values: vals }); toast(`${p.name} saved`); onSaved(r) } catch (e) { toast(e.message, 'error') } finally { setBusy('') }
  }
  const test = async () => {
    setBusy('test')
    try { setResult(await api.post(`/api/admin/connectors/${p.id}/test`, { enabled, values: vals })) } catch (e) { setResult({ ok: false, message: e.message }) } finally { setBusy('') }
  }
  return (
    <Modal open={!!p} onClose={onClose} wide title={<span className="row"><AppIcon p={p} size={34} />{p.name}</span>}
      footer={<>
        <label className="switch" style={{ marginRight: 'auto' }}><input type="checkbox" checked={enabled} onChange={(e) => setEnabled(e.target.checked)} />Enabled</label>
        <button className="btn" disabled={!!busy} onClick={test}><PlugZap size={15} />{busy === 'test' ? 'Testing…' : 'Test connection'}</button>
        <button className="btn primary" disabled={!!busy} onClick={save}><Save size={15} />{busy === 'save' ? 'Saving…' : 'Save'}</button>
      </>}>
      {p.help && <div className="small muted" style={{ marginBottom: 14 }}>{p.help}</div>}
      <div className="form-grid">
        {p.fields.map((f) => (
          <label key={f.key} className={`field ${f.type === 'textarea' ? 'full' : ''}`}>
            {f.label}{f.secret && <span className="small muted" style={{ fontWeight: 400 }}> · encrypted{p.secrets[f.key] ? `, saved ${p.secrets[f.key]}` : ''}</span>}
            {f.type === 'select' ? (
              <select className="input" value={vals[f.key] || ''} onChange={(e) => setVals({ ...vals, [f.key]: e.target.value })}><option value="">—</option>{f.options.map((o) => <option key={o}>{o}</option>)}</select>
            ) : f.type === 'textarea' ? (
              <textarea className="input" placeholder={f.secret && p.secrets[f.key] ? 'Leave blank to keep the saved value' : f.placeholder} value={vals[f.key] || ''} onChange={(e) => setVals({ ...vals, [f.key]: e.target.value })} />
            ) : (
              <input className="input" type={f.secret ? 'password' : 'text'} autoComplete="off" placeholder={f.secret && p.secrets[f.key] ? 'Leave blank to keep the saved value' : f.placeholder}
                value={vals[f.key] || ''} onChange={(e) => setVals({ ...vals, [f.key]: e.target.value })} />
            )}
            {f.help && <span className="small muted" style={{ fontWeight: 400 }}>{f.help}</span>}
          </label>
        ))}
      </div>
      <AnimatePresence>{result && (
        <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} className="row" style={{ marginTop: 16, padding: 12, borderRadius: 12, background: result.ok ? '#e6f6ee' : '#fdeaea', color: result.ok ? 'var(--green)' : 'var(--red)', fontWeight: 600, fontSize: 13.5 }}>
          {result.ok ? <CheckCircle2 size={17} /> : <XCircle size={17} />}{result.message}{result.at && <span className="small muted" style={{ marginLeft: 'auto' }}>{fmtDateTime(result.at)}</span>}
        </motion.div>
      )}</AnimatePresence>
    </Modal>
  )
}

export function ConnectorsTab() {
  const toast = useToast()
  const { data, reload } = useLoad(() => api.get('/api/admin/connectors'))
  const [open, setOpen] = useState(null)
  if (!data) return <Loading rows={2} />
  const primary = async (p) => { await api.put('/api/admin/workspace/primary', { provider: p.id }); toast(`${p.name} is now the primary environment`); reload() }
  return (
    <div className="col" style={{ gap: 22 }}>
      {data.categories.map((c) => (
        <div key={c.id}>
          <div style={{ marginBottom: 10 }}><h3>{c.name}</h3><div className="small muted">{c.description}</div></div>
          <Grid cols={4}>
            {data.providers.filter((p) => p.category === c.id).map((p) => (
              <Card key={p.id} onClick={() => setOpen(p)}>
                <div className="row spread" style={{ alignItems: 'flex-start' }}>
                  <AppIcon p={p} />
                  <div className="row" style={{ gap: 6 }}>
                    {c.id === 'workspace' && <button className="btn ghost sm" title="Set as primary" onClick={(e) => { e.stopPropagation(); primary(p) }}><Star size={15} color="#f2a900" fill={p.primary ? '#f2a900' : 'none'} /></button>}
                    <Badge color={p.enabled ? 'var(--green)' : undefined}>{p.enabled ? 'Connected' : p.updated_at ? 'Off' : 'Not set'}</Badge>
                  </div>
                </div>
                <div style={{ fontWeight: 700, margin: '12px 0 4px' }}>{p.name}</div>
                <div className="small muted">{p.last_test?.message ? (p.last_test.ok ? '✓ ' : '✗ ') + p.last_test.message.slice(0, 60) : `${p.fields.length} settings`}</div>
              </Card>
            ))}
          </Grid>
        </div>
      ))}
      <ConnectorModal p={open} onClose={() => setOpen(null)} onSaved={() => { reload(); setOpen(null) }} />
    </div>
  )
}

export function ItsmTab() {
  const toast = useToast()
  const conns = useLoad(() => api.get('/api/admin/connectors'))
  const { data, reload } = useLoad(() => api.get('/api/admin/pmo-tools'))
  const tools = useMemo(() => (conns.data?.providers || []).filter((p) => p.category === 'itsm'), [conns.data])
  const [pick, setPick] = useState(null)
  if (!data || !conns.data) return <Loading rows={2} />
  const set = async (pmo, provider) => { await api.put(`/api/admin/pmo-tools/${pmo.pmo_id}/itsm`, { provider }); toast(`${pmo.name}: ${provider ? tools.find((t) => t.id === provider).name : 'inherits from parent'}`); setPick(null); reload() }
  return (
    <Card title="ITSM tool per PMO">
      <div className="small muted" style={{ marginBottom: 12 }}>Set the EPMO's tool once; every sub-PMO inherits it unless you pick a different one (for example a client account that runs its own ServiceNow).</div>
      <table className="tbl"><thead><tr><th>PMO</th><th>ITSM tool</th><th /></tr></thead>
        <tbody>{data.map((t) => {
          const cur = tools.find((x) => x.id === (t.itsm || t.inherited?.provider))
          return (
            <tr key={t.pmo_id}>
              <td><span className="node-type" style={{ background: PMO_COLORS[t.pmo_type], marginRight: 8 }}>{t.pmo_type}</span><b>{t.name}</b></td>
              <td>{cur ? <span className="row" style={{ gap: 10 }}><AppIcon p={cur} size={28} />{cur.name}{!t.itsm && <span className="small muted">inherited from {t.inherited.from}</span>}{!cur.enabled && <Badge color="#b07a00">not connected</Badge>}</span> : <span className="muted small">None</span>}</td>
              <td style={{ textAlign: 'right' }}><button className="btn sm" onClick={() => setPick(t)}>Change</button></td>
            </tr>
          )
        })}</tbody></table>
      <Modal open={!!pick} onClose={() => setPick(null)} wide title={`ITSM tool for ${pick?.name || ''}`}>
        <div className="grid g3">
          {tools.map((p) => (
            <div key={p.id} className={`type-card ${pick?.itsm === p.id ? 'sel' : ''}`} onClick={() => set(pick, p.id)} style={{ padding: 14 }}>
              <div className="row"><AppIcon p={p} size={36} /><div><b style={{ fontSize: 13.5 }}>{p.name}</b><div className="small muted">{p.enabled ? 'Connected' : 'Not connected yet'}</div></div></div>
            </div>
          ))}
          {pick?.parent_id && <div className="type-card" onClick={() => set(pick, null)} style={{ padding: 14 }}><b>Inherit from parent PMO</b><div className="small muted">Use whatever the parent uses</div></div>}
        </div>
      </Modal>
    </Card>
  )
}

const TEAMS_GUIDE = [
  ['Register the app', 'Entra ID > App registrations > New. Add Graph application permissions (Calendars.ReadWrite, OnlineMeetings.ReadWrite.All, Mail.Send, OnlineMeetingTranscript.Read.All, ChannelMessage.Send, User.Read.All) and grant admin consent. Save tenant, client ID and secret under Microsoft 365 in Connectors.'],
  ['Create the Azure Bot', 'Azure portal > Create "Azure Bot" (multi-tenant or single-tenant). Under Configuration paste the messaging endpoint shown above and copy the Microsoft App ID and a client secret into the Microsoft 365 connector (Teams bot App ID / password). Under Channels add Microsoft Teams.'],
  ['Expose the API over HTTPS', 'Teams only calls public HTTPS. For a quick test run `ngrok http 8000` (or a Dev Tunnel) and open this page through that URL so the endpoint above shows the public address. For production, host behind your gateway with a certificate.'],
  ['Download & sideload', 'Click Download Teams app. In Teams: Apps > Manage your apps > Upload an app > Upload a custom app, pick the zip and Add. (If upload is blocked, a Teams admin enables custom apps in Teams admin centre > Setup policies, or publishes it under Manage apps.)'],
  ['Say hello', 'Open the PMO Bot chat in Teams and type demo. Users are matched by their Microsoft 365 sign-in email, so they need an account here with the same email.'],
]

export function TeamsTab() {
  const toast = useToast()
  const { data, reload } = useLoad(() => api.get('/api/admin/teams/status'))
  useEffect(() => { const t = setInterval(reload, 15000); return () => clearInterval(t) }, [reload])
  if (!data) return <Loading rows={2} />
  const copy = () => { navigator.clipboard?.writeText(data.messaging_endpoint); toast('Endpoint copied') }
  const pkg = () => download('/api/admin/teams/package').catch(() => toast('Save the Teams bot App ID under Connectors > Microsoft 365 first', 'error'))
  return (
    <div className="col" style={{ gap: 16 }}>
      <Grid cols={4}>
        <Kpi label="Messages (7 days)" value={data.stats.messages_7d} />
        <Kpi label="People using it" value={data.stats.users_7d} />
        <Kpi label="Unknown users" value={data.stats.unknown_users_7d} tone={data.stats.unknown_users_7d ? '#b07a00' : undefined} sub="Teams email not found here" />
        <Kpi label="Errors" value={data.stats.errors_7d} tone={data.stats.errors_7d ? 'var(--red)' : undefined} />
      </Grid>
      <Grid cols={2}>
        <Card title="Setup progress" action={<button className="btn primary sm" onClick={pkg}><Download size={14} />Download Teams app</button>}>
          {data.steps.map((s) => (
            <div key={s.key} className="list-item">{s.done ? <CheckCircle2 size={18} color="var(--green)" /> : <Circle size={18} color="var(--ink-3)" />}<span style={{ fontWeight: 600, fontSize: 13.5 }}>{s.label}</span></div>
          ))}
          <div style={{ marginTop: 12 }}>
            <div className="small muted">Messaging endpoint for the Azure Bot</div>
            <div className="row" style={{ marginTop: 6 }}><span className="code" style={{ flex: 1, padding: 8 }}>{data.messaging_endpoint}</span><button className="btn sm" onClick={copy}><Copy size={14} /></button></div>
          </div>
        </Card>
        <Card title="Live activity" action={<span className="small muted">refreshes every 15 s</span>}>
          {!data.events.length ? <Empty title="No Teams traffic yet">Messages, unknown users and errors from Teams appear here.</Empty> : (
            <div style={{ maxHeight: 320, overflow: 'auto' }}>{data.events.map((e, i) => (
              <div key={i} className="list-item">
                <Badge color={e.action === 'teams.error' ? 'var(--red)' : e.action === 'teams.unknown_user' ? '#b07a00' : 'var(--green)'}>{e.action.replace('teams.', '')}</Badge>
                <div style={{ flex: 1, minWidth: 0 }} className="small"><b>{e.who || '—'}</b> {e.text || e.error || e.type || ''}</div>
                <span className="small muted">{fmtDateTime(e.at)}</span>
              </div>
            ))}</div>
          )}
        </Card>
      </Grid>
      <Card title="How to see the bot in Microsoft Teams">
        <ol style={{ margin: 0, paddingLeft: 20, lineHeight: 1.6, fontSize: 13.5 }}>
          {TEAMS_GUIDE.map(([t, d]) => <li key={t} style={{ marginBottom: 8 }}><b>{t}.</b> {d}</li>)}
        </ol>
        <a className="btn sm" style={{ marginTop: 8 }} href="https://learn.microsoft.com/microsoftteams/platform/concepts/deploy-and-publish/apps-upload" target="_blank" rel="noreferrer"><ExternalLink size={13} />Microsoft guide: upload a custom app</a>
      </Card>
    </div>
  )
}
