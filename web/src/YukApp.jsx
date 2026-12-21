// YUK XATI ILOVASI (@briketborbot) — xodimlar uchun
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { api, errText } from './api'
import Gallery, { productImages } from './Gallery'
import { LockedScreen, MyPricesView, OwnerCabinet, StoresCopyView } from './YukExtras'
import { DateInput, Empty, ErrorState, Icon, Loading, Logo, QtyInput, Sheet, ToastHost, useConfirm, useFieldLabels, useToast } from './ui'
import { StoreFormSheet, StorePickSheet } from './Stores'
import { NakladnoyBody } from './Nakladnoy'
import {
  copyText, daysWord, dmy, fmt, fmtDateTime, initials, loadLS, navigate, normPhone, saveLS, shareText, som, todayInput,
} from './util'

const TABS = [
  { key: 'sotuv', label: 'Sotuv', icon: 'i-cart' },
  { key: 'dokon', label: "Do'kon", icon: 'i-shop' },
  { key: 'ulush', label: 'Ulush', icon: 'i-wallet' },
  { key: 'eslatma', label: 'Eslatma', icon: 'i-clock' },
  { key: 'sozlama', label: 'Sozlama', icon: 'i-sliders' },
]

// Sotuv narxi: foydalanuvchining o'z narxi bo'lsa shu, bo'lmasa admin narxi (manba belgisi bilan).
function mergeMyPrices(products, rows) {
  const byId = new Map((rows || []).map((r) => [r.product_id, r]))
  return products.map((p) => {
    const r = byId.get(p.id)
    if (!r) return p
    return {
      ...p,
      base_price: r.base_price,
      optom_price: r.optom_price,
      base_source: r.base_source,
      optom_source: r.optom_source,
      admin_base_price: r.admin_base_price,
      admin_optom_price: r.admin_optom_price,
    }
  })
}

// Sarlavha uchun qisqa ism: «Namunaviy sotuvchi A» → «Namunaviy A.»
function shortName(name) {
  const w = String(name || '').trim().split(/\s+/).filter(Boolean)
  if (!w.length) return 'Xodim'
  if (w.length === 1) return w[0]
  return w[0] + ' ' + w[w.length - 1][0].toUpperCase() + '.'
}

function cleanNotifBody(title, body) {
  if (!body) return ''
  const lines = String(body).split('\n')
  const norm = (s) => String(s || '').replace(/^[^\p{L}\p{N}]+/u, '').trim().toLowerCase()
  if (lines.length > 1 && norm(lines[0]) && norm(lines[0]) === norm(title)) {
    return lines.slice(1).join('\n').replace(/^\n+/, '')
  }
  return body
}

export default function YukApp() {
  const [me, setMe] = useState(null)
  const [meErr, setMeErr] = useState(null)
  // quiet=true — fon rejimidagi qayta tekshirish (xato bo'lsa ekranni buzmaydi)
  const loadMe = useCallback(async (quiet = false) => {
    try {
      const r = await api.get('/api/me')
      setMe(r)
      setMeErr(null)
    } catch (e) {
      if (!quiet) setMeErr(e)
    }
  }, [])
  useEffect(() => {
    loadMe()
  }, [loadMe])
  const refreshMe = useCallback(() => loadMe(true), [loadMe])
  if (meErr) {
    const auth = meErr.status === 401
    return (
      <ErrorState
        title={auth ? 'Telegram orqali oching' : undefined}
        text={errText(meErr)}
        onRetry={auth ? undefined : () => loadMe()}
        action={auth ? (
          <a className="btn primary" href="https://t.me/briketborbot" target="_blank" rel="noreferrer">
            <Icon name="i-send" /> Telegramda ochish
          </a>
        ) : undefined}
      />
    )
  }
  if (!me) return <Loading />
  if (!me.approved) return <LockedScreen me={me} onChanged={() => loadMe()} onRefresh={refreshMe} />
  return (
    <ToastHost bottom={96}>
      <YukInner me={me} />
    </ToastHost>
  )
}

function YukInner({ me }) {
  const toast = useToast()
  useFieldLabels()
  const staff = useMemo(
    () => me.staff || { id: null, name: me.name || 'Xodim', role: me.role || '', share_pct: 0 },
    [me],
  )
  const [products, setProducts] = useState([])
  const [threshold, setThreshold] = useState(100)
  const [stores, setStores] = useState([])
  const [storeDir, setStoreDir] = useState([])
  const [settings, setSettings] = useState({})
  const [base, setBase] = useState({ loading: true, error: null })
  const [notifs, setNotifs] = useState([])
  const [notifsMeta, setNotifsMeta] = useState({ total: 0, hasMore: false, newOrders: 0 })
  const [pendingReqs, setPendingReqs] = useState(0)
  const [tab, setTab] = useState('sotuv')
  const [views, setViews] = useState([])
  const [pendingYx, setPendingYx] = useState(null)
  const view = views.length ? views[views.length - 1] : null
  // Ichki ekranlar (stack) brauzer/Telegram «orqaga» tugmasi bilan sinxron:
  // har pushView tarixga belgi yozadi; popstate har doim stack'dan bitta ekranni oladi
  // (tab almashganda eski tarix yozuvlari qolib ketishi mumkin — shuning uchun chuqurlik emas, bitta qadam).
  const pushedRef = useRef(0)
  const pushView = (v) => {
    setViews((st) => [...st, v])
    pushedRef.current += 1
    try { window.history.pushState({ bdView: 1 }, '') } catch (e) { /* ignore */ }
  }
  const popView = useCallback(() => {
    if (pushedRef.current > 0) window.history.back()
    else setViews((st) => st.slice(0, -1))
  }, [])
  const replaceView = (v) => setViews((st) => (st.length ? [...st.slice(0, -1), v] : [v]))
  const navRoot = (v) => setViews(v ? [v] : [])
  useEffect(() => {
    const onPop = () => {
      if (pushedRef.current > 0) pushedRef.current -= 1
      setViews((st) => st.slice(0, -1))
    }
    window.addEventListener('popstate', onPop)
    return () => window.removeEventListener('popstate', onPop)
  }, [])
  // Telegram Mini App «orqaga» tugmasi (faqat ichki ekran ochiq bo'lganda ko'rinadi)
  useEffect(() => {
    const wa = typeof window !== 'undefined' && window.Telegram && window.Telegram.WebApp
    if (!wa || !wa.BackButton) return undefined
    const onBack = () => popView()
    try {
      if (views.length) wa.BackButton.show()
      else wa.BackButton.hide()
      wa.onEvent('backButtonClicked', onBack)
    } catch (e) { /* ignore */ }
    return () => {
      try { wa.offEvent && wa.offEvent('backButtonClicked', onBack) } catch (e) { /* ignore */ }
    }
  }, [views.length, popView])
  useEffect(() => {
    window.scrollTo(0, 0)
  }, [views])

  // Telegram xabaridagi havolalar: /yuk?ruxsat=ID&amal=tasdiqlash|rad (egasi) yoki /yuk?buyurtma=ID&amal=qabul|yuk|bekor
  useEffect(() => {
    const q = new URLSearchParams(window.location.search)
    const rid = q.get('ruxsat')
    const oid = q.get('buyurtma')
    const amal = q.get('amal') || ''
    if (!rid && !oid) return
    window.history.replaceState(null, '', '/yuk')
    const run = async () => {
      try {
        if (rid) {
          // Egasi tekshiruvi serverda (require_owner). me bu yerda hali yuklanmagan bo'lishi mumkin.
          const act = amal === 'tasdiqlash' ? 'approve' : 'reject'
          await api.post(`/api/access-requests/${rid}/${act}`)
          toast(act === 'approve' ? 'Kirish tasdiqlandi' : 'Kirish rad etildi')
          return
        }
        if (amal === 'yuk') {
          setPendingYx(Number(oid))
          setViews([{ name: 'xabarlar' }])
          return
        }
        const status = amal === 'bekor' ? 'bekor' : 'qabul_qilindi'
        await api.post(`/api/orders/${oid}/status`, { status })
        toast(status === 'bekor' ? 'Buyurtma bekor qilindi' : 'Buyurtma qabul qilindi')
      } catch (e) {
        toast(errText(e))
      }
    }
    run()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const loadNotifs = useCallback(async () => {
    try {
      const r = await api.get('/api/notifications?limit=30&offset=0')
      setNotifs(r.notifications || [])
      setNotifsMeta({ total: r.total ?? (r.notifications || []).length, hasMore: !!r.has_more, newOrders: r.new_orders_count ?? r.new_orders ?? 0 })
    } catch (e) {
      /* jim */
    }
  }, [])

  const loadMoreNotifs = useCallback(async () => {
    try {
      const r = await api.get('/api/notifications?limit=30&offset=' + notifs.length)
      setNotifs((prev) => [...prev, ...(r.notifications || [])])
      setNotifsMeta((m) => ({ total: r.total ?? 0, hasMore: !!r.has_more, newOrders: m.newOrders }))
    } catch (e) {
      toast(errText(e))
    }
  }, [notifs.length, toast])

  const reloadStores = useCallback(async () => {
    try {
      const r = await api.get('/api/stores')
      setStores(r.stores || [])
    } catch (e) {
      /* jim */
    }
  }, [])

  const refreshBase = useCallback(async () => {
    try {
      const reqs = [
        api.get('/api/settings/public'),
        api.get('/api/products'),
        api.get('/api/stores'),
        api.get('/api/stores/directory'),
      ]
      if (me.is_owner) reqs.push(api.get('/api/access-requests?status=kutilmoqda'))
      const [se, pr, sr, dir, ar] = await Promise.all(reqs)
      setSettings(se || {})
      setProducts(mergeMyPrices(pr.products || [], pr.my_prices || []))
      setThreshold(pr.optom_threshold || 100)
      setStores(sr.stores || [])
      setStoreDir(dir.stores || [])
      if (ar) setPendingReqs(ar.pending_count || 0)
      setBase({ loading: false, error: null })
    } catch (e) {
      setBase({ loading: false, error: errText(e) })
    }
  }, [me.is_owner])

  useEffect(() => {
    refreshBase()
    loadNotifs()
    const t = setInterval(loadNotifs, 20000)
    return () => clearInterval(t)
  }, [refreshBase, loadNotifs])


  const newOrders = notifs.filter((n) => n.kind === 'order' && n.status === 'new' && n.order && n.order.status === 'yangi')
  // Server sanagani muhimroq: ro'yxat faqat oxirgi 30 ta bildirishnomadan iborat bo'lishi mumkin (P0 2.15).
  const newOrdersCount = Math.max(newOrders.length, notifsMeta.newOrders || 0)

  const openTab = (k) => {
    setTab(k)
    setViews([])
    window.scrollTo(0, 0)
  }
  const openXabarlar = () => navRoot({ name: 'xabarlar' })

  const onYukXatiCreated = (yx) => {
    refreshBase()
    loadNotifs()
    pushView({ name: 'nakladnoy', yx })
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
            <div className="shright">
              <button type="button" className="bellbtn" onClick={openXabarlar} aria-label="Xabarlar">
                <Icon name="i-bell" />
                {newOrdersCount > 0 && <i>{newOrdersCount}</i>}
              </button>
              <span className="suser" title={staff.name}>
                <span className="av">{initials(staff.name)}</span>
                <span className="sname">
                  {shortName(staff.name)} · {me.is_owner ? 'Egasi' : String(staff.share_pct).replace('.', ',') + '%'}
                </span>
              </span>
            </div>
          </div>
        </header>

        <div className="m-body">
          {base.loading ? (
            <Loading />
          ) : base.error ? (
            <ErrorState text={base.error} onRetry={refreshBase} />
          ) : (
            <>
              {view?.name === 'store' && (
                <StoreView
                  id={view.id}
                  onBack={() => popView()}
                  toast={toast}
                  onChanged={refreshBase}
                  onOpenNakladnoy={async (id) => {
                    try {
                      const yx = await api.get('/api/yukxati/' + id)
                      pushView({ name: 'nakladnoy', yx })
                    } catch (e) {
                      toast(errText(e))
                    }
                  }}
                />
              )}
              {view?.name === 'nakladnoy' && (
                <NakladnoyView
                  yx={view.yx}
                  toast={toast}
                  onBack={() => popView()}
                  onUpdate={(nyx) => {
                    replaceView({ name: 'nakladnoy', yx: nyx })
                    refreshBase()
                    loadNotifs()
                  }}
                  onAgain={() => {
                    navRoot(null)
                    setTab('sotuv')
                  }}
                />
              )}
              {view?.name === 'products' && <MyPricesView onBack={() => popView()} toast={toast} onSaved={refreshBase} />}
              {view?.name === 'reklama' && (
                <ReklamaView onBack={() => popView()} toast={toast} settings={settings} />
              )}
              {view?.name === 'copyall' && <StoresCopyView onBack={() => popView()} toast={toast} />}
              {view?.name === 'owner' && (
                <OwnerCabinet
                  onBack={() => { popView(); refreshBase() }}
                  toast={toast}
                  onOpenCopy={() => pushView({ name: 'copyall' })}
                  onPricesChanged={refreshBase}
                />
              )}
              {view?.name === 'card' && (
                <CardView onBack={() => popView()} toast={toast} settings={settings} onSaved={refreshBase} />
              )}
              {view?.name === 'xabarlar' && (
                <XabarlarView
                  notifs={notifs}
                  totalCount={notifsMeta.total}
                  hasMore={notifsMeta.hasMore}
                  onLoadMore={loadMoreNotifs}
                  openOrderId={pendingYx}
                  onOpened={() => setPendingYx(null)}
                  onRefresh={loadNotifs}
                  onBack={() => popView()}
                  toast={toast}
                  staffId={staff.id}
                  stores={storeDir.length ? storeDir : stores}
                  onAccept={async (order) => {
                    try {
                      await api.post(`/api/orders/${order.id}/status`, { status: 'qabul_qilindi' })
                      toast(`Buyurtma № ${order.code} qabul qilindi`)
                      loadNotifs()
                      refreshBase()
                    } catch (e) {
                      toast(errText(e))
                    }
                  }}
                  onCancel={async (order) => {
                    try {
                      await api.post(`/api/orders/${order.id}/status`, { status: 'bekor' })
                      toast(`Buyurtma № ${order.code} bekor qilindi`)
                      loadNotifs()
                      refreshBase()
                    } catch (e) {
                      toast(errText(e))
                    }
                  }}
                  onToYukXati={async (order, payload) => {
                    try {
                      const yx = await api.post(`/api/orders/${order.id}/to-yukxati`, payload)
                      toast(`Yuk xati № ${yx.number} yaratildi`)
                      onYukXatiCreated(yx)
                      return true
                    } catch (e) {
                      toast(errText(e))
                      return false
                    }
                  }}
                />
              )}

              {!view && tab === 'sotuv' && (
                <SotuvView
                  products={products}
                  threshold={threshold}
                  stores={storeDir.length ? storeDir : stores}
                  debts={stores}
                  staffId={staff.id}
                  newOrders={newOrders}
                  newOrdersCount={newOrdersCount}
                  onOpenXabarlar={openXabarlar}
                  toast={toast}
                  onCreated={onYukXatiCreated}
                  onStoresChanged={refreshBase}
                />
              )}
              {!view && tab === 'dokon' && (
                <DokonTab
                  stores={stores}
                  threshold={threshold}
                  toast={toast}
                  onChanged={refreshBase}
                  onOpen={(id) => pushView({ name: 'store', id })}
                  onOpenCopy={() => pushView({ name: 'copyall' })}
                />
              )}
              {!view && tab === 'ulush' && <UlushTab staff={staff} toast={toast} isOwner={!!me.is_owner} />}
              {!view && tab === 'eslatma' && (
                <EslatmaTab
                  toast={toast}
                  onOpenStore={(id) => pushView({ name: 'store', id })}
                  onSent={reloadStores}
                />
              )}
              {!view && tab === 'sozlama' && (
                <SozlamaTab
                  staff={staff}
                  settings={settings}
                  isOwner={!!me.is_owner}
                  pendingReqs={pendingReqs}
                  onOpen={(name) => pushView({ name })}
                />
              )}
            </>
          )}
        </div>

        <nav className="tabbar stabbar">
          {TABS.map((t) => (
            <button
              type="button"
              key={t.key}
              className={'tab' + (!view && tab === t.key ? ' on' : '')}
              onClick={() => openTab(t.key)}
            >
              <Icon name={t.icon} />
              {t.label}
              {t.key === 'sozlama' && newOrdersCount > 0 && <i className="tbadge">{newOrdersCount}</i>}
            </button>
          ))}
        </nav>

      </div>
    </div>
  )
}

/* =====================================================================
   SOTUV — yangi yuk xati yaratish
   ===================================================================== */
function SotuvView({ products, threshold, stores, debts = [], staffId, newOrders, newOrdersCount = 0, onOpenXabarlar, toast, onCreated, onStoresChanged }) {
  const [buyerType, setBuyerType] = useState('store')
  const [storeId, setStoreId] = useState('')
  const [pickStore, setPickStore] = useState(false)
  // «Yuk xati yaratish» bosilganda do'kon tanlanmagan bo'lsa — tanlash varag'i ochiladi;
  // do'kon tanlangach/qo'shilgach yuk xati darhol saqlanmaydi — avval tasdiqlash varag'i ochiladi.
  const [pickForSubmit, setPickForSubmit] = useState(false)
  // Saqlashdan oldingi tasdiqlash varag'i (qanday saqlanishini ko'rsatadi)
  const [confirmOpen, setConfirmOpen] = useState(false)
  const [confirmSid, setConfirmSid] = useState('')
  const [selPick, setSelPick] = useState(null)
  const [customerName, setCustomerName] = useState('')
  const [lines, setLines] = useState({}) // id -> { qty, price: ''|digits, manual }
  const [payType, setPayType] = useState('naqd')
  const [date, setDate] = useState(todayInput())
  // Sukut bo'yicha O'CHIQ — sotuv qarzga (to'lanmagan) yoziladi, sotuvchi o'zi yoqadi.
  const [fullPaid, setFullPaid] = useState(false)
  const [paid, setPaid] = useState('')
  const [dueDate, setDueDate] = useState('')
  const [note, setNote] = useState('')
  const [saving, setSaving] = useState(false)

  const selStore =
    (debts || []).find((s) => String(s.id) === String(storeId)) ||
    (selPick && String(selPick.id) === String(storeId) ? selPick : null) ||
    (stores || []).find((s) => String(s.id) === String(storeId)) ||
    null

  const priceFor = (p, l) => {
    if (l && l.manual && l.price !== '') return Number(l.price)
    return l && l.qty >= threshold ? p.optom_price : p.base_price
  }

  const setQty = (p, q) =>
    setLines((prev) => {
      const cur = prev[p.id] || { qty: 0, price: '', manual: false }
      return { ...prev, [p.id]: { ...cur, qty: Math.max(0, Math.min(Math.round(Number(q) || 0), p.stock)) } }
    })
  const setManualPrice = (p, v) =>
    setLines((prev) => {
      const cur = prev[p.id] || { qty: 0, price: '', manual: false }
      return { ...prev, [p.id]: { ...cur, price: v, manual: v !== '' } }
    })
  const applyOptom = (p) =>
    setLines((prev) => {
      const cur = prev[p.id] || { qty: 0, price: '', manual: false }
      return { ...prev, [p.id]: { ...cur, price: '', manual: false } }
    })

  const chosen = products.filter((p) => lines[p.id] && lines[p.id].qty > 0)
  const total = chosen.reduce((acc, p) => acc + lines[p.id].qty * priceFor(p, lines[p.id]), 0)
  const count = chosen.reduce((acc, p) => acc + lines[p.id].qty, 0)
  const paidFinal = fullPaid ? total : Math.min(Math.max(0, parseInt(paid || '0', 10) || 0), total)
  const debt = total - paidFinal

  const resetForm = () => {
    setStoreId('')
    setSelPick(null)
    setCustomerName('')
    setLines({})
    setFullPaid(false)
    setPaid('')
    setDueDate('')
    setNote('')
    setDate(todayInput())
    setConfirmSid('')
  }

  // Tekshiruvlar + tasdiqlash varag'ini ochish (bu yerda hech narsa saqlanmaydi)
  const submit = (pickedId) => {
    const sid = pickedId != null && pickedId !== '' ? String(pickedId) : storeId
    if (buyerType === 'store' && !sid) {
      if (!chosen.length) return toast('Kamida bitta mahsulot tanlang')
      setPickForSubmit(true)
      setPickStore(true)
      return
    }
    if (buyerType === 'other' && !customerName.trim()) return toast('Mijoz ismini kiriting')
    if (!chosen.length) return toast('Kamida bitta mahsulot tanlang')
    for (const p of chosen) {
      if (lines[p.id].qty > p.stock) return toast('«' + p.name + '» omborda ' + p.stock + ' dona qoldi')
    }
    setConfirmSid(buyerType === 'store' ? sid : '')
    setConfirmOpen(true)
  }

  // Faqat «Tasdiqlash va saqlash» bosilganda chaqiriladi
  const saveConfirmed = async () => {
    if (saving) return
    const sid = confirmSid || storeId
    if (buyerType === 'store' && !sid) {
      setConfirmOpen(false)
      return toast("Do'konni tanlang")
    }
    if (!chosen.length) return
    const items = chosen.map((p) => ({
      product_id: p.id,
      qty: lines[p.id].qty,
      price: priceFor(p, lines[p.id]),
    }))
    setSaving(true)
    try {
      const yx = await api.post('/api/yukxati', {
        store_id: buyerType === 'store' ? Number(sid) : null,
        customer_name: buyerType === 'other' ? customerName.trim() : '',
        staff_id: staffId,
        date,
        payment_type: payType,
        items,
        paid: paidFinal,
        due_date: debt > 0 && dueDate ? dueDate : null,
        note: note.trim(),
      })
      setConfirmOpen(false)
      toast('Yuk xati № ' + yx.number + ' yaratildi')
      resetForm()
      onCreated(yx)
    } catch (e) {
      toast(errText(e))
    } finally {
      setSaving(false)
    }
  }

  const payStatus = paidFinal >= total && total > 0 ? 'paid' : paidFinal > 0 ? 'partial' : 'unpaid'
  const confirmStore =
    (confirmSid && String(confirmSid) !== String(storeId)
      ? (debts || []).find((s) => String(s.id) === String(confirmSid)) ||
        (selPick && String(selPick.id) === String(confirmSid) ? selPick : null) ||
        (stores || []).find((s) => String(s.id) === String(confirmSid))
      : null) || selStore

  return (
    <>
      {newOrdersCount > 0 && (
        <button type="button" className="newbanner" onClick={onOpenXabarlar}>
          <span className="nbico"><Icon name="i-bell" /></span>
          <span style={{ minWidth: 0 }}>
            <b>{newOrders[0] ? `Yangi buyurtma — № ${newOrders[0].order.code}` : `Yangi buyurtmalar — ${newOrdersCount} ta`}</b>
            <small>{newOrders[0] ? `Mijozdan buyurtma · ${newOrders[0].order.customer_name} · ko'rish uchun bosing` : "Ko'rish uchun bosing"}</small>
          </span>
          <Icon name="i-chev" className="chev" />
        </button>
      )}

      <div className="stitle">
        <h3>Yangi sotuv</h3>
        <span>Yuk xati yaratish</span>
      </div>

      <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
        <div className="seg">
          <button type="button" className={buyerType === 'store' ? 'on' : ''} onClick={() => setBuyerType('store')}>Do'kon</button>
          <button type="button" className={buyerType === 'other' ? 'on' : ''} onClick={() => setBuyerType('other')}>Boshqa mijoz</button>
        </div>
        {buyerType === 'store' ? (
          <>
            <button type="button" className="shopitem" onClick={() => setPickStore(true)} aria-label="Do'konni tanlash">
              <span className="sh-ico"><Icon name="i-shop" /></span>
              <span className="sh-txt">
                <b>{selStore ? selStore.name : "Do'konni tanlang"}</b>
                <small>{selStore ? (selStore.phone || selStore.address || "Tanlangan do'kon") : "Ro'yxatdan qidirib tanlang yoki yangi do'kon qo'shing"}</small>
              </span>
              {selStore && selStore.debt > 0
                ? <span className="bg amber">{som(selStore.debt)}</span>
                : <Icon name="i-chev" style={{ width: 16, height: 16, color: 'var(--coal-300)' }} />}
            </button>
            {selStore && selStore.debt !== undefined && (
              <div className={'note' + (selStore.debt > 0 ? ' warn' : ' ok')}>
                <Icon name={selStore.debt > 0 ? 'i-alert' : 'i-check'} />
                {selStore.debt > 0
                  ? `Qarz: ${som(selStore.debt)} · ${selStore.due_date ? `muddat ${dmy(selStore.due_date)}` : 'muddat belgilanmagan'}`
                  : "Bu do'konda qarz yo'q"}
              </div>
            )}
          </>
        ) : (
          <input
            className="inp"
            placeholder="Mijoz ismi (masalan: Dilnoza Rahimova)"
            value={customerName}
            onChange={(e) => setCustomerName(e.target.value)}
          />
        )}
      </div>

      <div className="card">
        <div className="slabel" style={{ marginBottom: 2 }}>Mahsulotlar</div>
        {products.filter((p) => p.is_active).map((p) => {
          const l = lines[p.id] || { qty: 0, price: '', manual: false }
          const has = l.qty > 0
          const price = priceFor(p, l)
          return (
            <div className="litem" key={p.id}>
              <div className="litem-top">
                <div className="pimg xs" style={{ backgroundImage: `url(${p.image})` }} />
                <div className="litem-name">
                  <b>{p.name} <span style={{ fontWeight: 600, color: 'var(--coal-400)' }}>· {p.weight}</span></b>
                  <small>
                    Omborda: {p.stock} dona
                    {has && l.qty >= threshold && (
                      <button
                        type="button"
                        className="opt-on"
                        style={{ border: 'none', marginLeft: 6 }}
                        onClick={() => applyOptom(p)}
                        title="Optom narxni qo'llash"
                      >
                        optom · {fmt(p.optom_price)}
                      </button>
                    )}
                  </small>
                </div>
                <div className="litem-sum">{has ? som(l.qty * price) : '—'}</div>
              </div>
              <div className="litem-bottom">
                <QtyInput
                  value={l.qty}
                  onChange={(q) => setQty(p, q)}
                  min={0}
                  max={p.stock}
                  small
                  label={`${p.name}: miqdor`}
                />
                {has && (
                  <label className="pricein">
                    1 dona
                    <input
                      inputMode="numeric"
                      value={l.manual ? l.price : String(price)}
                      onChange={(e) => setManualPrice(p, e.target.value.replace(/\D/g, ''))}
                    />
                  </label>
                )}
              </div>
            </div>
          )
        })}
      </div>

      <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
        <div className="frow">
          <div className="fld">
            <label>To'lov turi</label>
            <div className="seg">
              <button type="button" className={payType === 'naqd' ? 'on' : ''} onClick={() => setPayType('naqd')}>Naqd</button>
              <button type="button" className={payType === 'karta' ? 'on' : ''} onClick={() => setPayType('karta')}>Karta</button>
            </div>
          </div>
          <div className="fld">
            <label>Sana</label>
            <DateInput value={date} onChange={setDate} />
          </div>
        </div>

        <div className="togrow">
          <div>
            <b style={{ fontSize: 13.5 }}>To'liq to'landi</b>
            <small>O'chirilsa — qarz sifatida yoziladi</small>
          </div>
          <button
            type="button"
            className={'switch' + (fullPaid ? ' on' : '')}
            onClick={() => setFullPaid((v) => !v)}
            aria-label="To'liq to'landi"
          />
        </div>

        {!fullPaid && (
          <div className="frow">
            <div className="fld">
              <label>To'langan summa, so'm</label>
              <input
                className="inp num"
                inputMode="numeric"
                placeholder="0"
                value={paid}
                onChange={(e) => setPaid(e.target.value.replace(/\D/g, ''))}
              />
            </div>
            {debt > 0 && (
              <div className="fld">
                <label>Qaytarish muddati</label>
                <DateInput value={dueDate} onChange={setDueDate} />
              </div>
            )}
          </div>
        )}

        <div className="fld">
          <label>Izoh (ixtiyoriy)</label>
          <input
            className="inp"
            placeholder="Masalan: ertalab yetkazilsin"
            value={note}
            onChange={(e) => setNote(e.target.value)}
          />
        </div>
      </div>

      <div className="card">
        <div className="srow"><span>Mahsulotlar</span><b>{count} dona</b></div>
        <div className="srow total"><span>Jami</span><b>{som(total)}</b></div>
        {total > 0 && (
          <>
            <div className="srow"><span>To'lanadi</span><b>{som(paidFinal)}</b></div>
            {debt > 0 && <div className="srow"><span>Qarz</span><b className="neg">{som(debt)}</b></div>}
          </>
        )}
      </div>

      <button type="button" className="btn primary block" disabled={saving || total <= 0} onClick={() => submit()}>
        <Icon name="i-receipt" /> {saving ? 'Yaratilmoqda…' : 'Yuk xati yaratish'}
      </button>

      {confirmOpen && (
        <Sheet
          title="Yuk xatini tasdiqlang"
          onClose={() => {
            if (!saving) setConfirmOpen(false)
          }}
        >
          <div className={'yxconfirm-status ' + payStatus} role="status">
            <b>
              {payStatus === 'paid' ? "✓ TO'LANGAN" : payStatus === 'partial' ? "QISMAN TO'LANGAN" : "QARZGA (To'lanmagan)"}
            </b>
            <small>
              {payStatus === 'paid'
                ? "Yuk xati to'liq to'langan holda saqlanadi"
                : payStatus === 'partial'
                  ? 'Qolgan ' + som(debt) + ' qarz sifatida yoziladi'
                  : "To'lov olinmagan — " + som(debt) + " to'liq qarz sifatida yoziladi"}
            </small>
          </div>

          <div className="card yxconfirm-card">
            <div className="srow">
              <span>{buyerType === 'store' ? "Do'kon" : 'Mijoz'}</span>
              <b>{buyerType === 'store' ? (confirmStore ? confirmStore.name : '—') : customerName.trim()}</b>
            </div>
            <div className="srow"><span>Sana</span><b>{dmy(date)}</b></div>
            <div className="srow"><span>To'lov turi</span><b>{payType === 'karta' ? 'Karta' : 'Naqd'}</b></div>
          </div>

          <div className="card yxconfirm-card">
            <div className="slabel" style={{ marginBottom: 2 }}>Mahsulotlar · {count} dona</div>
            {chosen.map((p) => {
              const l = lines[p.id]
              return (
                <div className="srow yxconfirm-item" key={p.id}>
                  <span>{p.name} <i>× {l.qty}</i></span>
                  <b>{som(l.qty * priceFor(p, l))}</b>
                </div>
              )
            })}
          </div>

          <div className="card yxconfirm-card">
            <div className="srow total" style={{ borderTop: 'none', marginTop: 0, paddingTop: 0 }}>
              <span>Jami narx</span><b>{som(total)}</b>
            </div>
            <div className="srow"><span>To'langan summa</span><b className={paidFinal > 0 ? 'pos' : ''}>{som(paidFinal)}</b></div>
            <div className="srow"><span>Qarz (qoldiq)</span><b className={debt > 0 ? 'neg' : 'muted'}>{som(debt)}</b></div>
            {debt > 0 && dueDate && <div className="srow"><span>Qaytarish muddati</span><b>{dmy(dueDate)}</b></div>}
            {note.trim() && <div className="srow"><span>Izoh</span><b style={{ textAlign: 'right' }}>{note.trim()}</b></div>}
          </div>

          <div className="btnrow">
            <button type="button" className="btn ghost" disabled={saving} onClick={() => setConfirmOpen(false)}>
              Bekor qilish
            </button>
            <button type="button" className="btn primary" disabled={saving} onClick={saveConfirmed}>
              <Icon name="i-check" /> {saving ? 'Saqlanmoqda…' : 'Tasdiqlash va saqlash'}
            </button>
          </div>
        </Sheet>
      )}

      {pickStore && (
        <StorePickSheet
          stores={stores}
          debts={debts}
          value={storeId}
          toast={toast}
          onClose={() => {
            setPickStore(false)
            setPickForSubmit(false)
          }}
          onSelect={(st) => {
            setStoreId(String(st.id))
            setSelPick(st)
            setPickStore(false)
            if (onStoresChanged) onStoresChanged()
            if (pickForSubmit) {
              setPickForSubmit(false)
              // Saqlamaymiz — avval tasdiqlash varag'i
              submit(st.id)
            }
          }}
        />
      )}
    </>
  )
}

/* =====================================================================
   DO'KONLAR
   ===================================================================== */
function DokonTab({ stores, onOpen, onOpenCopy, toast, onChanged }) {
  const [adding, setAdding] = useState(false)
  return (
    <>
      <div className="stitle">
        <h3>Do'konlar</h3>
        <span>{stores.length} ta · {som(stores.reduce((a, s) => a + s.debt, 0))} qarz</span>
      </div>
      <div className="card" style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 10 }}>
        <div>
          <b style={{ fontSize: 14 }}>Barcha do'konlar va yuk xatlari</b>
          <div className="duemeta">Barcha sanalardagi savdolar bitta matnda</div>
        </div>
        <button type="button" className="btn dark sm" onClick={onOpenCopy}>
          <Icon name="i-copy" /> Barchasini nusxalash
        </button>
      </div>
      <button type="button" className="btn primary block" onClick={() => setAdding(true)}>
        <Icon name="i-plus" /> Yangi do'kon qo'shish
      </button>
      {adding && (
        <StoreFormSheet
          toast={toast}
          onClose={() => setAdding(false)}
          onSaved={(st) => {
            setAdding(false)
            toast(`«${st.name}» qo'shildi`)
            onChanged && onChanged()
          }}
        />
      )}
      {!stores.length && <Empty icon="i-shop" title="Do'konlar yo'q" text="Hozircha do'kon qo'shilmagan." />}
      {stores.map((s) => {
        const dw = daysWord(s.days_left)
        return (
          <button
            type="button"
            key={s.id}
            className="card"
            style={{ textAlign: 'left', border: 'none', display: 'flex', flexDirection: 'column', gap: 2, width: '100%' }}
            onClick={() => onOpen(s.id)}
          >
            <div className="ohead">
              <b style={{ fontSize: 14.5 }}>{s.name}</b>
              {s.debt > 0 ? <span className="bg amber">{som(s.debt)}</span> : <span className="bg green">Qarzsiz</span>}
            </div>
            <div className="metarow"><Icon name="i-phone" />{s.phone || '—'}</div>
            <div className="metarow"><Icon name="i-pin" />{s.address}</div>
            <div className="stats3">
              <div><span>Jami</span><b>{som(s.total)}</b></div>
              <div><span>To'langan</span><b>{som(s.paid)}</b></div>
              <div><span>Qarz</span><b className={s.debt > 0 ? 'neg' : ''}>{som(s.debt)}</b></div>
            </div>
            {s.debt > 0 && (
              <div className="metarow" style={{ marginTop: 5 }}>
                <Icon name="i-cal" />
                {s.due_date ? `Muddat: ${dmy(s.due_date)}` : 'Muddat belgilanmagan'}
                <span className={'bg ' + dw.cls} style={{ marginLeft: 'auto' }}>{dw.text}</span>
              </div>
            )}
          </button>
        )
      })}
    </>
  )
}

function StoreView({ id, onBack, toast, onChanged, onOpenNakladnoy }) {
  const [data, setData] = useState(null)
  const [err, setErr] = useState(null)
  const [paySheet, setPaySheet] = useState(false)
  const [edit, setEdit] = useState(false)

  const load = useCallback(async () => {
    try {
      setErr(null)
      const r = await api.get('/api/stores/' + id)
      setData(r)
    } catch (e) {
      setErr(errText(e))
    }
  }, [id])

  useEffect(() => {
    load()
  }, [load])

  if (err) return <ErrorState text={err} onRetry={load} />
  if (!data) return <Loading />

  const dw = daysWord(data.days_left)
  return (
    <>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
        <button type="button" className="backrow" onClick={onBack}><Icon name="i-back" /> Do'konlar</button>
        <button type="button" className="btn ghost sm" onClick={() => setEdit(true)}>
          <Icon name="i-edit" /> Tahrirlash
        </button>
      </div>

      <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
        <div className="ohead">
          <b style={{ fontSize: 17, fontWeight: 800 }}>{data.name}</b>
          {data.debt > 0 ? <span className="bg amber">Qarzdor</span> : <span className="bg green">Qarzsiz</span>}
        </div>
        <div className="metarow"><Icon name="i-phone" />{data.phone || '—'}</div>
        <div className="metarow"><Icon name="i-pin" />{data.address}</div>
        <div className="btnrow" style={{ marginTop: 4 }}>
          <a className="btn ghost sm" href={'tel:' + normPhone(data.phone)}><Icon name="i-phone" /> Qo'ng'iroq</a>
          {data.map_url && (
            <a className="btn ghost sm" href={data.map_url} target="_blank" rel="noreferrer"><Icon name="i-pin" /> Xarita</a>
          )}
        </div>
        <div className="stats3">
          <div><span>Jami</span><b>{som(data.total)}</b></div>
          <div><span>To'langan</span><b>{som(data.paid)}</b></div>
          <div><span>Qarz</span><b className={data.debt > 0 ? 'neg' : ''}>{som(data.debt)}</b></div>
        </div>
      </div>

      {data.debt > 0 && (
        <div className="card">
          <div className="ohead">
            <div>
              <div className="slabel">Joriy qarz</div>
              <div className="duesum neg">{som(data.debt)}</div>
            </div>
            <span className={'bg ' + dw.cls}>{dw.text}</span>
          </div>
          <div className="duemeta">
            {data.due_date ? `Yaqin muddat: ${dmy(data.due_date)}` : 'Muddat belgilanmagan'}
          </div>
          <button type="button" className="btn primary block sm" onClick={() => setPaySheet(true)}>
            <Icon name="i-wallet" /> To'lov qabul qilish
          </button>
        </div>
      )}

      <div className="card">
        <div className="slabel" style={{ marginBottom: 2 }}>Yuk xatlari · {data.yukxati.length} ta</div>
        {data.yukxati.length === 0 && <div className="duemeta">Hozircha yuk xati yo'q.</div>}
        {data.yukxati.map((y) => (
          <button type="button" className="yxrow" key={y.id} onClick={() => onOpenNakladnoy(y.id)}>
            <b>№ {y.number}</b>
            <span className="grow">
              {dmy(y.date)}
              <small>{y.debt > 0 ? `Qarz: ${som(y.debt)}` : "To'langan"}</small>
            </span>
            <span className="amt">{som(y.total)}</span>
            <Icon name="i-chev" style={{ width: 14, height: 14, color: 'var(--coal-300)' }} />
          </button>
        ))}
      </div>

      {paySheet && (
        <PaymentSheet
          store={data}
          onClose={() => setPaySheet(false)}
          onDone={(res) => {
            setData(res)
            setPaySheet(false)
            onChanged && onChanged()
          }}
          toast={toast}
        />
      )}

      {edit && (
        <StoreFormSheet
          store={data}
          toast={toast}
          onClose={() => setEdit(false)}
          onSaved={(st) => {
            setEdit(false)
            setData((prev) => ({ ...prev, ...st }))
            toast("Do'kon saqlandi")
            onChanged && onChanged()
          }}
        />
      )}
    </>
  )
}

function PaymentSheet({ store, onClose, onDone, toast }) {
  const [amount, setAmount] = useState(String(store.debt))
  const [method, setMethod] = useState('naqd')
  const [note, setNote] = useState('')
  const [saving, setSaving] = useState(false)

  const submit = async () => {
    const val = parseInt(amount || '0', 10) || 0
    if (val <= 0) return toast('Summani kiriting')
    if (val > store.debt) return toast(`Qarz ${fmt(store.debt)} so'mdan oshmasin`)
    setSaving(true)
    try {
      const res = await api.post('/api/payments', { store_id: store.id, amount: val, method, note: note.trim() })
      toast(`To'lov qabul qilindi: ${som(val)}`)
      onDone(res)
    } catch (e) {
      toast(errText(e))
    } finally {
      setSaving(false)
    }
  }

  return (
    <Sheet title={`To'lov — ${store.name}`} onClose={onClose}>
      <div className="card">
        <div className="srow"><span>Jami qarz</span><b className="neg">{som(store.debt)}</b></div>
        <div className="srow"><span>To'lovdan keyin qoladi</span><b>{som(Math.max(store.debt - (parseInt(amount || '0', 10) || 0), 0))}</b></div>
      </div>
      <div className="fld">
        <label>To'lov summasi, so'm</label>
        <input className="inp num" inputMode="numeric" value={amount} onChange={(e) => setAmount(e.target.value.replace(/\D/g, ''))} />
      </div>
      <div className="fld">
        <label>To'lov turi</label>
        <div className="seg">
          <button type="button" className={method === 'naqd' ? 'on' : ''} onClick={() => setMethod('naqd')}>Naqd</button>
          <button type="button" className={method === 'karta' ? 'on' : ''} onClick={() => setMethod('karta')}>Karta</button>
        </div>
      </div>
      <div className="fld">
        <label>Izoh (ixtiyoriy)</label>
        <input className="inp" value={note} onChange={(e) => setNote(e.target.value)} placeholder="Masalan: qisman to'lov" />
      </div>
      <button type="button" className="btn primary block" disabled={saving} onClick={submit}>
        <Icon name="i-check" /> {saving ? 'Saqlanmoqda…' : "To'lovni qabul qilish"}
      </button>
    </Sheet>
  )
}

/* =====================================================================
   ULUSH
   ===================================================================== */
function UlushTab({ staff, toast, isOwner }) {
  const [data, setData] = useState(null)
  const [err, setErr] = useState(null)
  const [sheet, setSheet] = useState(false)

  const load = useCallback(async () => {
    try {
      setErr(null)
      const r = await api.get('/api/ulush?staff_id=' + staff.id)
      setData(r)
    } catch (e) {
      setErr(errText(e))
    }
  }, [staff.id])

  useEffect(() => {
    load()
  }, [load])

  if (err) return <ErrorState text={err} onRetry={load} />
  if (!data) return <Loading />

  return (
    <>
      <div className="stitle">
        <h3>Ulush</h3>
        <span>{data.name} · {String(data.share_pct).replace('.', ',')}%</span>
      </div>

      <div className="ushare">
        <span className="ulabel">Ulushingiz</span>
        <b className="uval">{fmt(data.balance)} <i>so'm</i></b>
        <div className="urow">
          <span>Jami hisoblangan: {som(data.accrued)}</span>
          <span>Olingan: {som(data.withdrawn)}</span>
        </div>
        {isOwner && (
          <button type="button" className="btn white sm" onClick={() => setSheet(true)}>
            <Icon name="i-wallet" /> Ulush olish
          </button>
        )}
      </div>

      <div className="card">
        <div className="slabel" style={{ marginBottom: 2 }}>Harakatlar</div>
        {data.ledger.length === 0 && <div className="duemeta">Hozircha harakat yo'q.</div>}
        {data.ledger.map((l, i) => (
          <div className="ledger" key={i}>
            <div>
              {l.title}
              <small>{l.sub}</small>
            </div>
            <b className={l.amount >= 0 ? 'plus' : 'minus'}>
              {l.amount >= 0 ? '+' : '−'}{fmt(Math.abs(l.amount))}
            </b>
          </div>
        ))}
      </div>

      <div className="note">
        <Icon name="i-alert" />
        Ulush har bir yuk xati summasidan {String(data.share_pct).replace('.', ',')}% qilib hisoblanadi.
      </div>

      {sheet && (
        <WithdrawSheet
          data={data}
          onClose={() => setSheet(false)}
          onDone={(res) => {
            setData(res)
            setSheet(false)
          }}
          toast={toast}
        />
      )}
    </>
  )
}

function WithdrawSheet({ data, onClose, onDone, toast }) {
  const [amount, setAmount] = useState(String(data.balance))
  const [method, setMethod] = useState('naqd')
  const [saving, setSaving] = useState(false)

  const submit = async () => {
    const val = parseInt(amount || '0', 10) || 0
    if (val <= 0) return toast('Summani kiriting')
    if (val > data.balance) return toast(`Qoldiq ${fmt(data.balance)} so'mdan oshmasin`)
    setSaving(true)
    try {
      const res = await api.post('/api/ulush/withdraw', { staff_id: data.staff_id, amount: val, method })
      toast(`Ulushdan olindi: ${som(val)}`)
      onDone(res)
    } catch (e) {
      toast(errText(e))
    } finally {
      setSaving(false)
    }
  }

  return (
    <Sheet title="Ulush olish" onClose={onClose}>
      <div className="card">
        <div className="srow"><span>Qoldiq</span><b>{som(data.balance)}</b></div>
      </div>
      <div className="fld">
        <label>Summa, so'm</label>
        <input className="inp num" inputMode="numeric" value={amount} onChange={(e) => setAmount(e.target.value.replace(/\D/g, ''))} />
      </div>
      <div className="fld">
        <label>Olish turi</label>
        <div className="seg">
          <button type="button" className={method === 'naqd' ? 'on' : ''} onClick={() => setMethod('naqd')}>Naqd</button>
          <button type="button" className={method === 'karta' ? 'on' : ''} onClick={() => setMethod('karta')}>Karta</button>
        </div>
      </div>
      <button type="button" className="btn primary block" disabled={saving} onClick={submit}>
        <Icon name="i-check" /> {saving ? 'Saqlanmoqda…' : 'Olish'}
      </button>
    </Sheet>
  )
}

/* =====================================================================
   ESLATMA — qarzdor do'konlar
   ===================================================================== */
function EslatmaTab({ toast, onOpenStore, onSent }) {
  const [list, setList] = useState(null)
  const [err, setErr] = useState(null)
  const [busy, setBusy] = useState(null)

  const load = useCallback(async () => {
    try {
      setErr(null)
      const r = await api.get('/api/reminders')
      setList(r.reminders || [])
    } catch (e) {
      setErr(errText(e))
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  const send = async (r) => {
    setBusy(r.store_id)
    try {
      const res = await api.post(`/api/reminders/${r.store_id}/send`)
      if (res.telegram) {
        toast('Eslatma botga yuborildi')
      } else {
        await copyText(res.text)
        toast("Eslatma yozildi — bot sozlanmagan, matn nusxalandi")
      }
      onSent && onSent()
    } catch (e) {
      toast(errText(e))
    } finally {
      setBusy(null)
    }
  }

  if (err) return <ErrorState text={err} onRetry={load} />
  if (!list) return <Loading />

  const totalDebt = list.reduce((a, r) => a + r.debt, 0)

  return (
    <>
      <div className="stitle">
        <h3>Eslatmalar</h3>
        <span>{list.length} ta qarzdor do'kon</span>
      </div>

      {list.length === 0 ? (
        <Empty icon="i-check" title="Hamma qarzlar yopilgan" text="Hozircha eslatma yuborish kerak bo'lgan do'kon yo'q." />
      ) : (
        <>
          <div className="note warn">
            <Icon name="i-alert" />
            <span>Jami qarz: <b>{som(totalDebt)}</b> · muddati o'tganlarini birinchi bo'lib eslatib turish tavsiya etiladi.</span>
          </div>
          {list.map((r) => {
            const dw = daysWord(r.days_left)
            return (
              <div className="card" key={r.store_id} style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
                <div className="ohead">
                  <b style={{ fontSize: 14 }}>{r.name}</b>
                  <span className={'bg ' + dw.cls}>{dw.text}</span>
                </div>
                <div className="duesum">{som(r.debt)}</div>
                <div className="duemeta">
                  {r.due_date ? `Muddat: ${dmy(r.due_date)}` : 'Muddat belgilanmagan'} · {r.open.length} ta yuk xati
                </div>
                {r.open.length > 1 && (
                  <div style={{ margin: '2px 0 8px' }}>
                    {r.open.map((o) => (
                      <div className="srow" key={o.number} style={{ fontSize: 12, padding: '2px 0' }}>
                        <span>№ {o.number} · {o.due_date ? dmy(o.due_date) : 'muddatsiz'}</span>
                        <b>{som(o.debt)}</b>
                      </div>
                    ))}
                  </div>
                )}
                <div className="btnrow" style={{ marginTop: 6 }}>
                  <button type="button" className="btn dark sm" disabled={busy === r.store_id} onClick={() => send(r)}>
                    <Icon name="i-send" /> {busy === r.store_id ? 'Yuborilmoqda…' : 'Eslatma yuborish'}
                  </button>
                  <button type="button" className="btn ghost sm" onClick={() => onOpenStore(r.store_id)}>
                    Do'kon
                  </button>
                </div>
              </div>
            )
          })}
        </>
      )}
    </>
  )
}

/* =====================================================================
   SOZLAMA
   ===================================================================== */
function SozlamaTab({ staff, settings, isOwner, pendingReqs, onOpen }) {
  return (
    <>
      <div className="stitle">
        <h3>Sozlama</h3>
        <span>@briketborbot</span>
      </div>

      <div className="profilecard">
        <span className="pav">{initials(staff.name)}</span>
        <span style={{ flex: 1, minWidth: 0 }}>
          <b>{staff.name}</b>
          <small>{staff.role || 'Sotuvchi'} · ulush {String(staff.share_pct).replace('.', ',')}%</small>
        </span>
      </div>

      <button type="button" className="mrow" onClick={() => onOpen('products')}>
        <span className="mico"><Icon name="i-tag" /></span>
        <span>Mening sotish narxlarim<small>Sizning narxingiz · admin narxi yonida</small></span>
        <Icon name="i-chev" className="chev" />
      </button>

      <button type="button" className="mrow" onClick={() => onOpen('copyall')}>
        <span className="mico"><Icon name="i-copy" /></span>
        <span>Barcha do'konlar va yuk xatlari<small>Matn sifatida nusxalash</small></span>
        <Icon name="i-chev" className="chev" />
      </button>

      {isOwner && (
        <button type="button" className="mrow" onClick={() => onOpen('owner')}>
          <span className="mico"><Icon name="i-users" /></span>
          <span>
            Egasi kabineti
            {pendingReqs > 0 && <span className="bg amber" style={{ marginLeft: 6 }}>{pendingReqs}</span>}
            <small>Kirish so'rovlari, barcha kabinetlar va hisobot</small>
          </span>
          <Icon name="i-chev" className="chev" />
        </button>
      )}

      {isOwner && (
        <button type="button" className="mrow" onClick={() => navigate('/admin')}>
          <span className="mico"><Icon name="i-grid" /></span>
          <span>ERP / Admin panel<small>Boshqaruv paneli, mahsulotlar, ishlab chiqarish va ombor</small></span>
          <Icon name="i-chev" className="chev" />
        </button>
      )}

      <button type="button" className="mrow" onClick={() => onOpen('reklama')}>
        <span className="mico"><Icon name="i-mega" /></span>
        <span>Reklama katalog<small>Matn tayyorlash va katalog havolasi</small></span>
        <Icon name="i-chev" className="chev" />
      </button>

      {isOwner ? (
        <button type="button" className="mrow" onClick={() => onOpen('card')}>
          <span className="mico"><Icon name="i-wallet" /></span>
          <span>To'lov kartasi<small>{settings.card_type || 'Karta'} · {settings.card_number || '—'}</small></span>
          <Icon name="i-chev" className="chev" />
        </button>
      ) : (
        <div className="mrow" style={{ cursor: 'default' }}>
          <span className="mico"><Icon name="i-wallet" /></span>
          <span>To'lov kartasi<small>{settings.card_type || 'Karta'} · {settings.card_number || '—'} (faqat egasi o'zgartiradi)</small></span>
        </div>
      )}

      <div className="mrow" style={{ cursor: 'default' }}>
        <span className="mico"><Icon name="i-msg" /></span>
        <span>Buyurtma boti<small>{settings.bot_customer || '@briket_mijoz_bot'} — mijoz buyurtmalari shu bot orqali keladi</small></span>
      </div>

      <div className="note">
        <Icon name="i-alert" />
        Mahsulotlar ro'yxati umumiy, lekin sizning sotish narxlaringiz faqat o'z yuk xatlaringiz va reklama katalogingizda ishlaydi.
      </div>
    </>
  )
}

/* =====================================================================
   REKLAMA KATALOGI
   ===================================================================== */
function ReklamaView({ onBack, toast }) {
  const [data, setData] = useState(null)
  const [err, setErr] = useState(null)
  const [sheet, setSheet] = useState(null) // {title, text}

  const load = useCallback(async () => {
    try {
      setErr(null)
      const r = await api.get('/api/reklama')
      setData(r)
    } catch (e) {
      setErr(errText(e))
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  if (err) return <ErrorState text={err} onRetry={load} />
  if (!data) return <Loading />

  const url = data.catalog_url || window.location.origin + '/mijoz'

  // Galereyadagi barcha rasmlarni yuklab olish (har biri alohida fayl)
  const downloadPhotos = async (p) => {
    const imgs = productImages(p)
    const safe = String(p.name || 'briket').replace(/[^\p{L}\p{N}]+/gu, '-').replace(/^-|-$/g, '') || 'briket'
    for (let i = 0; i < imgs.length; i++) {
      try {
        const res = await fetch(imgs[i])
        const blob = await res.blob()
        const href = URL.createObjectURL(blob)
        const a = document.createElement('a')
        a.href = href
        a.download = `${safe}-${i + 1}.jpg`
        document.body.appendChild(a)
        a.click()
        a.remove()
        setTimeout(() => URL.revokeObjectURL(href), 4000)
      } catch {
        window.open(imgs[i], '_blank')
      }
      if (i < imgs.length - 1) await new Promise((r) => setTimeout(r, 350))
    }
    toast(imgs.length > 1 ? `${imgs.length} ta rasm yuklab olindi` : 'Rasm yuklab olindi')
  }

  // Rasmlarni fayl sifatida ulashish (mumkin bo'lmasa — matn + rasm havolalari)
  const sharePhotos = async (p) => {
    const imgs = productImages(p)
    try {
      if (navigator.canShare && navigator.share) {
        const files = []
        for (let i = 0; i < imgs.length; i++) {
          const blob = await (await fetch(imgs[i])).blob()
          files.push(new File([blob], `${p.name || 'briket'}-${i + 1}.jpg`, { type: blob.type || 'image/jpeg' }))
        }
        if (navigator.canShare({ files })) {
          await navigator.share({ files, text: p.ad_text, title: p.name })
          return
        }
      }
    } catch (e) {
      if (e && e.name === 'AbortError') return
    }
    const links = imgs.map((u) => new URL(u, window.location.origin).href).join('\n')
    await share(`${p.ad_text}\n\n${links}`, p.name)
  }

  const copy = async (text, msg) => {
    const ok = await copyText(text)
    toast(ok ? msg : 'Nusxalab bo\'lmadi')
  }
  const share = async (text, title) => {
    const res = await shareText(text, title)
    if (res === 'copied') toast('Nusxalandi — istalgan chatga qo\'ying')
    else if (res === 'failed') toast('Ulashib bo\'lmadi')
  }

  return (
    <>
      <button type="button" className="backrow" onClick={onBack}><Icon name="i-back" /> Sozlama</button>
      <div className="stitle">
        <h3>Reklama katalog</h3>
        <span>Mijozlar uchun</span>
      </div>

      <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
        <div className="slabel">Katalog havolasi</div>
        <div className="linkbox">
          <span className="lk">{url}</span>
          <button type="button" className="icbtn sm" onClick={() => copy(url, 'Katalog havolasi nusxalandi')} aria-label="Nusxalash">
            <Icon name="i-copy" />
          </button>
        </div>
        <button type="button" className="btn ghost sm block" onClick={() => share(`🛒 Black Diamond briket katalogi: ${url}`, 'Katalog')}>
          <Icon name="i-share" /> Havolani ulashish
        </button>
      </div>

      <button
        type="button"
        className="adall"
        onClick={() => setSheet({ title: 'Barcha mahsulotlar matni', text: data.all_text })}
      >
        <span className="mico"><Icon name="i-mega" /></span>
        <span style={{ flex: 1, minWidth: 0 }}>
          <b>Barcha mahsulotlar — bitta matn</b>
          <small>{data.products.length} xil briket · narxlar ro'yxati</small>
        </span>
        <span className="icbtn sm" style={{ pointerEvents: 'none' }}><Icon name="i-chev" /></span>
      </button>

      <div className="slabel" style={{ paddingLeft: 2, marginTop: 2 }}>Mahsulot bo'yicha matn</div>
      {data.products.map((p) => (
        <div className="adcard" key={p.id} role="button" tabIndex={0} onClick={() => setSheet({ title: p.name, text: p.ad_text })}
          onKeyDown={(e) => e.key === 'Enter' && setSheet({ title: p.name, text: p.ad_text })}>
          <Gallery images={productImages(p)} alt={p.name} className="ad" />
          <div className="adrow">
          <div className="ainfo">
            <b>{p.name} · {p.weight}</b>
            <small className="adprices">
              <span>Asosiy <b>{fmt(p.base_price)}</b>{p.base_source === 'admin' && <i className="bg gray">admin</i>}</span>
              <span>Optom <b>{fmt(p.optom_price)}</b>{p.optom_source === 'admin' && <i className="bg gray">admin</i>}</span>
            </small>
          </div>
          <button
            type="button"
            className="icbtn"
            aria-label="Nusxalash"
            onClick={(e) => {
              e.stopPropagation()
              copy(p.ad_text, `«${p.name}» matni nusxalandi`)
            }}
          >
            <Icon name="i-copy" />
          </button>
          <button
            type="button"
            className="icbtn"
            aria-label="Ulashish"
            onClick={(e) => {
              e.stopPropagation()
              share(p.ad_text, p.name)
            }}
          >
            <Icon name="i-share" />
          </button>
          </div>
          <div className="adphotos" onClick={(e) => e.stopPropagation()}>
            <button type="button" className="btn ghost xs" onClick={() => downloadPhotos(p)}>
              <Icon name="i-down" /> {productImages(p).length > 1 ? `${productImages(p).length} ta rasmni yuklab olish` : 'Rasmni yuklab olish'}
            </button>
            <button type="button" className="btn ghost xs" onClick={() => sharePhotos(p)}>
              <Icon name="i-share" /> Rasmlar bilan ulashish
            </button>
          </div>
        </div>
      ))}

      <div className="note">
        <Icon name="i-alert" />
        Matn oxirida @briket_mijoz_bot katalogiga yo'naltiruvchi havola bor — mijoz bosib katalogga o'tadi.
      </div>

      {sheet && (
        <Sheet title={sheet.title} onClose={() => setSheet(null)}>
          <div className="adtxt">{sheet.text}</div>
          <div className="btnrow">
            <button type="button" className="btn ghost sm" onClick={() => copy(sheet.text, 'Matn nusxalandi')}>
              <Icon name="i-copy" /> Nusxalash
            </button>
            <button type="button" className="btn dark sm" onClick={() => share(sheet.text, sheet.title)}>
              <Icon name="i-share" /> Ulashish
            </button>
          </div>
        </Sheet>
      )}
    </>
  )
}

/* =====================================================================
   TO'LOV KARTASI
   ===================================================================== */
function CardView({ onBack, toast, settings, onSaved }) {
  const [type, setType] = useState(settings.card_type || 'Humo')
  const [num, setNum] = useState(settings.card_number || '')
  const [holder, setHolder] = useState(settings.card_holder || '')
  const [busy, setBusy] = useState(false)

  const save = async () => {
    setBusy(true)
    try {
      await api.patch('/api/settings/card', { card_type: type, card_number: num.trim(), card_holder: holder.trim() })
      toast("Karta ma'lumotlari saqlandi")
      onSaved && onSaved()
      onBack()
    } catch (e) {
      toast(errText(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <button type="button" className="backrow" onClick={onBack}><Icon name="i-back" /> Sozlama</button>
      <div className="stitle">
        <h3>To'lov kartasi</h3>
        <span>Mijozlar to'lovi uchun</span>
      </div>
      <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 9 }}>
        <div className="fld">
          <label>Karta turi</label>
          <div className="seg">
            {['Humo', 'Uzcard', 'Visa', 'Mastercard'].map((t) => (
              <button type="button" key={t} className={type === t ? 'on' : ''} onClick={() => setType(t)}>{t}</button>
            ))}
          </div>
        </div>
        <div className="fld">
          <label>Karta raqami</label>
          <input className="inp num" inputMode="numeric" placeholder="8600 0000 0000 0000" value={num} onChange={(e) => setNum(e.target.value)} />
        </div>
        <div className="fld">
          <label>Karta egasi</label>
          <input className="inp" placeholder="Qodirov B." value={holder} onChange={(e) => setHolder(e.target.value)} />
        </div>
      </div>
      <div className="ushare" style={{ padding: '14px 16px' }}>
        <span className="ulabel">{type}</span>
        <b style={{ display: 'block', fontSize: 18, fontWeight: 800, letterSpacing: '.04em', margin: '4px 0 8px', position: 'relative', zIndex: 1 }}>{num || '•••• •••• •••• ••••'}</b>
        <div className="urow" style={{ marginBottom: 0 }}><span>{holder || 'Karta egasi'}</span><span>BLACK DIAMOND</span></div>
      </div>
      <button type="button" className="btn primary block" disabled={busy} onClick={save}>
        <Icon name="i-check" /> {busy ? 'Saqlanmoqda…' : 'Saqlash'}
      </button>
    </>
  )
}

/* =====================================================================
   XABARLAR — mijozdan buyurtmalar va eslatmalar
   ===================================================================== */
function XabarlarView({ notifs, totalCount, hasMore, onLoadMore, openOrderId, onOpened, onRefresh, onBack, toast, staffId, stores, onAccept, onCancel, onToYukXati }) {
  const [toYx, setToYx] = useState(null)
  const [confirm, confirmNode] = useConfirm()

  // Yuk xati yaratish havolasi (amal=yuk): buyurtma xabari kelgach, yuk xati oynasini ochadi.
  useEffect(() => {
    if (!openOrderId) return
    const n = notifs.find((x) => x.order && x.order.id === openOrderId)
    if (n) {
      setToYx(n.order)
      if (onOpened) onOpened()
    }
  }, [openOrderId, notifs, onOpened])
  const [busy, setBusy] = useState(null)

  const accept = async (n) => {
    setBusy(n.id)
    await onAccept(n.order)
    setBusy(null)
  }
  const cancel = async (n) => {
    const ok = await confirm({
      title: 'Buyurtmani bekor qilish',
      text: `№ ${n.order.code} buyurtma bekor qilinsinmi? Bekor qilingandan keyin uni qayta tiklab bo'lmaydi.`,
      okLabel: 'Ha, bekor qilish',
      cancelLabel: "Yo'q",
      danger: true,
    })
    if (!ok) return
    await onCancel(n.order)
  }

  return (
    <>
      <button type="button" className="backrow" onClick={() => { onRefresh(); onBack() }}><Icon name="i-back" /> Orqaga</button>
      <div className="stitle">
        <h3>Xabarlar</h3>
        <span>{notifs.length}{totalCount > notifs.length ? ' / ' + totalCount : ''} ta</span>
      </div>

      {notifs.length === 0 && (
        <Empty icon="i-bell" title="Xabarlar yo'q" text="Mijozlardan buyurtma kelganda shu yerda ko'rinadi." />
      )}

      {notifs.map((n) => {
        const active = n.kind === 'order' && n.status === 'new' && n.order && n.order.status === 'yangi'
        const statusMap = {
          new: ['blue', 'Yangi'],
          accepted: ['green', 'Qabul qilingan'],
          cancelled: ['red', 'Bekor qilingan'],
          sent: ['gray', 'Yuborilgan'],
        }
        const st = statusMap[n.status] || ['gray', n.status]
        return (
          <div className="ncard" key={n.id}>
            <div className="nhead">
              <b>{n.title}</b>
              <small>{fmtDateTime(n.created_at)}</small>
            </div>
            <div className="nbody">{cleanNotifBody(n.title, n.body)}</div>
            {n.order && n.order.map_url && (
              <a className="btn ghost sm" href={n.order.map_url} target="_blank" rel="noreferrer" style={{ alignSelf: 'flex-start' }}>
                <Icon name="i-pin" /> Xaritada ochish
              </a>
            )}
            <div className="ohead">
              <span className={'bg ' + st[0]}>{st[1]}</span>
              {n.order && <span className="odate">Jami: {som(n.order.total)}</span>}
            </div>
            {active && (
              <div className="nacts">
                <button type="button" className="btn primary sm" disabled={busy === n.id} onClick={() => accept(n)}>
                  <Icon name="i-check" /> {busy === n.id ? '…' : 'Qabul qilish'}
                </button>
                <button type="button" className="btn dark sm" onClick={() => setToYx(n.order)}>
                  <Icon name="i-receipt" /> Yuk xati
                </button>
                <button type="button" className="btn ghost sm" onClick={() => cancel(n)}>
                  <Icon name="i-x" /> Bekor
                </button>
              </div>
            )}
            {n.kind === 'order' && n.order && n.status === 'accepted' && n.order.status === 'yangi' && (
              <div className="nacts">
                <button type="button" className="btn dark sm" onClick={() => setToYx(n.order)}>
                  <Icon name="i-receipt" /> Yuk xati yaratish
                </button>
              </div>
            )}
          </div>
        )
      })}

      {hasMore && (
        <button type="button" className="btn ghost block" onClick={onLoadMore}>
          Yana yuklash ({notifs.length} / {totalCount})
        </button>
      )}

      {confirmNode}

      {toYx && (
        <OrderToYxSheet
          order={toYx}
          stores={stores}
          staffId={staffId}
          toast={toast}
          onClose={() => setToYx(null)}
          onSubmit={async (payload) => {
            const ok = await onToYukXati(toYx, payload)
            if (ok) setToYx(null)
            return ok
          }}
        />
      )}
    </>
  )
}

function OrderToYxSheet({ order, stores, staffId, toast, onClose, onSubmit }) {
  const [storeId, setStoreId] = useState('')
  const [payType, setPayType] = useState('naqd')
  // Sukut bo'yicha O'CHIQ — qarzga (to'lanmagan) yoziladi.
  const [fullPaid, setFullPaid] = useState(false)
  const [confirmOpen, setConfirmOpen] = useState(false)
  const [paid, setPaid] = useState('')
  const [dueDate, setDueDate] = useState('')
  const [saving, setSaving] = useState(false)

  const total = order.total
  const paidFinal = fullPaid ? total : Math.min(Math.max(0, parseInt(paid || '0', 10) || 0), total)
  const debt = total - paidFinal

  // «Yuk xati yaratish» — avval tasdiqlash varag'i (hech narsa saqlanmaydi)
  const submit = () => setConfirmOpen(true)

  // Faqat «Tasdiqlash va saqlash» bosilganda
  const saveConfirmed = async () => {
    if (saving) return
    setSaving(true)
    const ok = await onSubmit({
      store_id: storeId ? Number(storeId) : null,
      staff_id: staffId,
      payment_type: payType,
      paid: paidFinal,
      due_date: debt > 0 && dueDate ? dueDate : null,
    })
    setSaving(false)
    if (!ok) return
  }

  const payStatus = paidFinal >= total && total > 0 ? 'paid' : paidFinal > 0 ? 'partial' : 'unpaid'

  if (confirmOpen) {
    return (
    <Sheet
      title="Yuk xatini tasdiqlang"
      onClose={() => {
        if (!saving) setConfirmOpen(false)
      }}
    >
      <div className={'yxconfirm-status ' + payStatus} role="status">
        <b>
          {payStatus === 'paid' ? "✓ TO'LANGAN" : payStatus === 'partial' ? "QISMAN TO'LANGAN" : "QARZGA (To'lanmagan)"}
        </b>
        <small>
          {payStatus === 'paid'
            ? "Yuk xati to'liq to'langan holda saqlanadi"
            : payStatus === 'partial'
              ? 'Qolgan ' + som(debt) + ' qarz sifatida yoziladi'
              : "To'lov olinmagan — " + som(debt) + " to'liq qarz sifatida yoziladi"}
        </small>
      </div>

      <div className="card yxconfirm-card">
        <div className="srow"><span>Buyurtma</span><b>№ {order.code}</b></div>
        <div className="srow"><span>Mijoz</span><b>{order.customer_name}</b></div>
        <div className="srow"><span>Do'kon</span><b>{storeId ? ((stores || []).find((s) => String(s.id) === String(storeId)) || {}).name || '—' : '— (mijoz nomi bilan)'}</b></div>
        <div className="srow"><span>Sana</span><b>{dmy(todayInput())}</b></div>
        <div className="srow"><span>To'lov turi</span><b>{payType === 'karta' ? 'Karta' : 'Naqd'}</b></div>
      </div>

      <div className="card yxconfirm-card">
        <div className="slabel" style={{ marginBottom: 2 }}>Mahsulotlar · {order.items.reduce((s, it) => s + it.qty, 0)} dona</div>
        {order.items.map((it, i) => (
          <div className="srow yxconfirm-item" key={i}>
            <span>{it.name} <i>× {it.qty}</i></span>
            <b>{som(it.line_total)}</b>
          </div>
        ))}
      </div>

      <div className="card yxconfirm-card">
        <div className="srow total" style={{ borderTop: 'none', marginTop: 0, paddingTop: 0 }}>
          <span>Jami narx</span><b>{som(total)}</b>
        </div>
        <div className="srow"><span>To'langan summa</span><b className={paidFinal > 0 ? 'pos' : ''}>{som(paidFinal)}</b></div>
        <div className="srow"><span>Qarz (qoldiq)</span><b className={debt > 0 ? 'neg' : 'muted'}>{som(debt)}</b></div>
        {debt > 0 && dueDate && <div className="srow"><span>Qaytarish muddati</span><b>{dmy(dueDate)}</b></div>}
      </div>

      <div className="btnrow">
        <button type="button" className="btn ghost" disabled={saving} onClick={() => setConfirmOpen(false)}>
          Bekor qilish
        </button>
        <button type="button" className="btn primary" disabled={saving} onClick={saveConfirmed}>
          <Icon name="i-check" /> {saving ? 'Saqlanmoqda…' : 'Tasdiqlash va saqlash'}
        </button>
      </div>
    </Sheet>
    )
  }

  return (
    <Sheet title={`Yuk xati — buyurtma № ${order.code}`} onClose={onClose}>
      <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
        <div className="srow"><span>Mijoz</span><b>{order.customer_name}</b></div>
        <div className="srow"><span>Telefon</span><b>{order.phone}</b></div>
        <div className="srow"><span>Manzil</span><b style={{ textAlign: 'right' }}>{order.address}</b></div>
        {order.map_url && (
          <a className="btn ghost sm" href={order.map_url} target="_blank" rel="noreferrer" style={{ marginTop: 4 }}>
            <Icon name="i-pin" /> Xaritada ochish
          </a>
        )}
      </div>

      <div className="card">
        <div className="slabel" style={{ marginBottom: 2 }}>Buyurtma tarkibi</div>
        {order.items.map((it, i) => (
          <div className="citem" key={i}>
            <div className="ci-info">
              <b>{it.name} <span style={{ color: 'var(--coal-400)', fontWeight: 600 }}>· {it.weight}</span></b>
              <small>{it.qty} dona × {fmt(it.price)} so'm</small>
            </div>
            <div className="ci-sum">{som(it.line_total)}</div>
          </div>
        ))}
        <div className="srow total"><span>Jami</span><b>{som(total)}</b></div>
      </div>

      <div className="fld">
        <label>Do'kon (ixtiyoriy)</label>
        <select className="inp" value={storeId} onChange={(e) => setStoreId(e.target.value)}>
          <option value="">— Do'konsiz: mijoz nomi bilan —</option>
          {stores.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
        </select>
      </div>

      <div className="fld">
        <label>To'lov turi</label>
        <div className="seg">
          <button type="button" className={payType === 'naqd' ? 'on' : ''} onClick={() => setPayType('naqd')}>Naqd</button>
          <button type="button" className={payType === 'karta' ? 'on' : ''} onClick={() => setPayType('karta')}>Karta</button>
        </div>
      </div>

      <div className="togrow">
        <div>
          <b style={{ fontSize: 13.5 }}>To'liq to'landi</b>
          <small>O'chirilsa — qarz sifatida yoziladi</small>
        </div>
        <button type="button" className={'switch' + (fullPaid ? ' on' : '')} onClick={() => setFullPaid((v) => !v)} aria-label="To'liq to'landi" />
      </div>

      {!fullPaid && (
        <div className="frow">
          <div className="fld">
            <label>To'langan summa</label>
            <input className="inp num" inputMode="numeric" placeholder="0" value={paid} onChange={(e) => setPaid(e.target.value.replace(/\D/g, ''))} />
          </div>
          {debt > 0 && (
            <div className="fld">
              <label>Qaytarish muddati</label>
              <DateInput value={dueDate} onChange={setDueDate} />
            </div>
          )}
        </div>
      )}

      <div className="note">
        <Icon name="i-alert" />
        Ombor qoldig'i avtomatik kamayadi, buyurtma «Yetkazilmoqda» holatiga o'tadi.
      </div>

      <button type="button" className="btn primary block" disabled={saving} onClick={submit}>
        <Icon name="i-receipt" /> {saving ? 'Yaratilmoqda…' : 'Yuk xati yaratish'}
      </button>
    </Sheet>
  )
}

/* =====================================================================
   NAKLADNOY KO'RINISHI (yaratilgandan keyin yoki ro'yxatdan ochilganda)
   ===================================================================== */
function NakladnoyView({ yx, toast, onBack, onUpdate, onAgain }) {
  const [edit, setEdit] = useState(false)

  const copy = async () => {
    const ok = await copyText(yx.doc_text)
    toast(ok ? 'Nakladnoy matni nusxalandi' : "Nusxalab bo'lmadi")
  }

  const send = async () => {
    try {
      const r = await api.post(`/api/yukxati/${yx.id}/send`)
      if (r.sent) {
        toast('Nakladnoy botga yuborildi')
      } else {
        await copyText(r.doc_text)
        toast("Bot sozlanmagan — matn nusxalandi, chatga qo'ying")
      }
    } catch (e) {
      toast(errText(e))
    }
  }

  return (
    <>
      <button type="button" className="backrow" onClick={onBack}><Icon name="i-back" /> Orqaga</button>

      <NakladnoyBody yx={yx} onCopy={copy} onSend={send} onEdit={() => setEdit(true)} sendLabel="Yuborish" />

      {onAgain && (
        <button type="button" className="btn ghost block sm" onClick={onAgain}>
          <Icon name="i-plus" /> Yana sotuv
        </button>
      )}

      {edit && (
        <EditYxSheet
          yx={yx}
          toast={toast}
          onClose={() => setEdit(false)}
          onSaved={(nyx) => {
            setEdit(false)
            onUpdate(nyx)
          }}
        />
      )}
    </>
  )
}

function EditYxSheet({ yx, toast, onClose, onSaved }) {
  const [payType, setPayType] = useState(yx.payment_type)
  const [paid, setPaid] = useState(String(yx.paid))
  const [due, setDue] = useState(yx.due_date || '')
  const [note, setNote] = useState(yx.note || '')
  const [saving, setSaving] = useState(false)

  const submit = async () => {
    const val = Math.min(Math.max(0, parseInt(paid || '0', 10) || 0), yx.total)
    setSaving(true)
    try {
      const res = await api.patch('/api/yukxati/' + yx.id, {
        payment_type: payType,
        paid: val,
        due_date: due || null,
        note,
      })
      toast(`Yuk xati № ${yx.number} yangilandi`)
      onSaved(res)
    } catch (e) {
      toast(errText(e))
    } finally {
      setSaving(false)
    }
  }

  return (
    <Sheet title={`Tahrirlash — № ${yx.number}`} onClose={onClose}>
      <div className="card">
        <div className="srow"><span>Jami</span><b>{som(yx.total)}</b></div>
        <div className="srow"><span>Qarz</span><b className={yx.total - yx.paid > 0 ? 'neg' : ''}>{som(Math.max(yx.total - yx.paid, 0))}</b></div>
      </div>
      <div className="fld">
        <label>To'lov turi</label>
        <div className="seg">
          <button type="button" className={payType === 'naqd' ? 'on' : ''} onClick={() => setPayType('naqd')}>Naqd</button>
          <button type="button" className={payType === 'karta' ? 'on' : ''} onClick={() => setPayType('karta')}>Karta</button>
        </div>
      </div>
      <div className="fld">
        <label>To'langan summa</label>
        <input className="inp num" inputMode="numeric" value={paid} onChange={(e) => setPaid(e.target.value.replace(/\D/g, ''))} />
      </div>
      <div className="fld">
        <label>Qaytarish muddati</label>
        <DateInput value={due} onChange={setDue} />
      </div>
      <div className="fld">
        <label>Izoh</label>
        <textarea className="inp" rows={2} value={note} onChange={(e) => setNote(e.target.value)} />
      </div>
      <button type="button" className="btn primary block" disabled={saving} onClick={submit}>
        <Icon name="i-check" /> {saving ? 'Saqlanmoqda…' : 'Saqlash'}
      </button>
    </Sheet>
  )
}
