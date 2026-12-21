// Black Diamond — API klient.
// Barcha so'rovlar nisbiy (/api/...), shuning uchun ilova qaysi host/portda ochilsa ham ishlaydi.
//
// Autentifikatsiya: Telegram Mini App ichida window.Telegram.WebApp.initData (imzolangan) har so'rovga
// X-Telegram-Init-Data sarlavhasi bilan qo'shiladi. Server uni bot tokeni bilan tekshiradi — bu yerda
// hech qanday maxfiy qiymat yo'q. Brauzerda (Telegram tashqarisida) initData bo'lmaydi; faqat dev
// rejimida lokal sinov uchun localStorage dagi 'bd_dev_initdata' qiymati olinadi.

const DEV_INITDATA_KEY = 'bd_dev_initdata'

export function getInitData() {
  try {
    const tg = typeof window !== 'undefined' && window.Telegram && window.Telegram.WebApp
    if (tg && tg.initData) return tg.initData
    if (import.meta.env.DEV) return localStorage.getItem(DEV_INITDATA_KEY) || ''
  } catch (e) {
    /* localStorage ochilmasa — bo'sh */
  }
  return ''
}

async function req(method, path, body, extraHeaders) {
  const headers = { ...(extraHeaders || {}) }
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  const initData = getInitData()
  if (initData) headers['X-Telegram-Init-Data'] = initData

  let res
  try {
    res = await fetch(path, {
      method,
      headers: Object.keys(headers).length ? headers : undefined,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    })
  } catch (e) {
    const err = new Error("Server bilan aloqa yo'q. Internetni tekshiring.")
    err.network = true
    throw err
  }
  let data = null
  try {
    data = await res.json()
  } catch (e) {
    /* bo'sh javob */
  }
  if (!res.ok) {
    let msg = 'Server xatosi'
    let reason = null
    const d = data && data.detail
    if (typeof d === 'string') {
      msg = d
    } else if (d && typeof d === 'object' && !Array.isArray(d)) {
      msg = d.message || msg
      reason = d.reason || null
    } else if (Array.isArray(d)) {
      msg = d.map((x) => x && x.msg).filter(Boolean).join('; ') || msg
    }
    const err = new Error(msg)
    err.status = res.status
    err.reason = reason
    throw err
  }
  return data
}

export const api = {
  get: (p, opts) => req('GET', p, undefined, opts && opts.headers),
  post: (p, b = {}, opts) => req('POST', p, b, opts && opts.headers),
  patch: (p, b, opts) => req('PATCH', p, b, opts && opts.headers),
  put: (p, b, opts) => req('PUT', p, b, opts && opts.headers),
}

export function errText(e) {
  return (e && e.message) || 'Xatolik yuz berdi'
}
