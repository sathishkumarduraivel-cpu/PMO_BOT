import { AnimatePresence, motion } from 'framer-motion'
import { useEffect, useState } from 'react'
import { BookOpen, Download, FileText, Layers, Play, Save, Sparkles, Star, Trash2, Upload, Wand2 } from 'lucide-react'
import { api, download, fmtDate, fmtDateTime, PMO_COLORS } from '../lib/api'
import { useAuth } from '../lib/auth'
import { Badge, Card, Dropzone, Empty, Loading, Modal, Tabs, useLoad, useToast } from './ui'

const FMT_COLORS = { pptx: '#d24726', docx: '#2b579a', xlsx: '#217346', pdf: '#b30b00' }
export const FmtBadge = ({ f }) => <span className="node-type" style={{ background: FMT_COLORS[f] || '#555' }}>{(f || '').toUpperCase()}</span>
const nice = (s) => (s || '').replaceAll('_', ' ').toLowerCase().replace(/^\w/, (m) => m.toUpperCase())

let metaCache
export function useMeta() {
  const [meta, setMeta] = useState(metaCache)
  useEffect(() => { if (!metaCache) api.get('/api/catalog/template-meta').then((m) => { metaCache = m; setMeta(m) }) }, [])
  return meta
}

// ------------------------------------------------------------------ previews
export function Previews({ url, onLoaded, children }) {
  const [pages, setPages] = useState(null)
  const [err, setErr] = useState('')
  useEffect(() => {
    setPages(null); setErr('')
    api.get(url).then((r) => { setPages(r.pages); onLoaded?.(r.pages) }).catch((e) => setErr(e.message))
  }, [url])
  if (err) return <div className="small muted">Preview unavailable ({err}). Install LibreOffice on the server for thumbnails.</div>
  if (!pages) return <div className="thumbs">{[0, 1, 2, 3].map((i) => <div key={i} className="skeleton" style={{ height: 120 }} />)}</div>
  if (!pages.length) return <div className="small muted">No preview available (LibreOffice not found on the server).</div>
  return children ? children(pages) : (
    <div className="thumbs">{pages.map((p, i) => (
      <motion.a key={p} className="thumb" href={p} target="_blank" rel="noreferrer" initial={{ opacity: 0, scale: .96 }} animate={{ opacity: 1, scale: 1 }} transition={{ delay: i * .04 }}><img src={p} alt={`page ${i + 1}`} loading="lazy" /></motion.a>
    ))}</div>
  )
}

// ------------------------------------------------------------------ templates
export function TemplateDetail({ id, onClose, onChanged }) {
  const toast = useToast()
  const meta = useMeta()
  const [t, setT] = useState(null)
  const [tab, setTab] = useState('slides')
  const [mapping, setMapping] = useState([])
  useEffect(() => {
    if (!id) return
    setT(null); setTab('slides')
    api.get(`/api/templates/${id}`).then((x) => { setT(x); setMapping((x.mapping || x.manifest?.default_mapping || { slides: [] }).slides) })
  }, [id])
  const saveMapping = async () => {
    try { await api.put(`/api/templates/${id}/mapping`, { slides: mapping }); toast('Slide mapping saved') } catch (e) { toast(e.message, 'error') }
  }
  const patch = async (b) => { await api.patch(`/api/templates/${id}`, b); setT((x) => ({ ...x, ...b })); onChanged?.() }
  const remove = async () => { await api.del(`/api/templates/${id}`); toast('Template removed'); onChanged?.(); onClose() }
  const roleOf = (i) => mapping.find((m) => m.index === i)?.role || 'generic'
  const setRole = (i, role) => setMapping((m) => [...m.filter((x) => x.index !== i), { index: i, role }].sort((a, b) => a.index - b.index))
  const isPptx = t?.file_format === 'pptx'
  return (
    <Modal open={!!id} onClose={onClose} wide title={t ? t.name : 'Template'}
      footer={t && !t.inherited && <>
        <button className="btn danger" onClick={remove}><Trash2 size={15} />Delete</button>
        <button className="btn" onClick={() => download(`/api/templates/${id}/download`)}><Download size={15} />Original</button>
        {isPptx && <button className="btn primary" onClick={saveMapping}><Save size={15} />Save mapping</button>}
      </>}>
      {!t ? <Loading rows={1} /> : (
        <>
          <div className="row wrap" style={{ marginBottom: 14 }}>
            <FmtBadge f={t.file_format} /><Badge>{nice(t.purpose)}</Badge><Badge>v{t.version}</Badge>
            <Badge>{t.suggested_mode === 'tokens' ? `${t.tokens} tokens` : 'No tokens: bot maps your slides'}</Badge>
            <span className="small muted">{t.pmo} · {t.original_filename}</span>
            <div style={{ marginLeft: 'auto' }} className="row">
              <label className="switch"><input type="checkbox" checked={t.is_default} onChange={(e) => patch({ is_default: e.target.checked })} />Default for this PMO</label>
              <label className="switch"><input type="checkbox" checked={t.inherit_to_children} onChange={(e) => patch({ inherit_to_children: e.target.checked })} />Sub-PMOs inherit</label>
            </div>
          </div>
          <Tabs value={tab} onChange={setTab} tabs={[{ key: 'slides', label: isPptx ? 'Slides & roles' : 'Pages' }, { key: 'tokens', label: 'Detected tokens' }, ...(isPptx ? [{ key: 'layouts', label: 'Master layouts' }] : [])]} />
          {tab === 'slides' && (
            <>
              {isPptx && <div className="small muted" style={{ marginBottom: 12 }}>
                Each sample slide is cloned for the section you assign, so your fonts, colours, logos and footers stay exactly as designed.
                Tokens like <span className="code">{'{{project.name}}'}</span> are filled in place; slides without tokens are filled by role.
              </div>}
              <Previews url={`/api/templates/${id}/previews`}>
                {(pages) => (
                  <div className="slide-map">
                    {pages.map((p, i) => (
                      <motion.div key={p} className="thumb" initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * .03 }}>
                        <span className="n">{i + 1}</span>
                        <img src={p} alt="" loading="lazy" />
                        {isPptx && meta && (
                          <select className="input" value={roleOf(i)} onChange={(e) => setRole(i, e.target.value)}>
                            {meta.roles.map((r) => <option key={r} value={r}>{nice(r)}</option>)}
                          </select>
                        )}
                      </motion.div>
                    ))}
                  </div>
                )}
              </Previews>
            </>
          )}
          {tab === 'tokens' && (t.manifest?.tokens?.length ? <div className="tag-list">{t.manifest.tokens.map((k) => <span key={k} className="code">{`{{${k}}}`}</span>)}</div>
            : <Empty icon={Sparkles} title="No tokens in this file">That's fine for PowerPoint: the bot detects each slide's purpose and fills a copy of it. Add tokens for pixel-exact placement.</Empty>)}
          {tab === 'layouts' && (
            <div className="grid g3">{t.manifest?.layouts?.map((l, i) => (
              <div key={i} className="card flat"><b>{l.name}</b><div className="small muted">{l.placeholders.map((p) => p.type.toLowerCase()).join(', ') || 'no placeholders'}</div></div>
            ))}</div>
          )}
        </>
      )}
    </Modal>
  )
}

export function UploadTemplate({ pmoId, open, onClose, onDone }) {
  const toast = useToast()
  const meta = useMeta()
  const [file, setFile] = useState(null)
  const [f, setF] = useState({ name: '', purpose: 'STATUS_REPORT', is_default: true, inherit_to_children: true })
  const [busy, setBusy] = useState(false)
  const submit = async () => {
    if (!file) return
    setBusy(true)
    const fd = new FormData()
    fd.append('file', file)
    Object.entries(f).forEach(([k, v]) => fd.append(k, v))
    try { const t = await api.form(`/api/pmos/${pmoId}/templates`, fd); toast(`Template analysed: ${t.manifest?.slides?.length ?? ''} slides/pages, mode ${t.suggested_mode}`); onDone?.(t); onClose() }
    catch (e) { toast(e.message, 'error') } finally { setBusy(false) }
  }
  return (
    <Modal open={open} onClose={onClose} title="Upload a template"
      footer={<><button className="btn" onClick={onClose}>Cancel</button><button className="btn primary" disabled={!file || busy} onClick={submit}><Upload size={15} />{busy ? 'Analysing…' : 'Upload & analyse'}</button></>}>
      <div className="col" style={{ gap: 14 }}>
        <Dropzone accept=".pptx,.potx,.docx,.dotx,.xlsx,.xltx,.pdf" onFile={(x) => { setFile(x); setF((s) => ({ ...s, name: s.name || x.name.replace(/\.[^.]+$/, '') })) }}
          hint="PowerPoint, Word, Excel or PDF. Use your real client deck; tokens are optional." />
        <div className="form-grid">
          <label className="field">Name<input className="input" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></label>
          <label className="field">Used for<select className="input" value={f.purpose} onChange={(e) => setF({ ...f, purpose: e.target.value })}>{meta?.purposes.map((p) => <option key={p} value={p}>{nice(p)}</option>)}</select></label>
          <label className="switch"><input type="checkbox" checked={f.is_default} onChange={(e) => setF({ ...f, is_default: e.target.checked })} />Make it the default for this purpose</label>
          <label className="switch"><input type="checkbox" checked={f.inherit_to_children} onChange={(e) => setF({ ...f, inherit_to_children: e.target.checked })} />Sub-PMOs can use it</label>
        </div>
      </div>
    </Modal>
  )
}

export function TemplatesPanel({ pmoId }) {
  const { can } = useAuth()
  const { data, loading, reload } = useLoad(() => api.get(`/api/pmos/${pmoId}/templates`), [pmoId])
  const [open, setOpen] = useState(null)
  const [up, setUp] = useState(false)
  const manage = can('template.manage', pmoId)
  return (
    <Card title="Templates" action={<div className="row">
      <StarterMenu />
      {manage && <button className="btn primary sm" onClick={() => setUp(true)}><Upload size={14} />Upload template</button>}
    </div>}>
      {loading && !data ? <Loading rows={1} /> : !data?.length ? <Empty icon={Layers} title="No templates yet">Upload this PMO's PowerPoint, Word, Excel or PDF template.</Empty> : (
        <div className="grid g3">
          {data.map((t) => (
            <motion.div key={t.id} className="card hover flat" onClick={() => setOpen(t.id)} whileHover={{ y: -3 }} style={{ padding: 0, overflow: 'hidden' }}>
              <div style={{ aspectRatio: '16/9', background: 'var(--surface-2)', borderBottom: '1px solid var(--line)' }}>
                <img src={`/api/templates/${t.id}/previews/0`} alt="" loading="lazy" style={{ width: '100%', height: '100%', objectFit: 'cover' }} onError={(e) => { e.target.style.display = 'none' }} />
              </div>
              <div style={{ padding: 14 }}>
                <div className="row spread"><FmtBadge f={t.file_format} />{t.is_default && <Star size={15} color="#f2a900" fill="#f2a900" />}</div>
                <div style={{ fontWeight: 700, margin: '8px 0 4px' }}>{t.name}</div>
                <div className="small muted">{nice(t.purpose)} · {t.slides} {t.file_format === 'pptx' ? 'slides' : 'parts'} · {t.inherited ? `inherited from ${t.pmo}` : 'own'}</div>
              </div>
            </motion.div>
          ))}
        </div>
      )}
      <TemplateDetail id={open} onClose={() => setOpen(null)} onChanged={reload} />
      <UploadTemplate pmoId={pmoId} open={up} onClose={() => setUp(false)} onDone={(t) => { reload(); setOpen(t.id) }} />
    </Card>
  )
}

function StarterMenu() {
  const [o, setO] = useState(false)
  return (
    <div style={{ position: 'relative' }}>
      <button className="btn sm" onClick={() => setO(!o)}><Download size={14} />Starter files</button>
      <AnimatePresence>{o && (
        <motion.div className="menu" initial={{ opacity: 0, y: -6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} style={{ top: 36 }}>
          {[['pptx', 'Tokenised status deck'], ['docx', 'Status report (Word)'], ['xlsx', 'Trackers workbook'], ['pdf', 'Letterhead PDF']].map(([f, l]) => (
            <div key={f} className="item" onClick={() => { download(`/api/starter-templates/${f}`); setO(false) }}><FmtBadge f={f} />{l}</div>
          ))}
        </motion.div>
      )}</AnimatePresence>
    </div>
  )
}

// ------------------------------------------------------------------ generation
export function GeneratePanel({ pmoId, projectId, onGenerated }) {
  const toast = useToast()
  const meta = useMeta()
  const { can } = useAuth()
  const [templates, setTemplates] = useState([])
  const [f, setF] = useState({ purpose: 'STATUS_REPORT', format: 'pptx', template_id: '', mode: 'auto', pdf: false })
  const [busy, setBusy] = useState(false)
  const [doc, setDoc] = useState(null)
  useEffect(() => { if (pmoId) api.get(`/api/pmos/${pmoId}/templates`).then(setTemplates).catch(() => {}) }, [pmoId])
  const opts = templates.filter((t) => t.file_format === f.format)
  const go = async () => {
    setBusy(true); setDoc(null)
    try {
      const d = await api.post('/api/documents/generate', {
        project_id: projectId || null, pmo_id: projectId ? null : pmoId, purpose: f.purpose, format: f.format,
        template_id: f.template_id ? Number(f.template_id) : null, mode: f.mode, output_format: f.pdf ? 'pdf' : null,
      })
      setDoc(d); onGenerated?.(d); toast('Document generated from your template')
    } catch (e) { toast(e.message, 'error') } finally { setBusy(false) }
  }
  if (!can('document.generate', pmoId)) return null
  return (
    <Card title={<span className="row" style={{ gap: 8 }}><Wand2 size={16} color="var(--brand-2)" />Generate from template</span>}>
      <div className="form-grid">
        <label className="field">Document<select className="input" value={f.purpose} onChange={(e) => setF({ ...f, purpose: e.target.value })}>{meta?.purposes.map((p) => <option key={p} value={p}>{nice(p)}</option>)}</select></label>
        <label className="field">Format<select className="input" value={f.format} onChange={(e) => setF({ ...f, format: e.target.value, template_id: '' })}>{['pptx', 'docx', 'xlsx', 'pdf'].map((x) => <option key={x}>{x}</option>)}</select></label>
        <label className="field">Template<select className="input" value={f.template_id} onChange={(e) => setF({ ...f, template_id: e.target.value })}>
          <option value="">PMO default for this purpose</option>{opts.map((t) => <option key={t.id} value={t.id}>{t.name}{t.inherited ? ` (${t.pmo})` : ''}</option>)}</select></label>
        {f.format === 'pptx' ? (
          <label className="field">Fill mode<select className="input" value={f.mode} onChange={(e) => setF({ ...f, mode: e.target.value })}>
            <option value="auto">Auto (tokens if present, else map slides)</option><option value="tokens">Tokens only</option><option value="mapped">Clone my sample slides by role</option><option value="layouts">Use master layouts</option></select></label>
        ) : <div />}
        {f.format !== 'pdf' && <label className="switch"><input type="checkbox" checked={f.pdf} onChange={(e) => setF({ ...f, pdf: e.target.checked })} />Also convert to PDF</label>}
      </div>
      <div className="row" style={{ marginTop: 14 }}><button className="btn primary" disabled={busy} onClick={go}><Play size={15} />{busy ? 'Building…' : 'Generate'}</button></div>
      <AnimatePresence>
        {doc && (
          <motion.div initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: 'auto' }} style={{ marginTop: 16, overflow: 'hidden' }}>
            <div className="row spread" style={{ marginBottom: 10 }}>
              <div><b>{doc.title}</b><div className="small muted">{reportLine(doc.report)}</div></div>
              <button className="btn" onClick={() => download(doc.download)}><Download size={15} />Download</button>
            </div>
            <Previews url={`/api/documents/${doc.id}/previews`} />
          </motion.div>
        )}
      </AnimatePresence>
    </Card>
  )
}

function reportLine(r) {
  if (!r) return ''
  const bits = []
  if (r.mode) bits.push(`mode ${r.mode}`)
  if (r.slides_out) bits.push(`${r.slides_out} slides`)
  if (r.template?.name) bits.push(`template “${r.template.name}”`)
  if (r.missing?.length) bits.push(`${r.missing.length} unknown tokens left blank`)
  return bits.join(' · ')
}

export function DocumentsPanel({ pmoId, projectId, refreshKey }) {
  const q = projectId ? `project_id=${projectId}` : pmoId ? `pmo_id=${pmoId}` : ''
  const { data } = useLoad(() => api.get(`/api/documents?${q}`), [q, refreshKey])
  const [view, setView] = useState(null)
  return (
    <Card title="Generated documents">
      {!data?.length ? <Empty icon={FileText} title="Nothing generated yet" /> : data.map((d) => (
        <div key={d.id} className="list-item">
          <FmtBadge f={d.file_format} />
          <div style={{ flex: 1, minWidth: 0 }}><div style={{ fontWeight: 600, fontSize: 13.5 }}>{d.title}</div><div className="small muted">{fmtDateTime(d.created_at)} · {reportLine(d.report)}</div></div>
          <button className="btn sm" onClick={() => setView(d)}>Preview</button>
          <button className="btn sm" onClick={() => download(d.download)}><Download size={14} /></button>
        </div>
      ))}
      <Modal open={!!view} onClose={() => setView(null)} wide title={view?.title}>{view && <Previews url={`/api/documents/${view.id}/previews`} />}</Modal>
    </Card>
  )
}

// ------------------------------------------------------------------ SOP / SOW knowledge
const DOC_TYPES = [['SOP', 'Standard operating procedure'], ['SOW', 'Statement of work'], ['CONTRACT', 'Contract / MSA'], ['POLICY', 'Policy / guideline']]

export function UploadKnowledge({ pmoId, projectId, open, onClose, onDone, defaultType = 'SOP' }) {
  const toast = useToast()
  const [file, setFile] = useState(null)
  const [f, setF] = useState({ doc_type: defaultType, title: '', category: 'Governance', version: '1.0' })
  const [busy, setBusy] = useState(false)
  useEffect(() => { if (open) setF((s) => ({ ...s, doc_type: defaultType })) }, [open, defaultType])
  const submit = async () => {
    setBusy(true)
    const fd = new FormData()
    fd.append('file', file)
    Object.entries(f).forEach(([k, v]) => fd.append(k, v))
    if (projectId) fd.append('project_id', projectId)
    try { const d = await api.form(`/api/pmos/${pmoId}/knowledge`, fd); toast(`${d.doc_type} indexed: the bot now follows it`); onDone?.(d); onClose() }
    catch (e) { toast(e.message, 'error') } finally { setBusy(false) }
  }
  return (
    <Modal open={open} onClose={onClose} title={projectId ? 'Upload project SOP / SOW' : 'Upload SOP / SOW'}
      footer={<><button className="btn" onClick={onClose}>Cancel</button><button className="btn primary" disabled={!file || busy} onClick={submit}><Upload size={15} />{busy ? 'Reading & analysing…' : 'Upload'}</button></>}>
      <div className="col" style={{ gap: 14 }}>
        <div className="grid g2">{DOC_TYPES.map(([k, l]) => (
          <div key={k} className={`type-card ${f.doc_type === k ? 'sel' : ''}`} onClick={() => setF({ ...f, doc_type: k })} style={{ padding: 12 }}><b>{k}</b><div className="small muted">{l}</div></div>
        ))}</div>
        <Dropzone accept=".pdf,.docx,.txt,.md,.pptx,.xlsx" onFile={(x) => { setFile(x); setF((s) => ({ ...s, title: s.title || x.name.replace(/\.[^.]+$/, '') })) }} hint="PDF, Word, text, PowerPoint or Excel" />
        <div className="form-grid">
          <label className="field">Title<input className="input" value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} /></label>
          <label className="field">Version<input className="input" value={f.version} onChange={(e) => setF({ ...f, version: e.target.value })} /></label>
        </div>
      </div>
    </Modal>
  )
}

export function KnowledgeDetail({ id, onClose, onChanged }) {
  const toast = useToast()
  const [d, setD] = useState(null)
  useEffect(() => { if (id) { setD(null); api.get(`/api/knowledge/${id}`).then(setD) } }, [id])
  const apply = async () => {
    try { const r = await api.post(`/api/knowledge/${id}/apply`); const c = r.created; toast(`Plan updated: ${c.milestones} milestones, ${c.actions} actions, ${c.assumptions} assumptions, ${c.risks} risks`); setD({ ...d, applied: true }); onChanged?.() }
    catch (e) { toast(e.message, 'error') }
  }
  const retire = async () => { await api.del(`/api/knowledge/${id}`); toast('Document retired'); onChanged?.(); onClose() }
  const a = d?.analysis || {}
  const list = (title, xs) => xs?.length > 0 && <div><h4 style={{ margin: '12px 0 6px' }}>{title}</h4><ul style={{ margin: 0, paddingLeft: 18, fontSize: 13.5 }}>{xs.map((x, i) => <li key={i}>{typeof x === 'string' ? x : x.rule ? <>{x.rule} {x.mandatory && <Badge>mandatory</Badge>}</> : x.activity ? `${x.activity} · ${x.frequency}` : `${x.name}${x.due || x.date ? ` (${fmtDate(x.due || x.date)})` : ''}`}</li>)}</ul></div>
  return (
    <Modal open={!!id} onClose={onClose} wide title={d?.title || 'Document'}
      footer={d && <>
        <button className="btn danger" onClick={retire}><Trash2 size={15} />Retire</button>
        <button className="btn" onClick={() => download(`/api/knowledge/${id}/download`)}><Download size={15} />Original</button>
        {d.doc_type === 'SOW' && d.project_id && <button className="btn primary" onClick={apply} disabled={d.applied}><Wand2 size={15} />{d.applied ? 'Applied to plan' : 'Run the project by this SOW'}</button>}
      </>}>
      {!d ? <Loading rows={1} /> : (
        <div className="grid g3">
          <div className="span2">
            <div className="row wrap" style={{ marginBottom: 8 }}><Badge>{d.doc_type}</Badge><Badge>v{d.version}</Badge><Badge>{a.engine === 'llm' ? 'Analysed by Claude' : 'Rule-based analysis'}</Badge></div>
            {a.summary && <p style={{ fontSize: 14, lineHeight: 1.55 }}>{a.summary}</p>}
            {d.doc_type === 'SOW' ? <>
              {list('In scope', a.scope)}{list('Out of scope', a.out_of_scope)}{list('Deliverables', a.deliverables)}{list('Milestones', a.milestones)}
              {list('Acceptance criteria', a.acceptance)}{list('Assumptions', a.assumptions)}{list('SLAs', a.slas)}{list('Governance', a.governance)}
            </> : <>
              {list('Rules the bot enforces', a.rules)}{list('Cadence', a.cadences)}{list('Approvals', a.approvals)}{list('Escalation path', a.escalation)}{list('Templates referenced', a.templates)}
            </>}
          </div>
          <div className="col">
            {d.doc_type === 'SOW' && <Card title="Contract">
              <dl className="kv" style={{ gridTemplateColumns: '90px 1fr' }}><dt>Value</dt><dd>{a.contract_value || '—'}</dd><dt>Start</dt><dd>{fmtDate(a.start_date)}</dd><dt>End</dt><dd>{fmtDate(a.end_date)}</dd><dt>Client</dt><dd>{a.client || '—'}</dd></dl>
            </Card>}
            {d.drift?.length > 0 && <Card title="Drift vs. plan">{d.drift.map((x, i) => <div key={i} className="small" style={{ padding: '5px 0', borderBottom: '1px dashed var(--line)' }}>{x}</div>)}</Card>}
            <Card title="Text preview"><div className="small muted" style={{ whiteSpace: 'pre-wrap', maxHeight: 260, overflow: 'auto' }}>{d.text_preview}</div></Card>
          </div>
        </div>
      )}
    </Modal>
  )
}

export function KnowledgePanel({ pmoId, projectId, title = 'SOPs, SOWs & policies' }) {
  const { can } = useAuth()
  const q = projectId ? `?project_id=${projectId}` : ''
  const { data, reload } = useLoad(() => api.get(`/api/pmos/${pmoId}/knowledge${q}`), [pmoId, projectId])
  const [open, setOpen] = useState(null)
  const [up, setUp] = useState(null)
  const manage = can('sop.manage', pmoId)
  return (
    <Card title={title} action={manage && <div className="row">
      <button className="btn sm" onClick={() => setUp('SOP')}><Upload size={14} />SOP</button>
      {projectId && <button className="btn primary sm" onClick={() => setUp('SOW')}><Upload size={14} />SOW</button>}
    </div>}>
      {!data?.length ? <Empty icon={BookOpen} title="No documents yet">Upload an SOP or SOW and the bot will act as this PMO by it.</Empty> : data.filter((d) => d.doc_type !== 'COMPLIANCE').map((d) => (
        <div key={d.id} className="list-item" style={{ cursor: 'pointer' }} onClick={() => setOpen(d.id)}>
          <span className="node-type" style={{ background: d.doc_type === 'SOW' ? PMO_COLORS.PROJECT : d.doc_type === 'SOP' ? PMO_COLORS.ACCOUNT : PMO_COLORS.DEV }}>{d.doc_type}</span>
          <div style={{ flex: 1, minWidth: 0 }}><div style={{ fontWeight: 600, fontSize: 13.5 }}>{d.title}</div><div className="small muted">v{d.version} · {d.inherited ? 'inherited from parent PMO' : d.project_id ? 'project document' : 'PMO-wide'} · {fmtDate(d.created_at)}</div></div>
          {d.applied && <Badge color="var(--green)">Applied</Badge>}
        </div>
      ))}
      <KnowledgeDetail id={open} onClose={() => setOpen(null)} onChanged={reload} />
      <UploadKnowledge pmoId={pmoId} projectId={projectId} open={!!up} defaultType={up || 'SOP'} onClose={() => setUp(null)} onDone={(d) => { reload(); setOpen(d.id) }} />
    </Card>
  )
}
