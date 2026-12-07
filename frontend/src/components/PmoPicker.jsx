import { useEffect, useState } from 'react'
import { api } from '../lib/api'
import { useAuth } from '../lib/auth'

/** Select a PMO the user holds `perm` on; remembers the choice per page. */
export function usePmoPick(perm, key) {
  const { can } = useAuth()
  const [pmos, setPmos] = useState([])
  const [id, setId] = useState(() => Number(localStorage.getItem(`pick_${key}`)) || null)
  useEffect(() => {
    api.get('/api/pmos').then((all) => {
      const ok = all.filter((p) => can(perm, p.id))
      setPmos(ok)
      if (!ok.find((p) => p.id === id)) setId(ok[0]?.id || null)
    })
  }, [])
  const set = (v) => { setId(v); localStorage.setItem(`pick_${key}`, v) }
  return { pmos, id, set }
}

export default function PmoPicker({ pick }) {
  return (
    <select className="input" style={{ width: 'auto', minWidth: 260 }} value={pick.id || ''} onChange={(e) => pick.set(Number(e.target.value))}>
      {pick.pmos.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
    </select>
  )
}
