// Do'konlar: yangi do'kon qo'shish / tahrirlash formasi va savdo ekranidagi do'kon tanlash varag'i.
// Backend: POST /api/stores, PATCH /api/stores/{id} (xodim va egasi uchun; huquq serverda tekshiriladi).
import { useState } from 'react'
import { api, errText } from './api'
import { Icon, Sheet } from './ui'
import { som } from './util'

// Forma: nom (majburiy), telefon, manzil, xarita havolasi (ixtiyoriy).
// store berilsa — tahrirlash (PATCH), bo'lmasa — yangi do'kon (POST).
function StoreForm({ store, onSaved, onCancel, toast, submitLabel }) {
  const edit = !!(store && store.id)
  const [name, setName] = useState(store ? store.name || '' : '')
  const [phone, setPhone] = useState(store ? store.phone || '' : '')
  const [address, setAddress] = useState(store ? store.address || '' : '')
  const [mapUrl, setMapUrl] = useState(store ? store.map_url || '' : '')
  const [busy, setBusy] = useState(false)

  const save = async () => {
    if (!name.trim()) return toast("Do'kon nomini kiriting")
    setBusy(true)
    try {
      const payload = {
        name: name.trim(),
        phone: phone.trim(),
        address: address.trim(),
        map_url: mapUrl.trim(),
      }
      const res = edit
        ? await api.patch('/api/stores/' + store.id, payload)
        : await api.post('/api/stores', payload)
      onSaved(res.store)
    } catch (e) {
      toast(errText(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
      <div className="fld">
        <label>Do'kon nomi *</label>
        <input className="inp" placeholder="Masalan: Guliston Market" value={name} onChange={(e) => setName(e.target.value)} />
      </div>
      <div className="fld">
        <label>Telefon</label>
        <input className="inp" type="tel" inputMode="tel" placeholder="+998 90 123 45 67" value={phone} onChange={(e) => setPhone(e.target.value)} />
      </div>
      <div className="fld">
        <label>Manzil</label>
        <input className="inp" placeholder="Tuman, mavze, ko'cha, uy" value={address} onChange={(e) => setAddress(e.target.value)} />
      </div>
      <div className="fld">
        <label>Xarita havolasi (ixtiyoriy)</label>
        <input className="inp" inputMode="url" placeholder="https://maps.google.com/..." value={mapUrl} onChange={(e) => setMapUrl(e.target.value)} />
      </div>
      <div className="btnrow">
        <button type="button" className="btn ghost" onClick={onCancel} disabled={busy}>Bekor qilish</button>
        <button type="button" className="btn primary" onClick={save} disabled={busy || !name.trim()}>
          <Icon name="i-check" /> {busy ? 'Saqlanmoqda…' : submitLabel || (edit ? 'Saqlash' : "Qo'shish")}
        </button>
      </div>
    </div>
  )
}

// Alohida varaq (Admin «Do'konlar» bo'limi va Yuk ilovasi «Do'konlar» tabi uchun)
export function StoreFormSheet({ store, toast, onClose, onSaved, submitLabel }) {
  return (
    <Sheet title={store && store.id ? "Do'konni tahrirlash" : "Yangi do'kon qo'shish"} onClose={onClose}>
      <StoreForm
        store={store}
        toast={toast}
        submitLabel={submitLabel}
        onCancel={onClose}
        onSaved={(s) => onSaved && onSaved(s)}
      />
    </Sheet>
  )
}

// Savdo ekranidagi «Do'konni tanlash» varag'i: qidiruv, qarz belgisi, «+ Yangi do'kon qo'shish».
// Yangi do'kon saqlangach — darhol tanlanadi (onSelect) va varoq yopiladi.
export function StorePickSheet({ stores = [], debts = [], value, onSelect, onClose, toast }) {
  const [q, setQ] = useState('')
  const [adding, setAdding] = useState(false)
  const debtMap = {}
  for (const s of debts || []) debtMap[s.id] = s
  const term = q.trim().toLowerCase()
  const list = (stores || []).filter((s) => !term || String(s.name || '').toLowerCase().includes(term))

  return (
    <Sheet title="Do'konni tanlash" onClose={onClose}>
      {adding ? (
        <>
          <div className="slabel">Yangi do'kon</div>
          <StoreForm
            toast={toast}
            submitLabel="Saqlash va tanlash"
            onCancel={() => setAdding(false)}
            onSaved={(s) => {
              setAdding(false)
              onSelect(s)
            }}
          />
        </>
      ) : (
        <>
          <div className="searchbox">
            <Icon name="i-search" />
            <input
              className="inp"
              placeholder="Do'kon nomi bo'yicha qidirish"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              aria-label="Do'kon qidirish"
            />
          </div>
          {list.length === 0 && (
            <div className="duemeta" style={{ padding: '4px 2px' }}>
              {term ? `«${q.trim()}» bo'yicha do'kon topilmadi.` : "Hozircha do'kon yo'q."}
            </div>
          )}
          <div className="shoplist">
            {list.map((s) => {
              const d = debtMap[String(s.id)]
              const debt = d ? Number(d.debt) || 0 : 0
              return (
                <button
                  type="button"
                  key={s.id}
                  className={'shopitem' + (String(value) === String(s.id) ? ' on' : '')}
                  onClick={() => onSelect(s)}
                >
                  <span className="sh-ico"><Icon name="i-shop" /></span>
                  <span className="sh-txt">
                    <b>{s.name}</b>
                    <small>{debt > 0 ? `Qarz: ${som(debt)}` : "Qarzsiz"}</small>
                  </span>
                  {debt > 0 ? <span className="bg amber">{som(debt)}</span> : null}
                </button>
              )
            })}
          </div>
          <button type="button" className="shopadd" onClick={() => setAdding(true)}>
            <Icon name="i-plus" /> Yangi do'kon qo'shish
          </button>
        </>
      )}
    </Sheet>
  )
}

export { StoreForm }
