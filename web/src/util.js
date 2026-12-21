// Formatlash va yordamchi funksiyalar

export const fmt = (n) => {
  const v = Math.round(Number(n) || 0)
  return String(v).replace(/\B(?=(\d{3})+(?!\d))/g, ' ')
}

export const som = (n) => fmt(n) + " so'm"

export const mln = (n) => {
  const v = (Number(n) || 0) / 1e6
  const s = v.toFixed(1).replace('.', ',')
  return s.replace(',0', '')
}

const MONTHS = ['yanvar', 'fevral', 'mart', 'aprel', 'may', 'iyun', 'iyul', 'avgust', 'sentabr', 'oktabr', 'noyabr', 'dekabr']
const WEEKDAYS = ['yakshanba', 'dushanba', 'seshanba', 'chorshanba', 'payshanba', 'juma', 'shanba']

export function todayWord(d = new Date()) {
  return `${d.getDate()}-${MONTHS[d.getMonth()]}, ${WEEKDAYS[d.getDay()]}`
}

export function dmy(iso) {
  if (!iso) return '—'
  const [y, m, d] = iso.split('-')
  return `${d}.${m}.${y}`
}

export function dm(iso) {
  if (!iso) return ''
  const [, m, d] = iso.split('-')
  return `${d}.${m}`
}

// Vaqt zonasi: Asia/Tashkent (UTC+05:00), brauzer zonasidan qat'i nazar. Format: dd.mm.yyyy · HH:MM
const TASHKENT_DT = new Intl.DateTimeFormat('en-GB', {
  timeZone: 'Asia/Tashkent', day: '2-digit', month: '2-digit', year: 'numeric',
  hour: '2-digit', minute: '2-digit', hour12: false,
})
export function fmtDateTime(iso) {
  if (!iso) return ''
  const d = new Date(iso)
  if (isNaN(d)) return ''
  const parts = Object.fromEntries(TASHKENT_DT.formatToParts(d).map((x) => [x.type, x.value]))
  return `${parts.day}.${parts.month}.${parts.year} · ${parts.hour}:${parts.minute}`
}

// Bugungi sana — doim Asia/Tashkent (UTC+05:00) bo'yicha (server bilan bir xil),
// qurilma vaqt zonasi boshqacha bo'lsa ham.
const TASHKENT_DATE = new Intl.DateTimeFormat('en-GB', {
  timeZone: 'Asia/Tashkent', year: 'numeric', month: '2-digit', day: '2-digit',
})
export function todayInput() {
  try {
    const p = Object.fromEntries(TASHKENT_DATE.formatToParts(new Date()).map((x) => [x.type, x.value]))
    return `${p.year}-${p.month}-${p.day}`
  } catch (e) {
    const d = new Date()
    const p = (x) => String(x).padStart(2, '0')
    return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`
  }
}

export const ORDER_STATUS = {
  yangi: { label: 'Yangi', cls: 'blue' },
  qabul_qilindi: { label: 'Qabul qilindi', cls: 'amber' },
  yetkazilmoqda: { label: 'Yetkazilmoqda', cls: 'violet' },
  yetkazildi: { label: 'Yetkazildi', cls: 'green' },
  bekor: { label: 'Bekor qilindi', cls: 'red' },
}

export const orderStatus = (s) => ORDER_STATUS[s] || { label: s, cls: 'gray' }

export const BATCH_STATUS = {
  tayyorlashda: { label: 'Tayyorlashda', cls: 'blue' },
  qadoqlashda: { label: 'Qadoqlashda', cls: 'amber' },
  tayyor: { label: 'Tayyor', cls: 'green' },
}

export const batchStatus = (s) => BATCH_STATUS[s] || { label: s, cls: 'gray' }

// Qarz muddati: kunlar bo'yicha odam tilidagi izoh
export function daysWord(dl) {
  if (dl === null || dl === undefined) return { text: 'Muddat belgilanmagan', cls: 'gray' }
  if (dl < 0) {
    const n = Math.abs(dl)
    return { text: `${n} kun o'tdi`, cls: 'red' }
  }
  if (dl === 0) return { text: 'Bugun oxirgi kun', cls: 'amber' }
  if (dl <= 3) return { text: `${dl} kun qoldi`, cls: 'amber' }
  return { text: `${dl} kun qoldi`, cls: 'green' }
}

export async function copyText(t) {
  try {
    await navigator.clipboard.writeText(t)
    return true
  } catch (e) {
    /* fallback */
  }
  try {
    const ta = document.createElement('textarea')
    ta.value = t
    ta.style.position = 'fixed'
    ta.style.opacity = '0'
    document.body.appendChild(ta)
    ta.select()
    const ok = document.execCommand('copy')
    document.body.removeChild(ta)
    return ok
  } catch (e) {
    return false
  }
}

export async function shareText(t, title) {
  if (navigator.share) {
    try {
      await navigator.share({ text: t, title: title || 'Black Diamond' })
      return 'shared'
    } catch (e) {
      if (e && e.name === 'AbortError') return 'aborted'
    }
  }
  const ok = await copyText(t)
  return ok ? 'copied' : 'failed'
}

export const normPhone = (s) => String(s || '').replace(/\D/g, '')

export function initials(name) {
  return String(name || '')
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0].toUpperCase())
    .join('')
}

export function loadLS(key, fallback) {
  try {
    const v = localStorage.getItem(key)
    return v === null ? fallback : JSON.parse(v)
  } catch (e) {
    return fallback
  }
}

export function saveLS(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value))
  } catch (e) {
    /* ignore */
  }
}

// Savat: { productId: qty }
export function cartCount(cart) {
  return Object.values(cart || {}).reduce((a, b) => a + (Number(b) || 0), 0)
}

// Marshrutlash (History API)
export function navigate(to) {
  if (window.location.pathname === to) return
  // Telegram Mini App parametrlari (#tgWebAppData=...) saqlanadi, shunda initData yo'qolmaydi.
  window.history.pushState({}, '', to + window.location.search + window.location.hash)
  window.dispatchEvent(new PopStateEvent('popstate'))
  window.scrollTo(0, 0)
}

// SPA havola: oddiy bosishda sahifa qayta yuklanmaydi (Ctrl/o'rta tugma — oddiy havola kabi).
export function spaLink(to) {
  return {
    href: to,
    onClick: (e) => {
      if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return
      e.preventDefault()
      navigate(to)
    },
  }
}

// ---------------- Telegram Mini App ----------------
export function tgWebApp() {
  try {
    const w = typeof window !== 'undefined' && window.Telegram && window.Telegram.WebApp
    return w || null
  } catch (e) {
    return null
  }
}

// Haqiqatan Telegram ichida ochilganmi? (Brauzerda SDK skripti yuklanadi, lekin initData bo'sh,
// platform = 'unknown' bo'ladi — u holda oddiy brauzer rejimi ishlatiladi.)
export function isTelegram() {
  const w = tgWebApp()
  if (!w) return false
  try {
    if (w.initData) return true
    const pl = String(w.platform || '')
    if (pl && pl !== 'unknown') return true
    const u = w.initDataUnsafe || {}
    return !!(u.user || u.query_id)
  } catch (e) {
    return false
  }
}

// Ilova ishga tushganda: WebApp.ready() + expand(). requestFullscreen() ATAYIN chaqirilmaydi
// (ba'zi telefonlarda yuqori tugmalar/notch bilan to'qnashadi) — o'rniga sarlavha ixchamlanadi.
export function initTelegram() {
  const w = tgWebApp()
  const inTg = isTelegram()
  if (w) {
    try { if (w.ready) w.ready() } catch (e) { /* ignore */ }
    try { if (w.expand) w.expand() } catch (e) { /* ignore */ }
  }
  try {
    if (typeof document !== 'undefined') document.documentElement.classList.toggle('tg-webapp', inTg)
  } catch (e) { /* ignore */ }
  return inTg
}

// OpenStreetMap havolasi (lat/lon dan) — serverdagidek format
export function osmLink(lat, lon) {
  const la = Number(lat)
  const lo = Number(lon)
  if (!Number.isFinite(la) || !Number.isFinite(lo)) return ''
  return `https://www.openstreetmap.org/?mlat=${la.toFixed(6)}&mlon=${lo.toFixed(6)}#map=17/${la.toFixed(6)}/${lo.toFixed(6)}`
}
