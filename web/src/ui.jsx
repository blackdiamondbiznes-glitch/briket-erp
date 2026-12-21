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
      <div aria-live="polite" aria-atomic="true">
        {msg && (
          <div className="toast" role="status" style={{ bottom }} key={msg}>
            {msg}
          </div>
        )}
      </div>
    </ToastCtx.Provider>
  )
}

// ---------------- Sheet (bottom sheet / markaziy modal) ----------------
export function Sheet({ title, onClose, children, center = false, wide = false }) {
  const titleId = useId()
  const sheetRef = useRef(null)

  useEffect(() => {
    const prevFocus = document.activeElement
    const onKey = (e) => e.key === 'Escape' && onClose && onClose()
    window.addEventListener('keydown', onKey)
    const prev = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    const el = sheetRef.current
    if (el) {
      const target = el.querySelector('input:not([type="hidden"]):not([disabled]), select:not([disabled]), textarea:not([disabled]), button:not([disabled])') || el
      try { target.focus({ preventScroll: true }) } catch { /* ignore */ }
    }
    return () => {
      window.removeEventListener('keydown', onKey)
      document.body.style.overflow = prev
      if (prevFocus && typeof prevFocus.focus === 'function') {
        try { prevFocus.focus({ preventScroll: true }) } catch { /* ignore */ }
      }
    }
  }, [onClose])

  return (
    <div
      className={'ovl' + (center ? ' center' : '')}
      onMouseDown={(e) => e.target === e.currentTarget && onClose && onClose()}
    >
      <div
        ref={sheetRef}
        tabIndex={-1}
        className={'sheet' + (wide ? ' wide' : '')}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
      >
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

export function ConfirmSheet({
  open,
  title = 'Tasdiqlang',
  message,
  confirmLabel = 'Ha, tasdiqlayman',
  cancelLabel = 'Bekor qilish',
  danger = true,
  onConfirm,
  onCancel,
}) {
  if (!open) return null
  return (
    <Sheet title={title} onClose={onCancel} center>
      {message && <p className="confirm-msg">{message}</p>}
      <div className="btnrow">
        <button type="button" className="btn ghost" style={{ flex: 1 }} onClick={onCancel}>
          {cancelLabel}
        </button>
        <button
          type="button"
          className={'btn ' + (danger ? 'danger' : 'primary')}
          style={{ flex: 1 }}
          onClick={onConfirm}
        >
          {confirmLabel}
        </button>
      </div>
    </Sheet>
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

export function ErrorState({ title = "Ma'lumot yuklanmadi", text, onRetry, action }) {
  return (
    <div className="state">
      <div className="stateico err">
        <Icon name="i-alert" />
      </div>
      <b>{title}</b>
      <small>{text || "Server bilan aloqa yo'q. Qayta urinib ko'ring."}</small>
      {action}
      {onRetry && (
        <button type="button" className="btn primary" onClick={onRetry}>
          <Icon name="i-refresh" /> Qayta urinish
        </button>
      )}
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
      {bad && <div className="fld-err" role="alert">Sana noto'g'ri</div>}
    </div>
  )
}
