import { AnimatePresence, motion } from 'framer-motion'
import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Check, ExternalLink, Mic, PlayCircle, Send, Sparkles, Square, Volume2, VolumeX, X } from 'lucide-react'
import { api, download } from '../lib/api'
import { useAuth } from '../lib/auth'
import { Md, useToast } from './ui'

export const LANGS = [
  ['en', 'English', 'en-IN'], ['ta', 'தமிழ்', 'ta-IN'], ['hi', 'हिन्दी', 'hi-IN'], ['te', 'తెలుగు', 'te-IN'], ['kn', 'ಕನ್ನಡ', 'kn-IN'],
  ['ml', 'മലയാളം', 'ml-IN'], ['mr', 'मराठी', 'mr-IN'], ['bn', 'বাংলা', 'bn-IN'], ['ar', 'العربية', 'ar-SA'], ['fr', 'Français', 'fr-FR'],
  ['de', 'Deutsch', 'de-DE'], ['es', 'Español', 'es-ES'], ['ja', '日本語', 'ja-JP'], ['zh-Hans', '中文', 'zh-CN'],
]
const SPEECH = Object.fromEntries(LANGS.map(([k, , s]) => [k, s]))

const SUGGESTIONS = [
  'What can you do?',
  'What is the status of Patient Portal 2.0 and are any React developers free?',
  'Who is on the bench?',
  'Generate the status deck for Patient Portal 2.0',
]

// Guided self-demo: the bot walks the user through the app, navigating as it explains.
const TOUR = {
  en: [
    ['/', 'This is the **EPMO dashboard**: RAG, budget, risks, milestones and compliance for every account, PMO and project you can see.'],
    ['/hierarchy', 'The **PMO hierarchy**: create account, project or team PMOs under the EPMO. Roles granted on a PMO apply to everything below it.'],
    ['/projects/new', '**New project**: pick the project type and I pre-select the right compliance packs (HIPAA, PCI DSS, SOX…). Upload the SOW and I build the plan from it.'],
    ['/templates', 'The **Template studio**: upload your own PowerPoint, Word, Excel or PDF template and I fill it, keeping your design exactly.'],
    ['/resources', '**Resources & RRF**: see who is free, raise a request and I rank the best matches for the resource manager to approve.'],
    [null, 'Ask me anything, in your language, by typing or with the 🎤 mic. Anything that changes data waits for your **Approve**. Try: *"status of Patient Portal 2.0"*.'],
  ],
  ta: [
    ['/', 'இது **EPMO டாஷ்போர்டு**: நீங்கள் பார்க்கக்கூடிய எல்லா கணக்குகள், PMOக்கள், திட்டங்களின் RAG நிலை, பட்ஜெட், அபாயங்கள், இணக்கம் ஒரே இடத்தில்.'],
    ['/hierarchy', '**PMO படிநிலை**: EPMO கீழ் கணக்கு, திட்டம், குழு PMOக்களை உருவாக்கலாம். ஒரு PMOவில் கொடுக்கப்பட்ட பங்குகள் அதன் கீழ் உள்ள எல்லாவற்றுக்கும் பொருந்தும்.'],
    ['/projects/new', '**புதிய திட்டம்**: திட்ட வகையைத் தேர்ந்தெடுத்தால் HIPAA, PCI DSS போன்ற இணக்கத் தொகுப்புகளை நான் முன்பே தேர்வு செய்வேன். SOW-ஐப் பதிவேற்றினால் அதிலிருந்து திட்டத்தை உருவாக்குவேன்.'],
    ['/templates', '**டெம்ப்ளேட் ஸ்டுடியோ**: உங்கள் சொந்த PowerPoint, Word, Excel அல்லது PDF டெம்ப்ளேட்டைப் பதிவேற்றுங்கள்; அதே வடிவமைப்பில் நான் நிரப்புவேன்.'],
    ['/resources', '**வளங்கள் & RRF**: யார் கிடைக்கிறார்கள் என்று பாருங்கள், கோரிக்கை எழுப்புங்கள்; பொருத்தமானவர்களை நான் பரிந்துரைப்பேன்.'],
    [null, 'தட்டச்சு செய்தோ 🎤 மைக் மூலமோ உங்கள் மொழியில் என்னிடம் எதையும் கேளுங்கள். தரவை மாற்றும் செயல்கள் உங்கள் **ஒப்புதலுக்குப்** பிறகே நடக்கும்.'],
  ],
  hi: [
    ['/', 'यह **EPMO डैशबोर्ड** है: आपके सभी अकाउंट, PMO और प्रोजेक्ट का RAG स्टेटस, बजट, जोखिम, माइलस्टोन और कम्प्लायंस एक जगह।'],
    ['/hierarchy', '**PMO पदानुक्रम**: EPMO के नीचे अकाउंट, प्रोजेक्ट और टीम PMO बनाएँ। किसी PMO पर दी गई भूमिकाएँ उसके नीचे सब पर लागू होती हैं।'],
    ['/projects/new', '**नया प्रोजेक्ट**: प्रोजेक्ट का प्रकार चुनें, मैं HIPAA, PCI DSS जैसे सही कम्प्लायंस पैक पहले से चुन दूँगा। SOW अपलोड करें, मैं उससे प्लान बना दूँगा।'],
    ['/templates', '**टेम्पलेट स्टूडियो**: अपना PowerPoint, Word, Excel या PDF टेम्पलेट अपलोड करें; मैं उसी डिज़ाइन में भर दूँगा।'],
    ['/resources', '**संसाधन और RRF**: देखें कौन उपलब्ध है, अनुरोध बनाएँ; मैं सबसे सही लोगों का सुझाव दूँगा।'],
    [null, 'टाइप करके या 🎤 माइक से अपनी भाषा में मुझसे कुछ भी पूछें। डेटा बदलने वाले काम आपकी **मंज़ूरी** के बाद ही होते हैं।'],
  ],
}

function Orb({ open, busy, onClick }) {
  const [hover, setHover] = useState(false)
  const speed = busy ? 1.1 : 3.6
  return (
    <motion.button className="orb-wrap" onClick={onClick} onHoverStart={() => setHover(true)} onHoverEnd={() => setHover(false)}
      whileTap={{ scale: .9 }} aria-label="Open the PMO assistant">
      <motion.div className="orb-glow" animate={{ opacity: [.45, .95, .45], scale: [.9, 1.15, .9] }} transition={{ duration: speed, repeat: Infinity, ease: 'easeInOut' }} />
      {[0, 1].map((i) => (
        <motion.div key={i} className="orb-ring" animate={{ scale: [1, 1.7], opacity: [.6, 0] }} transition={{ duration: speed, repeat: Infinity, delay: i * speed / 2, ease: 'easeOut' }} />
      ))}
      <motion.div className="orb" animate={{ scale: [1, 1.07, 1] }} transition={{ duration: speed, repeat: Infinity, ease: 'easeInOut' }}>
        <motion.div className="swirl" animate={{ rotate: 360 }} transition={{ duration: busy ? 2 : 8, repeat: Infinity, ease: 'linear' }} />
        <div className="core" />
      </motion.div>
      <div className="orb-icon">
        <AnimatePresence mode="wait" initial={false}>
          <motion.span key={open ? 'x' : 's'} initial={{ rotate: -90, opacity: 0 }} animate={{ rotate: 0, opacity: 1 }} exit={{ rotate: 90, opacity: 0 }}>
            {open ? <X size={24} /> : <Sparkles size={24} />}
          </motion.span>
        </AnimatePresence>
      </div>
      <AnimatePresence>{hover && !open && <motion.div className="orb-tip" initial={{ opacity: 0, x: 8 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0 }}>Ask the PMO bot</motion.div>}</AnimatePresence>
    </motion.button>
  )
}

export default function Bot() {
  const { me } = useAuth()
  const toast = useToast()
  const nav = useNavigate()
  const [open, setOpen] = useState(false)
  const [msgs, setMsgs] = useState([])
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [lang, setLang] = useState(localStorage.getItem('pmo_bot_lang') || me.preferred_language || 'en')
  const [listening, setListening] = useState(false)
  const [speak, setSpeak] = useState(localStorage.getItem('pmo_bot_speak') === '1')
  const [touring, setTouring] = useState(false)
  const conv = useRef(localStorage.getItem('pmo_conv') || `c-${me.id}-${Date.now()}`)
  const body = useRef()
  const rec = useRef(null)
  const tourStop = useRef(false)
  const SR = typeof window !== 'undefined' && (window.SpeechRecognition || window.webkitSpeechRecognition)

  useEffect(() => {
    localStorage.setItem('pmo_conv', conv.current)
    api.get(`/api/bot/history/${conv.current}`).then((h) => setMsgs(h.map((m) => ({
      role: m.role, content: m.content, actions: m.meta?.actions || [], links: m.meta?.links || [],
    })))).catch(() => {})
  }, [])
  useEffect(() => { body.current?.scrollTo({ top: 1e6, behavior: 'smooth' }) }, [msgs, busy, open])
  useEffect(() => { localStorage.setItem('pmo_bot_lang', lang) }, [lang])
  useEffect(() => { localStorage.setItem('pmo_bot_speak', speak ? '1' : '0'); if (!speak) window.speechSynthesis?.cancel() }, [speak])

  const say = (t) => {
    if (!speak || !window.speechSynthesis) return
    const u = new SpeechSynthesisUtterance(t.replace(/[*_`#>]/g, '').replace(/\[(.*?)\]\(.*?\)/g, '$1'))
    u.lang = SPEECH[lang] || 'en-IN'
    window.speechSynthesis.cancel(); window.speechSynthesis.speak(u)
  }

  const send = async (t = text) => {
    if (!t.trim() || busy) return
    setText('')
    setMsgs((m) => [...m, { role: 'user', content: t }])
    setBusy(true)
    try {
      const r = await api.post('/api/bot/chat', { message: t, conversation_id: conv.current, language: lang })
      setMsgs((m) => [...m, { role: 'assistant', content: r.reply, actions: r.actions, links: r.links, engine: r.engine }])
      say(r.reply)
    } catch (e) {
      setMsgs((m) => [...m, { role: 'assistant', content: `Sorry, that failed: ${e.message}` }])
    } finally { setBusy(false) }
  }

  const listen = () => {
    if (!SR) { toast('Voice input needs Chrome or Edge', 'error'); return }
    if (listening) { rec.current?.stop(); return }
    const r = new SR()
    r.lang = SPEECH[lang] || 'en-IN'
    r.interimResults = true
    r.onresult = (e) => {
      const said = Array.from(e.results).map((x) => x[0].transcript).join('')
      setText(said)
      if (e.results[e.results.length - 1].isFinal) { r.stop(); send(said) }
    }
    r.onend = () => setListening(false)
    r.onerror = () => setListening(false)
    rec.current = r
    setListening(true)
    r.start()
  }

  const tour = async () => {
    if (touring) { tourStop.current = true; return }
    tourStop.current = false
    setTouring(true)
    const steps = TOUR[lang] || TOUR.en
    const wait = (ms) => new Promise((res) => setTimeout(res, ms))
    for (let i = 0; i < steps.length && !tourStop.current; i++) {
      const [to, line] = steps[i]
      if (to) nav(to)
      setBusy(true); await wait(700); setBusy(false)
      setMsgs((m) => [...m, { role: 'assistant', content: line, step: `${i + 1} / ${steps.length}` }])
      say(line)
      await wait(Math.max(3200, line.length * 45))
    }
    setTouring(false)
  }

  const decide = async (msgIdx, action, decision) => {
    try {
      const r = await api.post(`/api/bot/actions/${action.id}/${decision}`)
      setMsgs((m) => m.map((x, i) => i !== msgIdx ? x : { ...x, actions: x.actions.map((a) => a.id === action.id ? { ...a, status: r.status, result: r.result } : a) }))
      toast(r.status === 'EXECUTED' ? 'Done: ' + action.summary : `Action ${r.status.toLowerCase()}`, r.status === 'FAILED' ? 'error' : 'ok')
    } catch (e) { toast(e.message, 'error') }
  }

  const openLink = (l) => {
    if (l.href.startsWith('/api/')) download(l.href).catch((e) => toast(e.message, 'error'))
    else { nav(l.href); setOpen(false) }
  }

  const reset = () => { tourStop.current = true; conv.current = `c-${me.id}-${Date.now()}`; localStorage.setItem('pmo_conv', conv.current); setMsgs([]) }

  return (
    <>
      <Orb open={open} busy={busy || listening} onClick={() => setOpen((o) => !o)} />
      <AnimatePresence>
        {open && (
          <motion.div className="bot-panel" initial={{ opacity: 0, y: 24, scale: .96 }} animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 16, scale: .97 }} transition={{ type: 'spring', stiffness: 340, damping: 30 }} style={{ transformOrigin: 'bottom right' }}>
            <div className="bot-head">
              <div className="logo-mark" style={{ width: 34, height: 34 }}><Sparkles size={17} /></div>
              <div style={{ flex: 1, minWidth: 0 }}><b>PMO Assistant</b><div className="small" style={{ color: '#8ea0c4' }}>Follows your SOPs, SOWs and role</div></div>
              <select value={lang} onChange={(e) => setLang(e.target.value)} title="Reply language">{LANGS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
              <button className="btn ghost sm" style={{ color: '#c9d4ea', padding: 5 }} title={speak ? 'Stop reading replies aloud' : 'Read replies aloud'} onClick={() => setSpeak(!speak)}>{speak ? <Volume2 size={16} /> : <VolumeX size={16} />}</button>
              <button className="btn ghost sm" style={{ color: '#c9d4ea', padding: 5 }} onClick={reset} title="New chat">New</button>
            </div>
            <div className="bot-body" ref={body}>
              {!msgs.length && (
                <div className="msg bot">
                  Hi {me.full_name.split(' ')[0]}! I can report status, find people, raise RRFs, book meetings, build decks from your templates and check compliance, in your language.
                  <div className="links"><button className="chip" onClick={tour}><PlayCircle size={13} />Show me a 30-second demo</button></div>
                </div>
              )}
              {msgs.map((m, i) => (
                <motion.div key={i} className={`msg ${m.role === 'user' ? 'user' : 'bot'}`} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}>
                  {m.step && <div className="tour-step">Demo {m.step}</div>}
                  {m.role === 'user' ? m.content : <Md text={m.content} />}
                  {m.actions?.map((a) => (
                    <div key={a.id} className="act">
                      <div className="small" style={{ fontWeight: 700, marginBottom: 6 }}>Needs your approval</div>
                      <div className="small">{a.summary}</div>
                      {a.status ? <div className="small" style={{ marginTop: 6, fontWeight: 700, color: a.status === 'EXECUTED' ? 'var(--green)' : 'var(--ink-3)' }}>{a.status}</div> : (
                        <div className="row" style={{ marginTop: 8 }}>
                          <button className="btn primary sm" onClick={() => decide(i, a, 'approve')}><Check size={14} />Approve</button>
                          <button className="btn sm" onClick={() => decide(i, a, 'reject')}>Reject</button>
                        </div>
                      )}
                    </div>
                  ))}
                  {m.links?.length > 0 && (
                    <div className="links">{m.links.map((l, j) => <button key={j} className="chip" onClick={() => openLink(l)}><ExternalLink size={12} />{l.label}</button>)}</div>
                  )}
                </motion.div>
              ))}
              {busy && <div className="msg bot typing"><span /><span /><span /></div>}
            </div>
            <div className="suggest">
              <button className={`chip ${touring ? 'selected' : ''}`} onClick={tour}>{touring ? <><Square size={11} />Stop demo</> : <><PlayCircle size={13} />Demo</>}</button>
              {!msgs.length && SUGGESTIONS.map((s) => <button key={s} className="chip" onClick={() => send(s)}>{s.length > 40 ? s.slice(0, 38) + '…' : s}</button>)}
            </div>
            <div className="bot-input">
              <button className={`btn mic ${listening ? 'on' : ''}`} onClick={listen} title={SR ? 'Speak' : 'Voice input needs Chrome or Edge'}><Mic size={16} /></button>
              <input className="input" placeholder={listening ? 'Listening…' : 'Type a message…'} value={text} onChange={(e) => setText(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && send()} />
              <button className="btn primary" onClick={() => send()} disabled={busy || !text.trim()}><Send size={16} /></button>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </>
  )
}
