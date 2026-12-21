// Marshrutlash: /mijoz, /yuk, /admin — oddiy History API router.
// /yuk: ruxsat tekshiruvi YukApp ichida (ruxsat yo'q bo'lsa qulflangan ekran chiqadi).
// /admin: faqat egasi. Server baribir tekshiradi; bu yerda UI uchun qo'shimcha to'siq.
import { useEffect, useState } from 'react'
import { api, errText } from './api'
import { ErrorState, Icon, Loading, Sprite } from './ui'
import MijozApp from './MijozApp'
import YukApp from './YukApp'
import AdminApp from './AdminApp'
import Home from './Home'

function usePath() {
  const [p, setP] = useState(window.location.pathname)
  useEffect(() => {
    const on = () => setP(window.location.pathname)
    window.addEventListener('popstate', on)
    return () => window.removeEventListener('popstate', on)
  }, [])
  return p
}

function OwnerOnly({ children }) {
  const [st, setSt] = useState({ loading: true, ok: false, error: null })

  useEffect(() => {
    let alive = true
    api
      .get('/api/me')
      .then((me) => {
        if (alive) setSt({ loading: false, ok: !!me.is_owner, error: null })
      })
      .catch((e) => {
        if (alive) setSt({ loading: false, ok: false, error: errText(e), status: e && e.status })
      })
    return () => {
      alive = false
    }
  }, [])

  if (st.loading) return <Loading />
  if (st.error) {
    if (st.status === 401) {
      return (
        <ErrorState
          title="Telegram orqali oching"
          text={st.error || "Admin panel faqat Telegram Mini App ichida ochiladi."}
          action={
            <a className="btn primary" href="https://t.me/briketborbot" target="_blank" rel="noreferrer">
              <Icon name="i-send" /> Telegramda ochish
            </a>
          }
        />
      )
    }
    return <ErrorState text={st.error} onRetry={() => window.location.reload()} />
  }
  if (!st.ok) {
    return (
      <div className="m-root">
        <div className="m-screen">
          <div className="m-body">
            <div className="note">Bu sahifa faqat egasi uchun.</div>
          </div>
        </div>
      </div>
    )
  }
  return children
}

// Android klaviatura ochilganda pastdagi .tabbar kiritilayotgan maydon ustiga chiqib qolmasligi uchun:
// matn maydoni fokusda bo'lsa body ga "kbd-open" qo'yiladi (CSS mobil ekranda .tabbar ni yashiradi).
function useKeyboardClass() {
  useEffect(() => {
    const SKIP = ['checkbox', 'radio', 'button', 'submit', 'reset', 'file', 'hidden', 'range', 'color', 'image']
    const isField = (el) => {
      if (!el || !el.tagName) return false
      const tag = el.tagName
      if (tag === 'TEXTAREA' || tag === 'SELECT') return !el.disabled
      if (tag === 'INPUT') return !el.disabled && !el.readOnly && !SKIP.includes(String(el.type || 'text').toLowerCase())
      return !!el.isContentEditable
    }
    let timer = null
    const onIn = (e) => {
      if (!isField(e.target)) return
      if (timer) { clearTimeout(timer); timer = null }
      document.body.classList.add('kbd-open')
    }
    const onOut = () => {
      if (timer) clearTimeout(timer)
      // Maydonlar orasida o'tishda miltillamasligi uchun kichik kechikish
      timer = setTimeout(() => {
        timer = null
        if (!isField(document.activeElement)) document.body.classList.remove('kbd-open')
      }, 120)
    }
    document.addEventListener('focusin', onIn)
    document.addEventListener('focusout', onOut)
    return () => {
      document.removeEventListener('focusin', onIn)
      document.removeEventListener('focusout', onOut)
      if (timer) clearTimeout(timer)
      document.body.classList.remove('kbd-open')
    }
  }, [])
}

export default function App() {
  const path = usePath()
  useKeyboardClass()
  let page
  if (path.startsWith('/mijoz')) page = <MijozApp />
  else if (path.startsWith('/yuk')) page = <YukApp />
  else if (path.startsWith('/admin')) page = <OwnerOnly><AdminApp /></OwnerOnly>
  else page = <Home />
  return (
    <>
      <Sprite />
      {page}
    </>
  )
}
