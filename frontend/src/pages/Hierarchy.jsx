import { AnimatePresence, motion } from 'framer-motion'
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ChevronRight, Plus } from 'lucide-react'
import { api, PMO_COLORS } from '../lib/api'
import { useAuth } from '../lib/auth'
import PmoForm, { blankPmo } from '../components/PmoForm'
import { ErrorBox, Loading, Modal, Page, Progress, Rag, useLoad, useToast } from '../components/ui'

function Node({ n, depth, onAdd, can }) {
  const nav = useNavigate()
  const [open, setOpen] = useState(depth < 2)
  const kids = n.children || []
  return (
    <motion.li initial={{ opacity: 0, x: -10 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: depth * .06 }}>
      <motion.div className="node" whileHover={{ x: 4 }} onClick={() => nav(`/pmos/${n.id}`)}>
        {kids.length > 0 ? (
          <button className="btn ghost sm" style={{ padding: 2 }} onClick={(e) => { e.stopPropagation(); setOpen(!open) }}>
            <motion.span animate={{ rotate: open ? 90 : 0 }} style={{ display: 'inline-flex' }}><ChevronRight size={16} /></motion.span>
          </button>
        ) : <span style={{ width: 24 }} />}
        <span className="node-type" style={{ background: PMO_COLORS[n.pmo_type] }}>{n.pmo_type}</span>
        <div style={{ flex: 1, minWidth: 0 }}>
          <div style={{ fontWeight: 700 }}>{n.name}</div>
          <div className="small muted">{[n.account_name, n.business_unit, n.methodology, n.lead && `Lead: ${n.lead}`].filter(Boolean).join(' · ')}</div>
        </div>
        <div className="row" style={{ gap: 6 }}>{['G', 'A', 'R'].map((k) => n.stats.rag[k] > 0 && <span key={k} className={`rag ${k}`}>{n.stats.rag[k]}</span>)}</div>
        <div style={{ width: 110 }}><div className="small muted" style={{ marginBottom: 4 }}>{n.stats.projects} projects · {n.stats.health_index}</div><Progress value={n.stats.health_index} /></div>
        {can('pmo.create', n.id) && <button className="btn sm" title="Add sub-PMO" onClick={(e) => { e.stopPropagation(); onAdd(n) }}><Plus size={14} /></button>}
      </motion.div>
      <AnimatePresence initial={false}>
        {open && kids.length > 0 && (
          <motion.ul initial={{ height: 0, opacity: 0 }} animate={{ height: 'auto', opacity: 1 }} exit={{ height: 0, opacity: 0 }} style={{ overflow: 'hidden' }}>
            {kids.map((k) => <Node key={k.id} n={k} depth={depth + 1} onAdd={onAdd} can={can} />)}
          </motion.ul>
        )}
      </AnimatePresence>
    </motion.li>
  )
}

export function CreatePmoModal({ parent, open, onClose, onDone, pmos }) {
  const toast = useToast()
  const [v, setV] = useState(blankPmo(parent?.id))
  const [busy, setBusy] = useState(false)
  const [last, setLast] = useState(null)
  if (open && parent && last !== parent.id) { setLast(parent.id); setV(blankPmo(parent.id)) }
  const submit = async () => {
    setBusy(true)
    try { const p = await api.post('/api/pmos', v); toast(`${p.name} created under ${parent?.name || 'parent'}`); onDone?.(p); onClose() }
    catch (e) { toast(e.message, 'error') } finally { setBusy(false) }
  }
  return (
    <Modal open={open} onClose={onClose} wide title={`New sub-PMO${parent ? ` under ${parent.name}` : ''}`}
      footer={<><button className="btn" onClick={onClose}>Cancel</button><button className="btn primary" disabled={!v.name || busy} onClick={submit}><Plus size={15} />Create PMO</button></>}>
      <PmoForm value={v} onChange={setV} pmos={pmos} />
    </Modal>
  )
}

export default function Hierarchy() {
  const { can } = useAuth()
  const nav = useNavigate()
  const { data, loading, error, reload } = useLoad(() => api.get('/api/pmos/tree'))
  const pmos = useLoad(() => api.get('/api/pmos'))
  const [parent, setParent] = useState(null)
  return (
    <Page title="PMO hierarchy" subtitle="EPMO at the top; account, project and team PMOs are created as work starts or moves between business units. Roles cascade down the tree."
      actions={data?.[0] && can('pmo.create', data[0].id) && <button className="btn primary" onClick={() => setParent(data[0])}><Plus size={15} />New sub-PMO</button>}>
      <ErrorBox error={error} />
      {loading && !data ? <Loading rows={2} /> : (
        <div className="card tree"><ul>{data?.map((n) => <Node key={n.id} n={n} depth={0} onAdd={setParent} can={can} />)}</ul></div>
      )}
      <div className="row small muted" style={{ marginTop: 14, gap: 16 }}>
        {Object.entries(PMO_COLORS).map(([k, c]) => <span key={k} className="row" style={{ gap: 6 }}><span className="dot" style={{ background: c }} />{k}</span>)}
        <span><Rag v="G" word={false} /> project RAG counts</span>
      </div>
      <CreatePmoModal parent={parent} open={!!parent} onClose={() => setParent(null)} pmos={pmos.data} onDone={(p) => { reload(); nav(`/pmos/${p.id}`) }} />
    </Page>
  )
}
