const BASE = import.meta.env.VITE_API_BASE || ''

export function getToken() { return localStorage.getItem('pmo_token') }
export function setToken(t) { t ? localStorage.setItem('pmo_token', t) : localStorage.removeItem('pmo_token') }

async function request(method, path, body, isForm) {
  const headers = {}
  const t = getToken()
  if (t) headers.Authorization = `Bearer ${t}`
  if (body && !isForm) headers['Content-Type'] = 'application/json'
  const res = await fetch(BASE + path, { method, headers, body: isForm ? body : body ? JSON.stringify(body) : undefined })
  if (res.status === 401 && path !== '/api/auth/login') {
    setToken(null)
    window.location.href = '/login'
    throw new Error('Session expired')
  }
  const ct = res.headers.get('content-type') || ''
  const data = ct.includes('json') ? await res.json() : await res.text()
  if (!res.ok) throw new Error(typeof data === 'object' ? (data.detail?.toString?.() || JSON.stringify(data.detail)) : data)
  return data
}

export const api = {
  get: (p) => request('GET', p),
  post: (p, b) => request('POST', p, b),
  put: (p, b) => request('PUT', p, b),
  patch: (p, b) => request('PATCH', p, b),
  del: (p) => request('DELETE', p),
  form: (p, fd, method = 'POST') => request(method, p, fd, true),
}

/** Authenticated download: fetch as blob and save with the server's file name. */
export async function download(path) {
  const res = await fetch(BASE + path, { headers: { Authorization: `Bearer ${getToken()}` } })
  if (!res.ok) throw new Error('Download failed')
  const blob = await res.blob()
  const cd = res.headers.get('content-disposition') || ''
  const m = /filename\*?=(?:UTF-8'')?"?([^";]+)"?/i.exec(cd)
  const name = m ? decodeURIComponent(m[1]) : path.split('/').pop()
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = name
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 2000)
}

export const money = (v) => v == null ? '—' : Math.abs(v) >= 1e6 ? `$${(v / 1e6).toFixed(2)}M` : Math.abs(v) >= 1e3 ? `$${(v / 1e3).toFixed(0)}K` : `$${Math.round(v)}`
export const fmtDate = (s) => s ? new Date(s).toLocaleDateString(undefined, { day: '2-digit', month: 'short', year: 'numeric' }) : '—'
export const fmtDateTime = (s) => s ? new Date(s).toLocaleString(undefined, { weekday: 'short', day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' }) : '—'
export const RAG = { G: 'Green', A: 'Amber', R: 'Red' }
export const PMO_COLORS = { EPMO: '#0b1730', INFRA: '#2f6db5', DEV: '#7b5cff', ACCOUNT: '#0e7c86', PROJECT: '#e0622d', TEAM: '#22a06b' }
