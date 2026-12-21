// MIJOZLAR ILOVASI (@briket_mijoz_bot) — katalog, savat, buyurtmalar, aloqa
import { useCallback, useEffect, useId, useMemo, useState } from 'react'
import { api, errText } from './api'
import { ConfirmSheet, Empty, ErrorState, Icon, Loading, Logo, Sheet, ToastHost, useToast } from './ui'
import Gallery, { PhotoCount, productImages } from './Gallery'
import { fmt, loadLS, normPhone, orderStatus, saveLS, som } from './util'

const TABS = [
  { key: 'katalog', label: 'Katalog', icon: 'i-grid' },
  { key: 'savat', label: 'Savat', icon: 'i-cart' },
  { key: 'buyurtmalar', label: 'Buyurtmalar', icon: 'i-receipt' },
  { key: 'aloqa', label: 'Aloqa', icon: 'i-phone' },
]

export default function MijozApp() {
  return (
    <ToastHost bottom={96}>
      <MijozInner />
    </ToastHost>
  )
}

function MijozInner() {
  const toast = useToast()
  const [products, setProducts] = useState([])
  const [threshold, setThreshold] = useState(100)
  const [settings, setSettings] = useState({})
  const [state, setState] = useState({ loading: true, error: null })
  const [tab, setTab] = useState('katalog')
  const [cart, setCart] = useState(() => loadLS('bd_cart', {}))
  const [detail, setDetail] = useState(null)
  const [checkout, setCheckout] = useState(false)
  const [success, setSuccess] = useState(null)
  const [phone, setPhone] = useState(() => loadLS('bd_phone', ''))

  useEffect(() => {
    window.scrollTo(0, 0)
  }, [tab])

  const load = useCallback(async () => {
    try {
      setState({ loading: true, error: null })
      const [cat, st] = await Promise.all([api.get('/api/catalog'), api.get('/api/settings/public')])
      const list = cat.products || []
      setProducts(list)
      setThreshold(cat.optom_threshold || 100)
      setSettings(st || {})
      const byId = new Map(list.map((p) => [String(p.id), p]))
      setCart((prev) => {
        let dirty = false
        const next = {}
        for (const [k, v] of Object.entries(prev || {})) {
          const prod = byId.get(String(k))
          const q = Number(v) || 0
          if (!prod || q <= 0 || prod.stock <= 0) {
            dirty = true
            continue
          }
          const clamped = Math.min(q, prod.stock)
          if (clamped !== q) dirty = true
          next[k] = clamped
        }
        return dirty ? next : prev
      })
      setState({ loading: false, error: null })
    } catch (e) {
      setState({ loading: false, error: errText(e) })
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  useEffect(() => {
    saveLS('bd_cart', cart)
  }, [cart])

  const priceFor = (p, qty) => (qty >= threshold ? p.optom_price : p.base_price)

  const cartItems = useMemo(() => {
    return products
      .filter((p) => cart[p.id] > 0)
      .map((p) => ({ p, qty: cart[p.id], price: priceFor(p, cart[p.id]) }))
  }, [products, cart, threshold])

  const total = cartItems.reduce((a, it) => a + it.qty * it.price, 0)
  const count = cartItems.reduce((a, it) => a + it.qty, 0)

  const addToCart = (p, qty) => {
    const capped = Math.min(Math.max(0, qty), Math.max(0, p.stock || 0))
    setCart((prev) => {
      const next = { ...prev }
      if (capped <= 0) delete next[p.id]
      else next[p.id] = capped
      return next
    })
  }
  const setCartQty = (p, qty) => {
    const maxStock = Math.max(0, p.stock || 0)
    if (qty > maxStock) {
      toast(`Omborda faqat ${maxStock} dona qoldi`)
      qty = maxStock
    }
    setCart((prev) => {
      const next = { ...prev }
      if (qty <= 0) delete next[p.id]
      else next[p.id] = qty
      return next
    })
  }

  const onOrderSuccess = (order, form) => {
    setSuccess(order)
    setCheckout(false)
    setCart({})
    saveLS('bd_cart', {})
    const ph = form.phone.trim()
    setPhone(ph)
    saveLS('bd_phone', ph)
    saveLS('bd_name', form.name.trim())
    saveLS('bd_address', form.address.trim())
  }

  const title = {
    katalog: ['Katalog', products.length ? `${products.length} xil briket` : ''],
    savat: ['Savat', count ? `${count} dona` : ''],
    buyurtmalar: ['Buyurtmalarim', 'Shu qurilmada saqlangan buyurtmalar'],
    aloqa: ['Aloqa', 'Black Diamond'],
  }[tab]

  return (
    <div className="m-root">
      <div className="m-screen">
        <header className="chead">
          <div className="cbrand">
            <Logo kind="d" />
            <div>
              <b>BLACK DIAMOND</b>
              <small>BRIKET KATALOGI</small>
            </div>
          </div>
          <span className="tgmark">
            <Icon name="i-msg" /> {settings.bot_customer || '@briket_mijoz_bot'}
          </span>
        </header>

        <div className="ptitle">
          <h3>{title[0]}</h3>
          <span>{title[1]}</span>
        </div>

        {state.error ? (
          <div className="m-body">
            <ErrorState text={state.error} onRetry={load} />
          </div>
        ) : (
          <div className="m-body">
            {tab === 'katalog' && (
              <>
                {state.loading ? (
                  <Loading text="Katalog yuklanmoqda…" />
                ) : products.length === 0 ? (
                  <Empty icon="i-box" title="Mahsulotlar yo'q" text="Katalog hozircha bo'sh. Tez orada yangilanadi." />
                ) : (
                  <>
                    {products.map((p) => (
                      <button type="button" className="pcard" key={p.id} onClick={() => setDetail(p)}>
                        <div className="pimgwrap">
                          <div className="pimg" style={{ backgroundImage: `url(${productImages(p)[0]})` }} />
                          <PhotoCount p={p} />
                        </div>
                        <div className="pinfo">
                          <div className="prow">
                            <b className="pname">{p.name}</b>
                            <span className="wchip">{p.weight}</span>
                          </div>
                          <div className="pdesc">{p.description}</div>
                          <div className="prices">
                            <div>
                              <span className="plabel">Asosiy</span>
                              <span className="pval">{fmt(p.base_price)} <i>so'm</i></span>
                            </div>
                            <div className="optbox">
                              <span className="plabel">Optom {threshold}+ dona</span>
                              <span className="pval">{fmt(p.optom_price)} so'm</span>
                            </div>
                          </div>
                          <div className={'stockrow' + (p.low_stock ? ' low' : '')}>
                            <span className="dot" />
                            {p.stock > 0
                              ? (p.low_stock ? `Kam qoldi — ${p.stock} dona` : `Omborda: ${p.stock} dona`)
                              : 'Omborda yo\'q'}
                          </div>
                        </div>
                        <Icon name="i-chev" className="chev" />
                      </button>
                    ))}
                    <div className="note">
                      <Icon name="i-alert" />
                      <span>Yetkazib berish Toshkent bo'ylab bepul. To'lov buyurtma qabul qilingandan so'ng — naqd yoki karta.</span>
                    </div>
                  </>
                )}
              </>
            )}

            {tab === 'savat' && (
              <CartTab items={cartItems} total={total} count={count} threshold={threshold} onChangeQty={setCartQty} onCheckout={() => setCheckout(true)} onGoCatalog={() => setTab('katalog')} />
            )}

            {tab === 'buyurtmalar' && (
              <OrdersTab
                toast={toast}
                onGoCatalog={() => setTab('katalog')}
              />
            )}

            {tab === 'aloqa' && <AloqaTab settings={settings} />}
          </div>
        )}

        <nav className="tabbar">
          {TABS.map((t) => (
            <button type="button" key={t.key} className={'tab' + (tab === t.key ? ' on' : '')} onClick={() => setTab(t.key)}>
              <Icon name={t.icon} />
              {t.label}
              {t.key === 'savat' && count > 0 && <i className="tbadge">{count}</i>}
            </button>
          ))}
        </nav>

        {detail && (
          <ProductSheet
            p={detail}
            threshold={threshold}
            inCart={cart[detail.id] || 0}
            onAdd={(qty) => {
              addToCart(detail, qty)
              toast(`${detail.name} savatga qo'shildi`)
              setDetail(null)
            }}
            onClose={() => setDetail(null)}
          />
        )}

        {checkout && (
          <CheckoutSheet
            items={cartItems}
            total={total}
            threshold={threshold}
            onClose={() => setCheckout(false)}
            onSuccess={onOrderSuccess}
            toast={toast}
          />
        )}

        {success && (
          <SuccessSheet
            order={success}
            onOrders={() => {
              setSuccess(null)
              setTab('buyurtmalar')
            }}
            onClose={() => setSuccess(null)}
          />
        )}
      </div>
    </div>
  )
}

/* ---------------- mahsulot detali ---------------- */
function ProductSheet({ p, threshold, inCart, onAdd, onClose }) {
  const [qty, setQty] = useState(inCart > 0 ? inCart : 1)
  const opt = qty >= threshold
  const price = opt ? p.optom_price : p.base_price
  const out = p.stock <= 0
  const max = p.stock

  return (
    <Sheet title="Mahsulot" onClose={onClose}>
      <Gallery images={productImages(p)} alt={p.name} className="detail" />
      <div className="detail-head">
        <h3>{p.name}</h3>
        <span className="wchip">{p.weight}</span>
      </div>
      <div className="detail-desc">{p.description}</div>

      <div className="detail-grid">
        <div className="dbox">
          <span className="plabel">Asosiy narx</span>
          <span className="pval">{fmt(p.base_price)} so'm</span>
        </div>
        <div className="dbox opt">
          <span className="plabel">Optom · {threshold}+ dona</span>
          <span className="pval">{fmt(p.optom_price)} so'm</span>
        </div>
      </div>

      <div className="card" style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 10 }}>
        <div>
          <div className="slabel">Miqdor</div>
          <div className="stockrow" style={{ marginTop: 2 }}>
            <span className="dot" style={{ background: out ? 'var(--red)' : p.low_stock ? 'var(--amber)' : 'var(--green)' }} />
            {out ? "Omborda yo'q" : `Omborda: ${p.stock} dona`}
          </div>
        </div>
        <div className="qty">
          <button type="button" onClick={() => setQty((q) => Math.max(1, q - 1))} disabled={qty <= 1} aria-label="Kamaytirish">−</button>
          <b>{qty}</b>
          <button type="button" onClick={() => setQty((q) => Math.min(max || 1, q + 1))} disabled={out || qty >= max} aria-label="Oshirish">+</button>
        </div>
      </div>

      {!out && qty >= max && (
        <div className="note warn">
          <Icon name="i-alert" />
          Omborda jami {max} dona mavjud — bundan ortiq qo'shib bo'lmaydi.
        </div>
      )}

      {opt && (
        <div className="note ok">
          <Icon name="i-check" />
          Optom narx qo'llandi: 1 dona = {fmt(p.optom_price)} so'm
        </div>
      )}

      <div className="srow total">
        <span>Jami</span>
        <b>{som(qty * price)}</b>
      </div>

      <button type="button" className="btn primary block" disabled={out} onClick={() => onAdd(qty)}>
        <Icon name="i-cart" /> {out ? "Omborda yo'q" : `Savatga qo'shish · ${som(qty * price)}`}
      </button>
    </Sheet>
  )
}

/* ---------------- savat ---------------- */
function CartTab({ items, total, count, threshold, onChangeQty, onCheckout, onGoCatalog }) {
  if (!items.length) {
    return (
      <Empty icon="i-cart" title="Savat bo'sh" text="Katalogdan mahsulot tanlab, savatga qo'shing.">
        <button type="button" className="btn primary sm" onClick={onGoCatalog}>Katalogga o'tish</button>
      </Empty>
    )
  }
  return (
    <>
      <div className="card">
        {items.map(({ p, qty, price }) => (
          <div className="citem" key={p.id}>
            <div className="pimg sm" style={{ backgroundImage: `url(${productImages(p)[0]})` }} />
            <div className="ci-info">
              <b>{p.name} <span style={{ fontWeight: 600, color: 'var(--coal-400)' }}>· {p.weight}</span></b>
              <small>{fmt(price)} so'm/dona{qty >= threshold ? ' · optom' : ''}</small>
              {qty >= p.stock && <small className="stock-cap">Maksimal qoldiq: {p.stock} dona</small>}
            </div>
            <div className="ci-right">
              <span className="ci-sum">{som(qty * price)}</span>
              <div className="qty sm">
                <button type="button" onClick={() => onChangeQty(p, qty - 1)} aria-label="Kamaytirish">−</button>
                <b>{qty}</b>
                <button type="button" onClick={() => onChangeQty(p, qty + 1)} disabled={qty >= p.stock} aria-label="Oshirish">+</button>
              </div>
            </div>
          </div>
        ))}
      </div>

      <div className="card">
        <div className="srow"><span>Mahsulotlar</span><b>{count} dona</b></div>
        <div className="srow"><span>Yetkazib berish</span><b>Bepul</b></div>
        <div className="srow total"><span>Jami</span><b>{som(total)}</b></div>
      </div>

      <div className="note">
        <Icon name="i-alert" />
        <span>{threshold} dona va undan ko'p miqdorga optom narx avtomatik qo'llanadi. To'lov — buyurtma qabul qilingandan so'ng: naqd yoki karta.</span>
      </div>

      <button type="button" className="btn primary block" onClick={onCheckout}>
        <Icon name="i-receipt" /> Buyurtma berish · {som(total)}
      </button>
    </>
  )
}

/* ---------------- buyurtma rasmiylashtirish ---------------- */
// Buyurtma tokenlari (faqat shu qurilmada). Server tokenning hashini saqlaydi, tokenning o'zini emas.
const ORDER_TOKENS_KEY = 'bd_order_tokens'
function rememberOrder(o) {
  if (!o || !o.access_token) return
  const list = loadLS(ORDER_TOKENS_KEY, []).filter((x) => x.id !== o.id)
  saveLS(ORDER_TOKENS_KEY, [...list, { id: o.id, code: o.code, token: o.access_token }])
}
function orderTokenFor(id) {
  const x = loadLS(ORDER_TOKENS_KEY, []).find((y) => y.id === id)
  return x ? x.token : ''
}

function CheckoutSheet({ items, total, threshold, onClose, onSuccess, toast }) {
  const uid = useId()
  const [name, setName] = useState(() => loadLS('bd_name', ''))
  const [phone, setPhoneVal] = useState(() => loadLS('bd_phone', ''))
  const [address, setAddress] = useState(() => loadLS('bd_address', ''))
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)

  const submit = async () => {
    if (normPhone(phone).length < 9) return toast("Telefon raqamini to'g'ri kiriting")
    if (!address.trim()) return toast('Yetkazib berish manzilini kiriting')
    if (!items.length) return toast("Savat bo'sh")
    setBusy(true)
    try {
      const order = await api.post('/api/orders', {
        customer_name: name.trim(),
        phone: phone.trim(),
        address: address.trim(),
        note: note.trim(),
        items: items.map(({ p, qty }) => ({ product_id: p.id, qty })),
      })
      rememberOrder(order)
      onSuccess(order, { name, phone, address })
    } catch (e) {
      toast(errText(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Sheet title="Buyurtma berish" onClose={onClose}>
      <div className="card">
        {items.map(({ p, qty, price }) => (
          <div className="srow" key={p.id} style={{ fontSize: 11.5 }}>
            <span>{p.name} {p.weight} × {qty}</span>
            <b>{som(qty * price)}</b>
          </div>
        ))}
        <div className="srow total"><span>Jami</span><b>{som(total)}</b></div>
      </div>

      <div className="fld">
        <label htmlFor={uid + '-name'}>Ismingiz (ixtiyoriy)</label>
        <input id={uid + '-name'} className="inp" placeholder="Masalan: Dilnoza Rahimova" value={name} onChange={(e) => setName(e.target.value)} />
      </div>
      <div className="fld">
        <label htmlFor={uid + '-phone'}>Telefon raqam *</label>
        <input id={uid + '-phone'} className="inp" type="tel" inputMode="tel" placeholder="+998 90 123 45 67" value={phone} onChange={(e) => setPhoneVal(e.target.value)} />
      </div>
      <div className="fld">
        <label htmlFor={uid + '-addr'}>Yetkazib berish manzili *</label>
        <input id={uid + '-addr'} className="inp" placeholder="Tuman, mavze, ko'cha, uy" value={address} onChange={(e) => setAddress(e.target.value)} />
      </div>
      <div className="fld">
        <label htmlFor={uid + '-note'}>Izoh (ixtiyoriy)</label>
        <textarea id={uid + '-note'} className="inp" rows={2} placeholder="Masalan: Ertalab 10:00 gacha yetkazib bering" value={note} onChange={(e) => setNote(e.target.value)} />
      </div>

      <div className="note">
        <Icon name="i-alert" />
        To'lov buyurtma qabul qilingandan so'ng amalga oshiriladi: naqd yoki karta.
      </div>

      <button type="button" className="btn primary block" disabled={busy} onClick={submit}>
        <Icon name="i-send" /> {busy ? 'Yuborilmoqda…' : `Buyurtmani yuborish · ${som(total)}`}
      </button>
    </Sheet>
  )
}

function SuccessSheet({ order, onOrders, onClose }) {
  return (
    <Sheet title="Buyurtma" onClose={onClose} center>
      <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', textAlign: 'center', gap: 8, padding: '6px 0 4px' }}>
        <div className="stateico" style={{ background: 'var(--green-soft)', color: 'var(--green)', width: 54, height: 54, borderRadius: 17 }}>
          <Icon name="i-check" />
        </div>
        <b style={{ fontSize: 17, fontWeight: 800 }}>Buyurtma qabul qilindi!</b>
        <div style={{ fontSize: 13, fontWeight: 700 }}>№ {order.code} · {som(order.total)}</div>
        <small style={{ fontSize: 11.5, color: 'var(--coal-500)', lineHeight: 1.55, maxWidth: 280 }}>
          Operator tez orada siz bilan bog'lanadi. To'lov buyurtma qabul qilingandan so'ng — naqd yoki karta.
        </small>
      </div>
      <button type="button" className="btn primary block" onClick={onOrders}>
        <Icon name="i-receipt" /> Buyurtmalarim
      </button>
      <button type="button" className="btn ghost block" onClick={onClose}>Katalogga qaytish</button>
    </Sheet>
  )
}

/* ---------------- buyurtmalarim ---------------- */
function OrdersTab({ toast, onGoCatalog }) {
  const [orders, setOrders] = useState(null)
  const [state, setState] = useState({ loading: false, error: null })
  const [busy, setBusy] = useState(null)
  const [confirmOrder, setConfirmOrder] = useState(null)

  const fetchOrders = useCallback(async () => {
    const tokens = loadLS(ORDER_TOKENS_KEY, []).map((x) => x.token)
    if (!tokens.length) {
      setOrders([])
      setState({ loading: false, error: null })
      return
    }
    setState({ loading: true, error: null })
    try {
      const r = await api.post('/api/orders/my', { tokens })
      setOrders(r.orders || [])
      setState({ loading: false, error: null })
    } catch (e) {
      setState({ loading: false, error: errText(e) })
    }
  }, [])

  useEffect(() => {
    fetchOrders()
  }, [fetchOrders])

  const confirmCancel = async () => {
    const o = confirmOrder
    if (!o) return
    setConfirmOrder(null)
    setBusy(o.id)
    try {
      await api.post(`/api/orders/${o.id}/cancel`, {}, { headers: { 'X-Order-Token': orderTokenFor(o.id) } })
      toast(`Buyurtma № ${o.code} bekor qilindi`)
      fetchOrders()
    } catch (e) {
      toast(errText(e))
    } finally {
      setBusy(null)
    }
  }

  return (
    <>
      <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
        <div className="slabel">Buyurtmalarim</div>
        <small style={{ fontSize: 12, color: 'var(--coal-500)', fontWeight: 600 }}>
          Buyurtmalar shu qurilmada saqlangan buyurtma kodlari bo'yicha ko'rsatiladi.
        </small>
      </div>

      {state.loading && <Loading text="Buyurtmalar yuklanmoqda…" />}
      {state.error && <ErrorState text={state.error} onRetry={() => fetchOrders()} />}

      {!state.loading && !state.error && orders && orders.length === 0 && (
        <Empty icon="i-receipt" title="Buyurtmalar topilmadi" text="Hozircha buyurtma bermagansiz.">
          <button type="button" className="btn primary sm" onClick={onGoCatalog}>Katalogga o'tish</button>
        </Empty>
      )}

      {!state.loading && orders && orders.length > 0 && orders.map((o) => {
        const st = orderStatus(o.status)
        const canCancel = o.status === 'yangi' || o.status === 'qabul_qilindi'
        return (
          <div className="ocard" key={o.id}>
            <div className="ohead">
              <span className="onum">№ {o.code}</span>
              <span className={'bg ' + st.cls}>{st.label}</span>
            </div>
            <div className="oitems">
              {o.items.map((it, i) => (
                <div key={i}>{it.name} {it.weight} × {it.qty}</div>
              ))}
            </div>
            {o.note && <div className="onote">Izoh: {o.note}</div>}
            <div className="ofoot">
              <span className="osum">{som(o.total)}</span>
              {canCancel && (
                <button type="button" className="btn ghost xs" disabled={busy === o.id} onClick={() => setConfirmOrder(o)}>
                  {busy === o.id ? '…' : 'Bekor qilish'}
                </button>
              )}
            </div>
            {o.status !== 'bekor' && (
              <div className="odate">To'lov: qabul qilingandan so'ng — naqd yoki karta</div>
            )}
          </div>
        )
      })}
      <ConfirmSheet
        open={!!confirmOrder}
        title="Buyurtmani bekor qilish"
        message={confirmOrder ? `№ ${confirmOrder.code} buyurtma bekor qilinsinmi?` : ''}
        confirmLabel="Ha, bekor qilish"
        onConfirm={confirmCancel}
        onCancel={() => setConfirmOrder(null)}
      />
    </>
  )
}

/* ---------------- aloqa ---------------- */
function AloqaTab({ settings }) {
  const s = settings || {}
  const tg = (s.company_telegram || '').replace('@', '')
  const tel = normPhone(s.company_phone)
  return (
    <>
      {s.company_phone && (
        <a className="mrow" href={'tel:' + tel}>
          <span className="mico"><Icon name="i-phone" /></span>
          <span>{s.company_phone}<small>Qo'ng'iroq qilish</small></span>
          <Icon name="i-chev" className="chev" />
        </a>
      )}
      {tg && (
        <a className="mrow" href={'https://t.me/' + tg} target="_blank" rel="noreferrer">
          <span className="mico"><Icon name="i-msg" /></span>
          <span>{s.company_telegram}<small>Telegram kanal</small></span>
          <Icon name="i-chev" className="chev" />
        </a>
      )}
      {s.company_address && (
        <div className="mrow" style={{ cursor: 'default' }}>
          <span className="mico"><Icon name="i-pin" /></span>
          <span>{s.company_address}<small>Ishlab chiqarish bazasi</small></span>
        </div>
      )}
      {(s.hours_week || s.hours_sun) && (
        <div className="mrow" style={{ cursor: 'default' }}>
          <span className="mico"><Icon name="i-clock" /></span>
          <span>
            {s.hours_week}
            <small>{s.hours_sun}</small>
          </span>
        </div>
      )}

      <div className="map">
        <span className="map-pin"><Icon name="i-pin" /></span>
        {s.map_url && (
          <a className="map-open" href={s.map_url} target="_blank" rel="noreferrer">Xaritada ochish</a>
        )}
      </div>

      <div className="note">
        <Icon name="i-msg" />
        <span>Buyurtmalarni <b>{s.bot_customer || '@briket_mijoz_bot'}</b> boti orqali ham berish mumkin — katalog va savat o'sha yerda.</span>
      </div>
      <div className="note ok">
        <Icon name="i-check" />
        <span>To'lov buyurtma qabul qilingandan so'ng: <b>naqd</b> yoki <b>karta</b>. Yetkazib berish — Toshkent bo'ylab bepul.</span>
      </div>
    </>
  )
}
