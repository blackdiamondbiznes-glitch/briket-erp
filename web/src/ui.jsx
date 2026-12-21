// Umumiy UI komponentlari: ikonkalar, toast, modal/sheet, holatlar
import { createContext, useCallback, useContext, useEffect, useId, useRef, useState } from 'react'
import icons from './icons.svg?raw'

export function Sprite() {
  return <svg width="0" height="0" style={{ position: 'absolute' }} aria-hidden="true" dangerouslySetInnerHTML={{ __html: icons }} />
}

export function Icon({ name, className = '', style }) {
  return (
    <svg className={'ic ' + className} style={style} aria-hidden="true">
      <use href={'#' + name} />
    </svg>
  )
}

// kind: "w" — to'q fon uchun (oq); "d" — yorug' fon uchun (qora)
export function Logo({ kind = 'w', className = 'logo' }) {
  return (
    <svg className={className} aria-hidden="true">
      <use href={kind === 'w' ? '#logo-w' : '#logo'} />
    </svg>
  )
}

// ---------------- Toast ----------------
const ToastCtx = createContext(() => {})
export const useToast = () => useContext(ToastCtx)

export function ToastHost({ children, bottom = 100 }) {
  const [msg, setMsg] = useState(null)
  const timer = useRef(null)
  const show = useCallback((text) => {
    setMsg(String(text))
    clearTimeout(timer.current)
    timer.current = setTimeout(() => setMsg(null), 2600)
  }, [])
  useEffect(() => () => clearTimeout(timer.current), [])
  return (
    <ToastCtx.Provider value={show}>
      {children}
      {msg && (
        <div className="toast" style={{ bottom: `calc(${bottom}px + env(safe-area-inset-bottom, 0px))` }} key={msg} role="status" aria-live="polite">
          {msg}
        </div>
      )}
    </ToastCtx.Provider>
  )
}

// ---------------- Sheet (bottom sheet / markaziy modal) ----------------
export function Sheet({ title, onClose, children, center = false, wide = false }) {
  const boxRef = useRef(null)
  const titleId = useId()
  useEffect(() => {
    const box = boxRef.current
    const prevActive = document.activeElement
    const focusables = () => {
      if (!box) return []
      return Array.from(box.querySelectorAll(
        'a[href], button:not([disabled]), input:not([disabled]):not([type="date"]):not([aria-hidden="true"]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])',
      )).filter((el) => el.offsetParent !== null && !el.closest('[aria-hidden="true"]'))
    }
    const onKey = (e) => {
      if (e.key === 'Escape' && onClose) { onClose(); return }
      if (e.key !== 'Tab') return
      const f = focusables()
      if (!f.length) { e.preventDefault(); return }
      const first = f[0]
      const last = f[f.length - 1]
      const cur = document.activeElement
      if (e.shiftKey && (cur === first || cur === box || !box.contains(cur))) { e.preventDefault(); last.focus() }
      else if (!e.shiftKey && (cur === last || !box.contains(cur))) { e.preventDefault(); first.focus() }
    }
    window.addEventListener('keydown', onKey)
    const prev = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    // fokus varaq ichiga
    const f0 = focusables()[0]
    if (f0) { try { f0.focus({ preventScroll: true }) } catch (err) { /* jim */ } }
    else if (box) { try { box.focus({ preventScroll: true }) } catch (err) { /* jim */ } }
    return () => {
      window.removeEventListener('keydown', onKey)
      document.body.style.overflow = prev
      // fokusni ochilishdan oldingi elementga qaytarish
      try { if (prevActive && prevActive.focus) prevActive.focus({ preventScroll: true }) } catch (err) { /* jim */ }
    }
  }, [onClose])

  return (
    <div
      className={'ovl' + (center ? ' center' : '')}
      onMouseDown={(e) => e.target === e.currentTarget && onClose && onClose()}
    >
      <div className={'sheet' + (wide ? ' wide' : '')} role="dialog" aria-modal="true" aria-labelledby={titleId} tabIndex={-1} ref={boxRef}>
        <div className="sheet-head">
          <b id={titleId}>{title}</b>
          <button type="button" className="icbtn" onClick={onClose} aria-label="Yopish">
            <Icon name="i-x" />
          </button>
        </div>
        <div className="sheet-body">{children}</div>
      </div>
    </div>
  )
}

// ---------------- Holat bloklari ----------------
export function Loading({ text = 'Yuklanmoqda…' }) {
  return (
    <div className="state">
      <div className="spin" />
      <b>{text}</b>
    </div>
  )
}

export function ErrorState({ text, onRetry, title = "Ma'lumot yuklanmadi", action }) {
  return (
    <div className="state">
      <div className="stateico err">
        <Icon name="i-alert" />
      </div>
      <b>{title}</b>
      <small>{text || "Server bilan aloqa yo'q. Qayta urinib ko'ring."}</small>
      {onRetry && (
        <button type="button" className="btn primary sm errretry" onClick={onRetry}>
          <Icon name="i-refresh" /> Qayta urinish
        </button>
      )}
      {action}
    </div>
  )
}

export function Empty({ icon = 'i-box', title, text, children }) {
  return (
    <div className="state">
      <div className="stateico">
        <Icon name={icon} />
      </div>
      <b>{title}</b>
      {text && <small>{text}</small>}
      {children}
    </div>
  )
}

export function Badge({ cls = 'gray', children }) {
  return <span className={'bg ' + cls}>{children}</span>
}

// Tasdiqlash oynasi (window.confirm o'rniga — o'zbekcha tugmalar bilan)
export function useConfirm() {
  const [req, setReq] = useState(null)
  const confirm = useCallback(
    (opts) => new Promise((resolve) => setReq({ ...(opts || {}), resolve })),
    [],
  )
  const close = (val) => {
    if (req) req.resolve(val)
    setReq(null)
  }
  const node = req ? (
    <Sheet title={req.title || 'Tasdiqlash'} onClose={() => close(false)} center>
      <div className="confirmtext">{req.text}</div>
      <div className="btnrow">
        <button type="button" className="btn ghost" onClick={() => close(false)}>
          {req.cancelLabel || "Yo'q"}
        </button>
        <button type="button" className={'btn ' + (req.danger ? 'danger-solid' : 'primary')} onClick={() => close(true)}>
          {req.okLabel || 'Ha'}
        </button>
      </div>
    </Sheet>
  ) : null
  return [confirm, node]
}

// Sana maydoni: har doim kk.oo.yyyy ko'rinishida (brauzer tilidan qat'i nazar).
// Tashqi qiymat va onChange — ISO (yyyy-mm-dd), serverga shu format ketadi.
function isoToDmyText(iso) {
  const mt = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || '')
  return mt ? `${mt[3]}.${mt[2]}.${mt[1]}` : ''
}

function dmyTextToIso(text) {
  const mt = /^(\d{2})\.(\d{2})\.(\d{4})$/.exec(text || '')
  if (!mt) return null
  const d = Number(mt[1]), mo = Number(mt[2]), y = Number(mt[3])
  const dt = new Date(Date.UTC(y, mo - 1, d))
  if (y < 1900 || dt.getUTCFullYear() !== y || dt.getUTCMonth() !== mo - 1 || dt.getUTCDate() !== d) return null
  return `${mt[3]}-${mt[2]}-${mt[1]}`
}

function maskDmy(raw) {
  const digits = String(raw || '').replace(/\D/g, '').slice(0, 8)
  if (digits.length <= 2) return digits
  if (digits.length <= 4) return `${digits.slice(0, 2)}.${digits.slice(2)}`
  return `${digits.slice(0, 2)}.${digits.slice(2, 4)}.${digits.slice(4)}`
}

export function DateInput({ value, onChange, placeholder = 'kk.oo.yyyy', ...rest }) {
  const [text, setText] = useState(isoToDmyText(value))
  const [bad, setBad] = useState(false)
  const nativeRef = useRef(null)

  useEffect(() => {
    setText(isoToDmyText(value))
    setBad(false)
  }, [value])

  const commit = (t) => {
    if (!t) {
      setBad(false)
      if (value) onChange('')
      return
    }
    const iso = dmyTextToIso(t)
    if (iso) {
      setBad(false)
      if (iso !== value) onChange(iso)
    } else {
      setBad(true)
    }
  }

  const openPicker = () => {
    const el = nativeRef.current
    if (!el) return
    try {
      if (typeof el.showPicker === 'function') el.showPicker()
      else el.focus()
    } catch (e) {
      el.focus()
    }
  }

  return (
    <>
    <div className="dateinp">
      <input
        {...rest}
        type="text"
        inputMode="numeric"
        autoComplete="off"
        className={'inp' + (bad ? ' bad' : '')}
        placeholder={placeholder}
        maxLength={10}
        value={text}
        aria-invalid={bad || undefined}
        onChange={(e) => {
          const t = maskDmy(e.target.value)
          setText(t)
          if (!t) commit('')
          else if (t.length === 10) commit(t)
          else setBad(false)
        }}
        onBlur={() => commit(text)}
      />
      <button type="button" className="dateinp-btn" onClick={openPicker} aria-label="Kalendardan tanlash" tabIndex={-1}>
        <Icon name="i-cal" />
      </button>
      <input
        ref={nativeRef}
        type="date"
        className="dateinp-native"
        tabIndex={-1}
        aria-hidden="true"
        value={/^\d{4}-\d{2}-\d{2}$/.test(value || '') ? value : ''}
        onChange={(e) => {
          onChange(e.target.value || '')
        }}
      />
    </div>
    {bad && <div className="fielderr" role="alert">{"Sana noto'g'ri. Kk.oo.yyyy ko'rinishida kiriting."}</div>}
    </>
  )
}

// <label> larni yonidagi maydon bilan bog'laydi (htmlFor/id) — barcha formalar uchun (6.3).
// DOM darajasida bir marta ishlaydi va yangi maydonlar paydo bo'lganda takrorlanadi.
let _fldSeq = 0
function _wireLabels(root) {
  (root || document).querySelectorAll('.fld').forEach((f) => {
    const lb = f.querySelector(':scope > label')
    if (!lb || lb.htmlFor) return
    const el = f.querySelector('input:not([type="hidden"]), select, textarea')
    if (!el) return
    if (!el.id) el.id = 'bfld-' + (++_fldSeq)
    lb.htmlFor = el.id
  })
}
export function useFieldLabels() {
  useEffect(() => {
    _wireLabels(document)
    if (typeof MutationObserver === 'undefined') return undefined
    let queued = false
    const mo = new MutationObserver(() => {
      if (queued) return
      queued = true
      Promise.resolve().then(() => { queued = false; _wireLabels(document) })
    })
    mo.observe(document.body, { childList: true, subtree: true })
    return () => mo.disconnect()
  }, [])
}

// ---------------- Miqdor maydoni (qo'lda kiritish + tez tugmalar) ----------------
// − [raqam] +  va  +10 / +50 tugmalari. Qo'lda kiritish inputMode="numeric";
// qiymat har doim [min..max] oralig'ida qisiladi (ombor qoldig'idan oshmaydi).
export function QtyInput({
  value, onChange, max = 9999, min = 0, quick = [10, 50], small = false,
  label = 'Miqdor', disabled = false,
}) {
  const cap = Math.max(min, Number(max) || 0)
  const v = Math.min(cap, Math.max(min, Number(value) || 0))
  // Fokus paytida maydon matni alohida saqlanadi: 0 bo'lsa bo'sh (placeholder "0") ko'rinadi,
  // shunda Android matnni belgilamaydi va "Nusxa olish" menyusi chiqmaydi.
  const [draft, setDraft] = useState(null)
  const set = (n) => {
    const x = Math.min(cap, Math.max(min, Math.round(Number(n) || 0)))
    if (x !== v) onChange && onChange(x)
  }
  const off = disabled || cap <= 0
  return (
    <div className="qtywrap">
      <div className={'qty' + (small ? ' sm' : '')}>
        <button type="button" onClick={() => set(v - 1)} disabled={off || v <= min} aria-label="Kamaytirish">−</button>
        <input
          className="qtyin"
          type="text"
          inputMode="numeric"
          pattern="[0-9]*"
          enterKeyHint="done"
          autoComplete="off"
          aria-label={label}
          placeholder="0"
          value={draft !== null ? draft : String(v)}
          disabled={off}
          onChange={(e) => {
            const d = String(e.target.value).replace(/\D/g, '').slice(0, 6)
            setDraft(d)
            if (d !== '') set(d)
          }}
          onFocus={(e) => {
            const el = e.target
            setDraft(v === 0 ? '' : String(v))
            // Matnni belgilamaymiz — kursor oxirida turadi
            try {
              const len = String(el.value || '').length
              requestAnimationFrame(() => {
                try { if (document.activeElement === el && v !== 0) el.setSelectionRange(len, len) } catch (err) { /* ignore */ }
              })
            } catch (err) { /* ignore */ }
            setTimeout(() => {
              try { el.scrollIntoView({ block: 'center', behavior: 'smooth' }) } catch (err) { /* ignore */ }
            }, 150)
          }}
          onBlur={() => {
            if (draft === null) return
            if (draft === '') set(min)
            else set(draft)
            setDraft(null)
          }}
          onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); e.currentTarget.blur() } }}
        />
        <button type="button" onClick={() => set(v + 1)} disabled={off || v >= cap} aria-label="Oshirish">+</button>
      </div>
      {quick && quick.length > 0 && (
        <div className="quickrow">
          {quick.map((n) => (
            <button type="button" key={n} className="qbtn" disabled={off || v >= cap} onClick={() => set(v + n)}>
              +{n}
            </button>
          ))}
          {cap > 0 && v >= cap && <span className="qcap">ombor {cap} dona</span>}
        </div>
      )}
    </div>
  )
}
