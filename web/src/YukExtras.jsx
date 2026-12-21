// Yuk ilovasining qo'shimcha ekranlari: kirish ruxsati (qulf), "Mening sotish narxlarim",
// egasi kabineti, "Barcha do'konlar va yuk xatlari" nusxasi.
// Ruxsat va huquqlar serverda tekshiriladi; bu yerdagi tekshiruvlar faqat interfeys uchun.
import { useCallback, useEffect, useId, useState } from 'react'
import { api, errText } from './api'
import { ConfirmSheet, ErrorState, Icon, Loading, Logo, Sheet } from './ui'
import { copyText, dmy, fmt, fmtDateTime, navigate, orderStatus } from './util'

const DENY_TEXT = {
  rejected: "Kirish so'rovingiz rad etildi. Egasi bilan bog'laning.",
  revoked: 'Sizning kirish ruxsatingiz olib tashlangan.',
  none: 'Bu ilova faqat tasdiqlangan xodimlar uchun.',
}

export function LockedScreen({ me, onChanged }) {
  const [busy, setBusy] = useState(false)
  const [checking, setChecking] = useState(false)
  const [err, setErr] = useState(null)
  const pending = me.state === 'pending'
  const again = me.state === 'rejected' || me.state === 'revoked'

  useEffect(() => {
    if (!pending) return
    const timer = setInterval(() => {
      onChanged()
    }, 12000)
    const onVis = () => {
      if (document.visibilityState === 'visible') onChanged()
    }
    document.addEventListener('visibilitychange', onVis)
    return () => {
      clearInterval(timer)
      document.removeEventListener('visibilitychange', onVis)
    }
  }, [pending, onChanged])

  const request = async () => {
    setBusy(true)
    setErr(null)
    try {
      await api.post('/api/access-requests', {})
      onChanged()
    } catch (e) {
      setErr(errText(e))
    } finally {
      setBusy(false)
    }
  }

  const checkNow = async () => {
    setChecking(true)
    setErr(null)
    try {
      await onChanged()
    } finally {
      setChecking(false)
    }
  }

  return (
    <div className="m-root">
      <div className="m-screen">
        <header className="shead">
          <div className="shtop">
            <div className="shbrand">
              <Logo kind="w" />
              <div>
                <b>BLACK DIAMOND</b>
                <small>YUK XATI · @BRIKETBORBOT</small>
              </div>
            </div>
          </div>
        </header>
        <div className="m-body">
          <div className="stitle">
            <h3>Kirish cheklangan</h3>
            <span>Ruxsat kerak</span>
          </div>
          <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            <div className="duemeta">
              {pending ? "Kirish so'rovi yuborildi. Egasi tasdiqlashini kuting." : DENY_TEXT[me.state] || DENY_TEXT.none}
            </div>
            {pending ? (
              <button type="button" className="btn primary block" disabled={checking} onClick={checkNow}>
                <Icon name="i-refresh" /> {checking ? 'Tekshirilmoqda…' : 'Holatni tekshirish'}
              </button>
            ) : (
              <button type="button" className="btn primary block" disabled={busy} onClick={request}>
                <Icon name="i-send" /> {busy ? 'Yuborilmoqda…' : again ? "Qayta so'rash" : "Kirish uchun ruxsat so'rash"}
              </button>
            )}
            {err && (
              <div className="note warn">
                <Icon name="i-alert" />
                {err}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}

export function MyPricesView({ onBack, toast, onSaved }) {
  const uid = useId()
  const [data, setData] = useState(null)
  const [draft, setDraft] = useState({})
  const [savingId, setSavingId] = useState(null)
  const [savingAll, setSavingAll] = useState(false)
  const [err, setErr] = useState(null)

  const load = useCallback(async () => {
    try {
      setErr(null)
      const res = await api.get('/api/me/prices')
      setData(res)
      const init = {}
      for (const r of res.products || []) {
        init[r.product_id] = {
          base: r.own_base_price ? String(r.own_base_price) : '',
          optom: r.own_optom_price ? String(r.own_optom_price) : '',
        }
      }
      setDraft(init)
    } catch (e) {
      setErr(errText(e))
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  if (err) return <ErrorState text={err} onRetry={load} />
  if (!data) return <Loading />

  const active = (data.products || []).filter((r) => r.is_active)
  const isDirty = (r) => {
    const d = draft[r.product_id] || { base: '', optom: '' }
    const origBase = r.own_base_price ? String(r.own_base_price) : ''
    const origOpt = r.own_optom_price ? String(r.own_optom_price) : ''
    return d.base !== origBase || d.optom !== origOpt
  }
  const dirtyRows = active.filter(isDirty)

  const validateRow = (r) => {
    const d = draft[r.product_id] || { base: '', optom: '' }
    const b = d.base ? parseInt(d.base, 10) : null
    const o = d.optom ? parseInt(d.optom, 10) : null
    if (b !== null && b <= 0) return `«${r.name}» asosiy narxi 0 dan katta bo'lishi kerak`
    if (o !== null && o <= 0) return `«${r.name}» optom narxi 0 dan katta bo'lishi kerak`
    const effB = b ?? r.admin_base_price
    const effO = o ?? r.admin_optom_price
    if (effB > 0 && effO > effB) return `«${r.name}» optom narxi asosiy narxdan katta bo'lmasligi kerak`
    return null
  }

  const saveOne = async (r) => {
    const problem = validateRow(r)
    if (problem) return toast(problem)
    const d = draft[r.product_id] || { base: '', optom: '' }
    setSavingId(r.product_id)
    try {
      await api.put('/api/me/prices', {
        items: [{
          product_id: r.product_id,
          base_price: d.base ? parseInt(d.base, 10) : null,
          optom_price: d.optom ? parseInt(d.optom, 10) : null,
        }],
      })
      toast(`«${r.name}» narxi saqlandi`)
      await load()
      if (onSaved) onSaved()
    } catch (e) {
      toast(errText(e))
    } finally {
      setSavingId(null)
    }
  }

  const saveAll = async () => {
    if (!dirtyRows.length) return
    for (const r of dirtyRows) {
      const problem = validateRow(r)
      if (problem) return toast(problem)
    }
    setSavingAll(true)
    try {
      await api.put('/api/me/prices', {
        items: dirtyRows.map((r) => {
          const d = draft[r.product_id] || { base: '', optom: '' }
          return {
            product_id: r.product_id,
            base_price: d.base ? parseInt(d.base, 10) : null,
            optom_price: d.optom ? parseInt(d.optom, 10) : null,
          }
        }),
      })
      toast(`${dirtyRows.length} ta mahsulot narxi saqlandi`)
      await load()
      if (onSaved) onSaved()
    } catch (e) {
      toast(errText(e))
    } finally {
      setSavingAll(false)
    }
  }

  return (
    <>
      <button type="button" className="backrow" onClick={onBack}>
        <Icon name="i-back" /> Sozlama
      </button>
      <div className="stitle">
        <h3>Mening sotish narxlarim</h3>
        <span>{active.length} ta mahsulot</span>
      </div>
      {active.map((r) => {
        const d = draft[r.product_id] || { base: '', optom: '' }
        const changed = isDirty(r)
        return (
          <div className={'card' + (changed ? ' card-dirty' : '')} key={r.product_id} style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
            <div className="ohead">
              <div className="litem-name">
                <b>
                  {r.name} <span style={{ fontWeight: 600, color: 'var(--coal-500)' }}>· {r.weight}</span>
                </b>
                <small>
                  Admin narxi: asosiy {fmt(r.admin_base_price)} · optom {fmt(r.admin_optom_price)} so'm
                </small>
              </div>
              {changed && <span className="bg amber">O'zgartirildi</span>}
            </div>
            <div className="frow">
              <div className="fld">
                <label htmlFor={`${uid}-b-${r.product_id}`}>Mening asosiy narxim</label>
                <input
                  id={`${uid}-b-${r.product_id}`}
                  className="inp sm num"
                  inputMode="numeric"
                  placeholder={fmt(r.admin_base_price)}
                  value={d.base}
                  onChange={(e) => setDraft((prev) => ({ ...prev, [r.product_id]: { ...d, base: e.target.value.replace(/\D/g, '') } }))}
                />
                <span className="fld-hint">so'm · bo'sh = admin narxi ({fmt(r.admin_base_price)})</span>
              </div>
              <div className="fld">
                <label htmlFor={`${uid}-o-${r.product_id}`}>Mening optom narxim</label>
                <input
                  id={`${uid}-o-${r.product_id}`}
                  className="inp sm num"
                  inputMode="numeric"
                  placeholder={fmt(r.admin_optom_price)}
                  value={d.optom}
                  onChange={(e) => setDraft((prev) => ({ ...prev, [r.product_id]: { ...d, optom: e.target.value.replace(/\D/g, '') } }))}
                />
                <span className="fld-hint">so'm · bo'sh = admin narxi ({fmt(r.admin_optom_price)})</span>
              </div>
            </div>
            <button type="button" className={'btn sm ' + (changed ? 'primary' : 'ghost')} disabled={savingId === r.product_id || !changed} onClick={() => saveOne(r)}>
              <Icon name="i-check" /> {savingId === r.product_id ? 'Saqlanmoqda…' : changed ? 'Saqlash' : "O'zgarish yo'q"}
            </button>
          </div>
        )
      })}
      {dirtyRows.length > 0 && (
        <button type="button" className="btn primary block" disabled={savingAll} onClick={saveAll}>
          <Icon name="i-check" /> {savingAll ? 'Saqlanmoqda…' : `Hammasini saqlash (${dirtyRows.length})`}
        </button>
      )}
      <div className="note">
        <Icon name="i-alert" />
        Bu narxlar faqat sizga tegishli: boshqa xodimlarga, admin narxiga va mijozlar katalogiga ta'sir qilmaydi.
        Bo'sh qoldirilsa admin narxi ishlatiladi.
      </div>
    </>
  )
}

const REQ_STATUS = {
  kutilmoqda: { label: 'Kutilmoqda', cls: 'amber' },
  tasdiqlangan: { label: 'Tasdiqlangan', cls: 'green' },
  rad_etilgan: { label: 'Rad etilgan', cls: 'gray' },
}

export function OwnerCabinet({ onBack, toast, onOpenCopy, onPricesChanged }) {
  const [requests, setRequests] = useState(null)
  const [pending, setPending] = useState(0)
  const [users, setUsers] = useState([])
  const [err, setErr] = useState(null)
  const [busy, setBusy] = useState(null)
  const [revokeTarget, setRevokeTarget] = useState(null)

  const load = useCallback(async () => {
    try {
      setErr(null)
      const [rq, us] = await Promise.all([api.get('/api/access-requests'), api.get('/api/owner/users')])
      setRequests(rq.requests || [])
      setPending(rq.pending_count || 0)
      setUsers(us.users || [])
    } catch (e) {
      setErr(errText(e))
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  const decide = async (r, action) => {
    setBusy(r.id)
    try {
      await api.post(`/api/access-requests/${r.id}/${action}`)
      toast(action === 'approve' ? `${r.full_name || 'Foydalanuvchi'} tasdiqlandi` : `${r.full_name || 'Foydalanuvchi'} rad etildi`)
      load()
    } catch (e) {
      toast(errText(e))
    } finally {
      setBusy(null)
    }
  }

  const confirmRevoke = async () => {
    const u = revokeTarget
    if (!u) return
    setRevokeTarget(null)
    setBusy(u.id)
    try {
      await api.post(`/api/owner/users/${u.id}/revoke`)
      toast('Ruxsat olib tashlandi')
      load()
    } catch (e) {
      toast(errText(e))
    } finally {
      setBusy(null)
    }
  }

  if (err) return <ErrorState text={err} onRetry={load} />
  if (!requests) return <Loading />

  return (
    <>
      <button type="button" className="backrow" onClick={onBack}>
        <Icon name="i-back" /> Sozlama
      </button>
      <div className="stitle">
        <h3>Egasi kabineti</h3>
        <span>Faqat egasi uchun</span>
      </div>

      <button type="button" className="erpcard" onClick={() => navigate('/admin')}>
        <span className="erpico"><Icon name="i-grid" /></span>
        <span className="erptxt">
          <b>ERP / Admin panel</b>
          <small>Boshqaruv paneli, mahsulotlar va narxlar, ishlab chiqarish, ombor, buyurtmalar</small>
        </span>
        <Icon name="i-chev" className="chev" />
      </button>

      <div className="slabel" style={{ paddingLeft: 2, display: 'flex', alignItems: 'center', gap: 8 }}>
        Kirish so'rovlari
        {pending > 0 && <span className="bg amber">{pending} ta kutilmoqda</span>}
      </div>
      {requests.length === 0 && <div className="duemeta">So'rovlar yo'q.</div>}
      {requests.map((r) => {
        const st = REQ_STATUS[r.status] || { label: r.status, cls: 'gray' }
        return (
          <div className="card" key={r.id} style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
            <div className="ohead">
              <div>
                <b>{r.full_name || '—'}</b>
                <small>
                  {' '}
                  {r.username ? '@' + r.username : ''} · ID {r.telegram_id}
                </small>
              </div>
              <span className={'bg ' + st.cls}>{st.label}</span>
            </div>
            <small>So'rov vaqti: {fmtDateTime(r.created_at)}</small>
            {r.status === 'kutilmoqda' && (
              <div className="btnrow">
                <button type="button" className="btn primary sm" disabled={busy === r.id} onClick={() => decide(r, 'approve')}>
                  Tasdiqlash
                </button>
                <button type="button" className="btn ghost sm" disabled={busy === r.id} onClick={() => decide(r, 'reject')}>
                  Rad etish
                </button>
              </div>
            )}
          </div>
        )
      })}

      <div className="slabel" style={{ paddingLeft: 2, marginTop: 6 }}>
        Foydalanuvchilar
      </div>
      {users.map((u) => (
        <div className="card" key={u.id} style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
          <div className="ohead">
            <div>
              <b>{u.full_name || '—'}</b>
              <small>
                {' '}
                {u.role === 'egasi' ? 'Egasi' : 'Xodim'}
                {u.username ? ' · @' + u.username : ''}
              </small>
            </div>
            <span className={'bg ' + (u.status === 'faol' ? 'green' : 'gray')}>
              {u.status === 'faol' ? 'Faol' : 'Olib tashlangan'}
            </span>
          </div>
          {u.role !== 'egasi' && u.status === 'faol' && (
            <div className="btnrow">
              <button type="button" className="btn ghost sm" disabled={busy === u.id} onClick={() => setRevokeTarget(u)}>
                Olib tashlash
              </button>
            </div>
          )}
        </div>
      ))}
      <OwnerLists toast={toast} onOpenCopy={onOpenCopy} onPricesChanged={onPricesChanged} />
      <ConfirmSheet
        open={!!revokeTarget}
        title="Ruxsatni olib tashlash"
        message={revokeTarget ? `${revokeTarget.full_name || 'Foydalanuvchi'} ruxsatini olib tashlansinmi?` : ''}
        confirmLabel="Ha, olib tashlash"
        onConfirm={confirmRevoke}
        onCancel={() => setRevokeTarget(null)}
      />
    </>
  )
}

function OwnerLists({ toast, onOpenCopy, onPricesChanged }) {
  const uid = useId()
  const [cab, setCab] = useState(null)
  const [cabLoadingMore, setCabLoadingMore] = useState(false)
  const [ov, setOv] = useState(null)
  const [orders, setOrders] = useState(null)
  const [prods, setProds] = useState(null)
  const [priceDraft, setPriceDraft] = useState({})
  const [savingPid, setSavingPid] = useState(null)
  const [withdrawTarget, setWithdrawTarget] = useState(null)
  const [wAmount, setWAmount] = useState('')
  const [wMethod, setWMethod] = useState('naqd')
  const [wBusy, setWBusy] = useState(false)
  const [err, setErr] = useState(null)

  const loadAll = useCallback(async () => {
    try {
      setErr(null)
      const [o, od, pr] = await Promise.all([
        api.get('/api/owner/overview'),
        api.get('/api/orders'),
        api.get('/api/products'),
      ])
      setOv(o)
      setOrders(od.orders || [])
      const plist = pr.products || []
      setProds(plist)
      const d = {}
      for (const p of plist) d[p.id] = { base: String(p.base_price), optom: String(p.optom_price) }
      setPriceDraft(d)
    } catch (e) {
      setErr(errText(e))
    }
  }, [])

  useEffect(() => {
    loadAll()
  }, [loadAll])

  if (err) return <ErrorState text={err} onRetry={loadAll} />
  if (!ov || !orders || !prods) return <Loading />

  const cabs = ov.cabinets || []
  const tot = cabs.reduce(
    (a, c) => ({
      sales: a.sales + c.sales,
      paid: a.paid + c.paid,
      debt: a.debt + c.debt,
      accrued: a.accrued + (c.ulush?.accrued || 0),
      withdrawn: a.withdrawn + (c.ulush?.withdrawn || 0),
      balance: a.balance + (c.ulush?.balance || 0),
    }),
    { sales: 0, paid: 0, debt: 0, accrued: 0, withdrawn: 0, balance: 0 },
  )

  const openCabinet = async (staffId) => {
    try {
      setCab(await api.get('/api/cabinet?staff_id=' + staffId))
    } catch (e) {
      toast(errText(e))
    }
  }

  const loadMoreCabYx = async () => {
    if (!cab) return
    setCabLoadingMore(true)
    try {
      const r = await api.get(`/api/yukxati?staff_id=${cab.cabinet.staff.id}&limit=50&offset=${cab.yukxati.length}`)
      setCab((prev) => (prev ? { ...prev, yukxati: [...prev.yukxati, ...(r.yukxati || [])] } : prev))
    } catch (e) {
      toast(errText(e))
    } finally {
      setCabLoadingMore(false)
    }
  }

  const saveProductPrice = async (p) => {
    const d = priceDraft[p.id] || {}
    const base_price = parseInt(d.base || '0', 10) || 0
    const optom_price = parseInt(d.optom || '0', 10) || 0
    if (base_price <= 0) return toast("Asosiy narx 0 dan katta bo'lishi kerak")
    if (optom_price <= 0) return toast("Optom narx 0 dan katta bo'lishi kerak")
    if (optom_price > base_price) return toast("Optom narx asosiy narxdan katta bo'lmasligi kerak")
    setSavingPid(p.id)
    try {
      await api.patch('/api/products/' + p.id, { base_price, optom_price })
      toast(`${p.name} narxi yangilandi`)
      await loadAll()
      onPricesChanged && onPricesChanged()
    } catch (e) {
      toast(errText(e))
    } finally {
      setSavingPid(null)
    }
  }

  const submitWithdraw = async () => {
    if (!withdrawTarget) return
    const val = parseInt(wAmount || '0', 10) || 0
    if (val <= 0) return toast('Summani kiriting')
    setWBusy(true)
    try {
      await api.post('/api/ulush/withdraw', { staff_id: withdrawTarget.staff.id, amount: val, method: wMethod })
      toast(`Ulush berildi: ${fmt(val)} so'm`)
      setWithdrawTarget(null)
      await loadAll()
    } catch (e) {
      toast(errText(e))
    } finally {
      setWBusy(false)
    }
  }

  return (
    <>
      <div className="slabel" style={{ paddingLeft: 2, marginTop: 6 }}>Faol sotuvchilar kabinetlari</div>
      {(() => {
        const activeCabs = cabs.filter((c) => c.sales > 0 || c.yuk_xatlari_count > 0 || (c.ulush?.balance || 0) > 0)
        const otherCabs = cabs.filter((c) => !(c.sales > 0 || c.yuk_xatlari_count > 0 || (c.ulush?.balance || 0) > 0))
        const renderCab = (c) => (
          <div className="card" key={c.staff.id} style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
            <div>
              <b>{c.staff.name}</b>
              <small> {c.staff.role} · ulush {String(c.staff.share_pct).replace('.', ',')}%</small>
            </div>
            <small>Sotuv: {fmt(c.sales)} so'm · To'landi: {fmt(c.paid)} so'm · Qarz: {fmt(c.debt)} so'm</small>
            <small>
              Yuk xatlari: {c.yuk_xatlari_count} · Do'konlar: {c.stores_count} · Qabul qilingan to'lovlar:{' '}
              {fmt(c.payments_received)} so'm
            </small>
            <small>
              Ulush: hisoblandi {fmt(c.ulush?.accrued || 0)} · olindi {fmt(c.ulush?.withdrawn || 0)} · qoldiq{' '}
              <b>{fmt(c.ulush?.balance || 0)} so'm</b>
            </small>
            <div className="btnrow" style={{ marginTop: 4 }}>
              <button type="button" className="btn ghost sm" onClick={() => openCabinet(c.staff.id)}>
                Kabinetni ochish
              </button>
              {(c.ulush?.balance || 0) > 0 && (
                <button
                  type="button"
                  className="btn dark sm"
                  onClick={() => {
                    setWithdrawTarget(c)
                    setWAmount(String(c.ulush.balance))
                    setWMethod('naqd')
                  }}
                >
                  Ulush berish
                </button>
              )}
            </div>
          </div>
        )
        return (
          <>
            {activeCabs.length === 0 && <div className="duemeta">Faol sotuvlar hali yo'q.</div>}
            {activeCabs.map(renderCab)}
            {otherCabs.length > 0 && (
              <details className="doc-details">
                <summary>Boshqa kabinetlar ({otherCabs.length}) — sotuvsiz</summary>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 8, marginTop: 8 }}>
                  {otherCabs.map(renderCab)}
                </div>
              </details>
            )}
          </>
        )
      })()}

      <div className="slabel" style={{ paddingLeft: 2, marginTop: 6 }}>Barcha do'konlar, yuk xatlari va pul hisobi</div>
      <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
        <div className="srow total"><span>Jami sotuv</span><b>{fmt(tot.sales)} so'm</b></div>
        <div className="srow"><span>Jami to'landi</span><b>{fmt(tot.paid)} so'm</b></div>
        <div className="srow"><span>Jami qarz</span><b>{fmt(tot.debt)} so'm</b></div>
        <div className="srow"><span>Jami ulush (hisoblangan / olingan / qoldiq)</span><b>{fmt(tot.accrued)} / {fmt(tot.withdrawn)} / {fmt(tot.balance)} so'm</b></div>
        {onOpenCopy && (
          <button type="button" className="btn primary block" style={{ marginTop: 4 }} onClick={onOpenCopy}>
            <Icon name="i-copy" /> Barchasini nusxalash
          </button>
        )}
      </div>

      <div className="slabel" style={{ paddingLeft: 2, marginTop: 6 }}>Mijozlar katalogi narxlari (umumiy)</div>
      <div className="note warn">
        <Icon name="i-alert" />
        Katalogda darhol ko'rinadi — bu narxlar barcha mijozlarga hamda o'z narxini kiritmagan sotuvchilarga qo'llanadi.
      </div>
      {prods.map((p) => {
        const d = priceDraft[p.id] || { base: String(p.base_price), optom: String(p.optom_price) }
        return (
          <div className="card" key={p.id} style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
            <b>{p.name} · {p.weight}</b>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
              <div className="fld">
                <label htmlFor={`${uid}-pb-${p.id}`}>Asosiy narx</label>
                <input
                  id={`${uid}-pb-${p.id}`}
                  className="inp num"
                  inputMode="numeric"
                  value={d.base}
                  onChange={(e) => setPriceDraft((prev) => ({ ...prev, [p.id]: { ...d, base: e.target.value.replace(/\D/g, '') } }))}
                />
              </div>
              <div className="fld">
                <label htmlFor={`${uid}-po-${p.id}`}>Optom narx</label>
                <input
                  id={`${uid}-po-${p.id}`}
                  className="inp num"
                  inputMode="numeric"
                  value={d.optom}
                  onChange={(e) => setPriceDraft((prev) => ({ ...prev, [p.id]: { ...d, optom: e.target.value.replace(/\D/g, '') } }))}
                />
              </div>
            </div>
            <button type="button" className="btn dark sm" disabled={savingPid === p.id} onClick={() => saveProductPrice(p)}>
              {savingPid === p.id ? 'Saqlanmoqda…' : 'Saqlash'}
            </button>
          </div>
        )
      })}

      <div className="slabel" style={{ paddingLeft: 2, marginTop: 6 }}>Mijoz buyurtmalari</div>
      {orders.length === 0 && <div className="duemeta">Buyurtmalar yo'q.</div>}
      {orders.map((o) => (
        <div className="card" key={o.id} style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
          <div className="ohead">
            <div>
              <b>№ {o.code} · {o.customer_name}</b>
              <small> {o.phone}</small>
            </div>
            <span className={`bg ${orderStatus(o.status).cls}`}>{orderStatus(o.status).label}</span>
          </div>
          <small>{fmtDateTime(o.created_at)} · {fmt(o.total)} so'm</small>
        </div>
      ))}

      {cab && (
        <Sheet title={`Kabinet — ${cab.cabinet.staff.name}`} onClose={() => setCab(null)}>
          <small>
            Sotuv: {fmt(cab.cabinet.sales)} so'm · To'landi: {fmt(cab.cabinet.paid)} so'm · Qarz:{' '}
            {fmt(cab.cabinet.debt)} so'm
          </small>
          <small>
            Yuk xatlari: {cab.cabinet.yuk_xatlari_count} · Do'konlar: {cab.cabinet.stores_count} · Ulush balansi:{' '}
            {fmt(cab.cabinet.ulush.balance)} so'm
          </small>
          <div className="slabel" style={{ paddingLeft: 2, marginTop: 8 }}>
            Yuk xatlari (ko'rsatilmoqda: {cab.yukxati.length} / {cab.cabinet.yuk_xatlari_count})
          </div>
          {cab.yukxati.map((y) => (
            <div className="card" key={y.id} style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
              <b>№ {y.number} · {y.buyer}</b>
              <small>{dmy(y.date)} · {fmt(y.total)} so'm · qarz {fmt(y.debt)} so'm</small>
              <small>Yozgan: {y.created_by || y.seller || y.created_by_name || y.staff_name || '—'}</small>
            </div>
          ))}
          {cab.yukxati.length < cab.cabinet.yuk_xatlari_count && (
            <button type="button" className="btn ghost block" disabled={cabLoadingMore} onClick={loadMoreCabYx}>
              {cabLoadingMore ? 'Yuklanmoqda…' : 'Yana yuklash'}
            </button>
          )}
        </Sheet>
      )}

      {withdrawTarget && (
        <Sheet title={`Ulush berish — ${withdrawTarget.staff.name}`} onClose={() => setWithdrawTarget(null)}>
          <div className="card">
            <div className="srow"><span>Qoldiq</span><b>{fmt(withdrawTarget.ulush.balance)} so'm</b></div>
          </div>
          <div className="fld">
            <label htmlFor={uid + '-wamt'}>Summa, so'm</label>
            <input id={uid + '-wamt'} className="inp num" inputMode="numeric" value={wAmount} onChange={(e) => setWAmount(e.target.value.replace(/\D/g, ''))} />
          </div>
          <div className="fld">
            <label>Turi</label>
            <div className="seg">
              <button type="button" className={wMethod === 'naqd' ? 'on' : ''} onClick={() => setWMethod('naqd')}>Naqd</button>
              <button type="button" className={wMethod === 'karta' ? 'on' : ''} onClick={() => setWMethod('karta')}>Karta</button>
            </div>
          </div>
          <button type="button" className="btn primary block" disabled={wBusy} onClick={submitWithdraw}>
            {wBusy ? 'Saqlanmoqda…' : 'Tasdiqlash'}
          </button>
        </Sheet>
      )}
    </>
  )
}

export function StoresCopyView({ onBack, toast }) {
  const [text, setText] = useState(null)
  const [err, setErr] = useState(null)
  const [copied, setCopied] = useState(false)

  const load = useCallback(async () => {
    try {
      setErr(null)
      const r = await api.get('/api/export/stores-text')
      setText(r.text || '')
    } catch (e) {
      setErr(errText(e))
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  if (err) return <ErrorState text={err} onRetry={load} />
  if (text === null) return <Loading />

  const copyAll = async () => {
    const ok = await copyText(text)
    setCopied(!!ok)
    toast(ok ? 'Nusxalandi' : "Nusxalab bo'lmadi. Matnni qo'lda belgilang.")
  }

  return (
    <>
      <button type="button" className="backrow" onClick={onBack}>
        <Icon name="i-back" /> Sozlama
      </button>
      <div className="stitle">
        <h3>Barcha do'konlar va yuk xatlari</h3>
        <span>Matn</span>
      </div>
      <button type="button" className="btn primary block" onClick={copyAll}>
        <Icon name="i-copy" /> {copied ? 'Nusxalandi' : 'Barchasini nusxalash'}
      </button>
      <pre className="docbox" style={{ whiteSpace: 'pre-wrap' }}>
        {text}
      </pre>
    </>
  )
}
