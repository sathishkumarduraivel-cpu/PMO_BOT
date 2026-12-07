import { AnimatePresence, animate, motion, useMotionValue, useTransform } from 'framer-motion'
import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react'
import { AlertTriangle, CheckCircle2, UploadCloud, X } from 'lucide-react'
import { RAG } from '../lib/api'

export const pageMotion = {
  initial: { opacity: 0, y: 14 },
  animate: { opacity: 1, y: 0, transition: { duration: .32, ease: [.2, .8, .2, 1] } },
}
export const stagger = { animate: { transition: { staggerChildren: .05 } } }
export const item = { initial: { opacity: 0, y: 12 }, animate: { opacity: 1, y: 0, transition: { duration: .35, ease: [.2, .8, .2, 1] } } }

export function Page({ title, subtitle, crumbs, actions, children }) {
  return (
    <motion.div {...pageMotion}>
      <div className="page-head">
        <div>
          {crumbs && <div className="crumbs">{crumbs}</div>}
          <h1>{title}</h1>
          {subtitle && <div className="muted" style={{ marginTop: 6 }}>{subtitle}</div>}
        </div>
        <div className="row wrap">{actions}</div>
      </div>
      {children}
    </motion.div>
  )
}

export function Card({ title, action, children, className = '', onClick, style }) {
  return (
    <motion.div variants={item} className={`card ${onClick ? 'hover' : ''} ${className}`} onClick={onClick} style={style}>
      {(title || action) && <div className="card-head"><h3>{title}</h3>{action}</div>}
      {children}
    </motion.div>
  )
}

export function Grid({ cols = 3, children, style }) {
  return <motion.div className={`grid g${cols}`} variants={stagger} initial="initial" animate="animate" style={style}>{children}</motion.div>
}

export function AnimatedNumber({ value, format = (v) => Math.round(v).toLocaleString() }) {
  const mv = useMotionValue(0)
  const text = useTransform(mv, (v) => format(v))
  useEffect(() => { const c = animate(mv, Number(value) || 0, { duration: 1.1, ease: [.2, .8, .2, 1] }); return c.stop }, [value])
  return <motion.span>{text}</motion.span>
}

export function Kpi({ icon: Icon, label, value, format, sub, tone }) {
  return (
    <Card>
      <div className="row spread">
        <div className="kpi">
          <span className="label">{label}</span>
          <span className="value" style={tone ? { color: tone } : null}>
            {typeof value === 'number' ? <AnimatedNumber value={value} format={format} /> : value}
          </span>
          {sub && <span className="sub">{sub}</span>}
        </div>
        {Icon && <div className="kpi-icon"><Icon size={19} /></div>}
      </div>
    </Card>
  )
}

export const Rag = ({ v, word = true }) => v ? <span className={`rag ${v}`}>{word ? RAG[v] || v : ''}</span> : <span className="muted">—</span>
export const Badge = ({ children, color, bg }) => <span className="badge" style={{ color, background: bg }}>{children}</span>

export function Progress({ value, tone }) {
  const t = tone || (value >= 85 ? 'good' : value >= 60 ? '' : value >= 40 ? 'warn' : 'bad')
  return <div className={`bar ${t}`}><motion.div initial={{ width: 0 }} animate={{ width: `${Math.min(100, value || 0)}%` }} transition={{ duration: .9, ease: [.2, .8, .2, 1] }} /></div>
}

export function Tabs({ tabs, value, onChange }) {
  return (
    <div className="tabs">
      {tabs.map((t) => (
        <button key={t.key} className={`tab ${value === t.key ? 'active' : ''}`} onClick={() => onChange(t.key)}>
          {value === t.key && <motion.div layoutId="tab-pill" className="tab-pill" transition={{ type: 'spring', stiffness: 420, damping: 34 }} />}
          <span>{t.icon && <t.icon size={15} />}{t.label}</span>
        </button>
      ))}
    </div>
  )
}

export function Modal({ open, onClose, title, children, wide, footer }) {
  return (
    <AnimatePresence>
      {open && (
        <motion.div className="overlay" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onMouseDown={onClose}>
          <motion.div className={`modal ${wide ? 'wide' : ''}`} initial={{ y: 30, scale: .97, opacity: 0 }} animate={{ y: 0, scale: 1, opacity: 1 }}
            exit={{ y: 20, opacity: 0 }} transition={{ type: 'spring', stiffness: 320, damping: 30 }} onMouseDown={(e) => e.stopPropagation()}>
            <div className="row spread" style={{ marginBottom: 16 }}>
              <h2>{title}</h2>
              <button className="btn ghost sm" onClick={onClose}><X size={16} /></button>
            </div>
            {children}
            {footer && <div className="row" style={{ justifyContent: 'flex-end', marginTop: 18 }}>{footer}</div>}
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  )
}

export function Empty({ icon: Icon, title, children }) {
  return <div className="empty">{Icon && <Icon size={34} style={{ opacity: .45 }} />}<div style={{ fontWeight: 700, marginTop: 8, color: 'var(--ink-2)' }}>{title}</div><div className="small" style={{ marginTop: 4 }}>{children}</div></div>
}

export const Skeleton = ({ h = 120, style }) => <div className="skeleton" style={{ height: h, ...style }} />

export function Loading({ rows = 3 }) {
  return <div className="col">{Array.from({ length: rows }).map((_, i) => <Skeleton key={i} h={i === 0 ? 110 : 220} />)}</div>
}

export function Dropzone({ accept, onFile, label = 'Drop a file here or click to browse', hint }) {
  const ref = useRef()
  const [drag, setDrag] = useState(false)
  const [name, setName] = useState('')
  const take = (f) => { if (f) { setName(f.name); onFile(f) } }
  return (
    <div className={`dropzone ${drag ? 'drag' : ''}`} onClick={() => ref.current.click()}
      onDragOver={(e) => { e.preventDefault(); setDrag(true) }} onDragLeave={() => setDrag(false)}
      onDrop={(e) => { e.preventDefault(); setDrag(false); take(e.dataTransfer.files[0]) }}>
      <input ref={ref} type="file" accept={accept} hidden onChange={(e) => take(e.target.files[0])} />
      <motion.div animate={{ y: drag ? -4 : 0 }}><UploadCloud size={30} color="var(--brand)" /></motion.div>
      <div style={{ fontWeight: 700, marginTop: 6 }}>{name || label}</div>
      {hint && <div className="small muted" style={{ marginTop: 4 }}>{hint}</div>}
    </div>
  )
}

// ---------------------------------------------------------------- toasts
const ToastCtx = createContext(() => {})
export function ToastProvider({ children }) {
  const [items, setItems] = useState([])
  const push = useCallback((text, kind = 'ok') => {
    const id = Math.random()
    setItems((x) => [...x, { id, text, kind }])
    setTimeout(() => setItems((x) => x.filter((i) => i.id !== id)), 3800)
  }, [])
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div className="toasts">
        <AnimatePresence>
          {items.map((t) => (
            <motion.div key={t.id} className={`toast ${t.kind}`} initial={{ y: 30, opacity: 0, scale: .95 }} animate={{ y: 0, opacity: 1, scale: 1 }} exit={{ y: 10, opacity: 0 }}>
              {t.kind === 'error' ? <AlertTriangle size={16} /> : <CheckCircle2 size={16} />}{t.text}
            </motion.div>
          ))}
        </AnimatePresence>
      </div>
    </ToastCtx.Provider>
  )
}
export const useToast = () => useContext(ToastCtx)

/** Small hook for loading API data with refresh. */
export function useLoad(fn, deps = []) {
  const [state, setState] = useState({ data: null, loading: true, error: null })
  const run = useCallback(async () => {
    setState((s) => ({ ...s, loading: true }))
    try { setState({ data: await fn(), loading: false, error: null }) } catch (e) { setState({ data: null, loading: false, error: e.message }) }
  }, deps) // eslint-disable-line
  useEffect(() => { run() }, [run])
  return { ...state, reload: run }
}

export function ErrorBox({ error }) {
  return error ? <div className="card" style={{ borderColor: '#f3c2c2', color: 'var(--red)' }}><AlertTriangle size={16} /> {error}</div> : null
}

export function Md({ text }) {
  // tiny markdown: **bold**, *italic*, bullet lines, links [x](y)
  const lines = (text || '').split('\n')
  const fmt = (s) => s.split(/(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`)/g).map((p, i) =>
    p.startsWith('**') ? <b key={i}>{p.slice(2, -2)}</b> : p.startsWith('*') && p.length > 2 ? <i key={i}>{p.slice(1, -1)}</i> :
      p.startsWith('`') ? <span key={i} className="code">{p.slice(1, -1)}</span> : p)
  const out = []
  let list = []
  const flush = () => { if (list.length) { out.push(<ul key={out.length}>{list.map((l, i) => <li key={i}>{fmt(l)}</li>)}</ul>); list = [] } }
  lines.forEach((l) => {
    const m = l.match(/^\s*[-•]\s+(.*)/)
    if (m) list.push(m[1]); else { flush(); out.push(<div key={out.length}>{fmt(l) || ' '}</div>) }
  })
  flush()
  return <>{out}</>
}
