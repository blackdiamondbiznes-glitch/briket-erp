// MIJOZLAR ILOVASI (@briket_mijoz_bot) — katalog, savat, buyurtmalar, aloqa
import { useCallback, useEffect, useMemo, useState } from 'react'
import { api, errText } from './api'
import { Empty, ErrorState, Icon, Loading, Logo, QtyInput, Sheet, ToastHost, useConfirm, useFieldLabels, useToast } from './ui'
import Gallery, { PhotoCount, productImages } from './Gallery'
import LocationPicker, { fmtCoord } from './LocationPicker'
import { fmt, loadLS, normPhone, orderStatus, osmLink, saveLS, som } from './util'

const TABS = [
  { key: 'katalog', label: 'Katalog', icon: 'i-grid' },
  { key: 'savat', label: 'Savat', icon: 'i-cart' },
  { key: 'buyurtmalar', label: 'Buyurtmalar', icon: 'i-receipt' },
  { key: 'aloqa', label: 'Aloqa', icon: 'i-phone' },
]

const DEFAULT_PRICE_TEXT = 'Narx kelishiladi'

// Katalog narx siyosati: admin «Sozlamalar → Katalog»da boshqaradi.
// Oddiy (1 dona) narx doim ko'rinadi. Chegirma qoidasi o'chiq bo'lsa — katta hajm/optom uchun
// «Narx kelishiladi» (catalog_price_text) ko'rsatiladi va narx jim pasaymaydi.
// Qoida yoqilgan bo'lsa — admin belgilagan chegara + chegirma.
function discCfg(settings) {
  const s = settings || {}
  return {
    enabled: String(s.discount_enabled || '0') === '1',
    minQty: Math.max(1, parseInt(s.discount_min_qty || '100', 10) || 100),
    type: String(s.discount_type || 'percent') === 'amount' ? 'amount' : 'percent',
    value: Math.max(0, parseInt(s.discount_value || '0', 10) || 0),
  }
}

function priceFor(p, qty, cfg) {
  const base = Number(p.base_price) || 0
  if (!cfg.enabled || cfg.value <= 0 || qty < cfg.minQty) return base
  if (cfg.type === 'percent') return Math.max(0, Math.round(base * (1 - Math.min(100, cfg.value) / 100)))
  return Math.max(0, base - cfg.value)
}

// Katta hajm/optom uchun izoh: o'chiq → sozlangan matn («Narx kelishiladi»), yoqilgan → chegirma matni
function bulkNote(cfg, settings) {
  if (cfg.enabled && cfg.value > 0) return discLabel(cfg, settings)
  if (cfg.enabled) return ''
  return String((settings && settings.catalog_price_text) || '').trim() || DEFAULT_PRICE_TEXT
}

function discLabel(cfg, settings) {
  const custom = String((settings && settings.catalog_discount_text) || '').trim()
  if (custom) return custom
  if (cfg.type === 'amount') return `${cfg.minQty}+ dona — ${fmt(cfg.value)} so'm chegirma`
  return `${cfg.minQty}+ dona — ${cfg.value}% chegirma`
}

export default function MijozApp() {
  useFieldLabels()
  return (
    <ToastHost bottom={96}>
      <MijozInner />
    </ToastHost>
  )
}

function MijozInner() {
  const toast = useToast()
  const [products, setProducts] = useState([])
  const [settings, setSettings] = useState({})
  const [state, setState] = useState({ loading: true, error: null })
  const [tab, setTab] = useState('katalog')
  const [cart, setCart] = useState(() => loadLS('bd_cart', {}))
  const [detail, setDetail] = useState(null)
  const [checkout, setCheckout] = useState(false)
  const [success, setSuccess] = useState(null)
  const [phone, setPhone] = useState(() => loadLS('bd_phone', ''))
  // Telegram holati: { in_telegram, verified, phone, full_name, is_blocked, customer_bot_username }
  const [me, setMe] = useState(null)

  const refreshMe = useCallback(async () => {
    try {
      const r = await api.get('/api/mijoz/me')
      setMe(r)
      return r
    } catch (e) {
      const r = { in_telegram: false, verified: false, customer_bot_username: 'briket_mijoz_bot' }
      setMe(r)
      return r
    }
  }, [])

  useEffect(() => {
    refreshMe()
  }, [refreshMe])

  useEffect(() => {
    window.scrollTo(0, 0)
  }, [tab])

  const load = useCallback(async () => {
    try {
      setState({ loading: true, error: null })
      const [cat, st] = await Promise.all([api.get('/api/catalog'), api.get('/api/settings/public')])
      const plist = cat.products || []
      setProducts(plist)
      setSettings(st || {})
      // Savatni yangi katalogga moslash: o'chirilgan / tugagan mahsulot olib tashlanadi,
      // miqdor qoldiqdan oshmaydi (eski savat «ko'rinmas» bo'lib qolmasin).
      setCart((prev) => {
        const next = {}
        for (const p of plist) {
          const q = prev[p.id]
          if (q > 0 && p.is_active && p.stock > 0) next[p.id] = Math.min(q, p.stock)
        }
        const keys = Object.keys(next)
        const same = keys.length === Object.keys(prev).length && keys.every((k) => next[k] === prev[k])
        return same ? prev : next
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

  const cfg = useMemo(() => discCfg(settings), [settings])
  const bulk = bulkNote(cfg, settings)

  const cartItems = useMemo(() => {
    return products
      .filter((p) => cart[p.id] > 0)
      .map((p) => ({ p, qty: cart[p.id], price: priceFor(p, cart[p.id], cfg) }))
  }, [products, cart, cfg])

  const total = cartItems.reduce((a, it) => a + it.qty * it.price, 0)
  const count = cartItems.reduce((a, it) => a + it.qty, 0)

  const addToCart = (p, qty) => {
    setCart((prev) => ({ ...prev, [p.id]: Math.max(0, Math.min(qty, p.stock)) }))
  }
  const setCartQty = (p, qty) => {
    setCart((prev) => {
      const next = { ...prev }
      const q = Math.max(0, Math.min(Number(qty) || 0, p.stock))
      if (q <= 0) delete next[p.id]
      else next[p.id] = q
      return next
    })
  }

  // «Yana buyurtma berish»: eski buyurtma tarkibini savatga qaytaradi (ombor qoldig'i bo'yicha)
  const reorder = (o) => {
    const next = {}
    let skipped = 0
    for (const it of o.items || []) {
      const p = products.find((x) => x.id === it.product_id)
      if (!p || !p.is_active || p.stock <= 0) {
        skipped += 1
        continue
      }
      const q = Math.min(p.stock, (next[p.id] || 0) + (Number(it.qty) || 0))
      if (q > 0) next[p.id] = q
    }
    if (!Object.keys(next).length) {
      toast("Bu buyurtmadagi mahsulotlar hozir omborda yo'q")
      return
    }
    setCart(next)
    saveLS('bd_cart', next)
    setTab('savat')
    toast(skipped ? "Ba'zi mahsulotlar omborda yo'q — savatga qo'shilmadi" : "Buyurtma savatga qo'shildi")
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
    buyurtmalar: ['Buyurtmalarim', 'Shu qurilmada'],
    aloqa: ['Aloqa', 'Black Diamond'],
  }[tab]

  const brand = String(settings.catalog_title || '').trim() || 'BLACK DIAMOND'
  const intro = String(settings.catalog_intro || '').trim()
  const footer = String(settings.catalog_footer_text || '').trim()
  const hasDisc = cfg.enabled && cfg.value > 0

  return (
    <div className="m-root">
      <div className="m-screen">
        <header className="chead">
          <div className="cbrand">
            <Logo kind="d" />
            <div>
              <b>{brand}</b>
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
                    {intro && <div className="catintro">{intro}</div>}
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
                              <span className="plabel">Narx</span>
                              <span className="pval big">{fmt(p.base_price)} <i>so'm</i></span>
                            </div>
                            {hasDisc && (
                              <div className="optbox">
                                <span className="plabel">{cfg.minQty}+ dona</span>
                                <span className="pval">{fmt(priceFor(p, cfg.minQty, cfg))} so'm</span>
                              </div>
                            )}
                            {!cfg.enabled && bulk && (
                              <div className="optbox free">
                                <span className="plabel">Katta hajmda</span>
                                <span className="pval">{bulk}</span>
                              </div>
                            )}
                          </div>
                          {hasDisc && <div className="pdisc">{discLabel(cfg, settings)}</div>}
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
                    {footer && <div className="catfoot">{footer}</div>}
                  </>
                )}
              </>
            )}

            {tab === 'savat' && (
              <CartTab items={cartItems} count={count} cfg={cfg} bulk={bulk} onChangeQty={setCartQty} onCheckout={() => setCheckout(true)} onGoCatalog={() => setTab('katalog')} />
            )}

            {tab === 'buyurtmalar' && (
              <OrdersTab
                toast={toast}
                cfg={cfg}
                onReorder={reorder}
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
            inCart={cart[detail.id] || 0}
            cfg={cfg}
            settings={settings}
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
            me={me}
            refreshMe={refreshMe}
            items={cartItems}
            total={total}
            cfg={cfg}
            bulk={bulk}
            onClose={() => setCheckout(false)}
            onSuccess={onOrderSuccess}
            toast={toast}
          />
        )}

        {success && (
          <SuccessSheet
            order={success}
            cfg={cfg}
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
function ProductSheet({ p, inCart, cfg, settings, onAdd, onClose }) {
  const out = p.stock <= 0
  const max = Math.max(1, p.stock)
  const [qty, setQty] = useState(() => (inCart > 0 ? Math.min(inCart, max) : 1))
  const hasDisc = cfg.enabled && cfg.value > 0
  const bulk = bulkNote(cfg, settings)
  const applied = hasDisc && qty >= cfg.minQty
  const price = priceFor(p, qty, cfg)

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
          <span className="plabel">1 dona</span>
          <span className="pval">{fmt(applied ? price : p.base_price)} so'm</span>
        </div>
        {hasDisc && (
          <div className={'dbox' + (applied ? ' opt' : '')}>
            <span className="plabel">{cfg.minQty}+ dona</span>
            <span className="pval">{fmt(priceFor(p, Math.max(qty, cfg.minQty), cfg))} so'm</span>
          </div>
        )}
        {!cfg.enabled && bulk && (
          <div className="dbox free">
            <span className="plabel">Katta hajmda</span>
            <span className="pval">{bulk}</span>
          </div>
        )}
      </div>

      <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
        <div>
          <div className="slabel">Miqdor</div>
          <div className="stockrow" style={{ marginTop: 2 }}>
            <span className="dot" style={{ background: out ? 'var(--red)' : p.low_stock ? 'var(--amber)' : 'var(--green)' }} />
            {out ? "Omborda yo'q" : `Omborda: ${p.stock} dona`}
          </div>
        </div>
        <QtyInput value={qty} onChange={setQty} min={1} max={max} disabled={out} label="Miqdor" />
      </div>

      {applied && (
        <div className="note ok">
          <Icon name="i-check" />
          {discLabel(cfg, settings)}: 1 dona = {fmt(price)} so'm
        </div>
      )}

      <div className="srow total">
        <span>Jami</span>
        <b>{som(qty * price)}</b>
      </div>

      <button type="button" className="btn primary block" disabled={out} onClick={() => onAdd(Math.min(qty, max))}>
        <Icon name="i-cart" /> {out ? "Omborda yo'q" : `Savatga qo'shish · ${som(qty * price)}`}
      </button>
    </Sheet>
  )
}

/* ---------------- savat ---------------- */
function CartTab({ items, count, cfg, bulk, onChangeQty, onCheckout, onGoCatalog }) {
  const total = items.reduce((a, it) => a + it.qty * it.price, 0)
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
              <small>
                {`${fmt(price)} so'm/dona`}
                {cfg.enabled && cfg.value > 0 && qty >= cfg.minQty ? ' · chegirma' : ''}
                {qty >= p.stock ? ` · omborda ${p.stock} dona` : ''}
              </small>
            </div>
            <div className="ci-right">
              <span className="ci-sum">{som(qty * price)}</span>
              <QtyInput
                value={qty}
                onChange={(q) => onChangeQty(p, q)}
                min={0}
                max={p.stock}
                small
                label={`${p.name}: miqdor`}
              />
            </div>
          </div>
        ))}
      </div>

      <div className="card">
        <div className="srow"><span>Mahsulotlar</span><b>{count} dona</b></div>
        <div className="srow"><span>Yetkazib berish</span><b>Bepul</b></div>
        <div className="srow total"><span>Jami</span><b>{som(total)}</b></div>
        {!cfg.enabled && bulk && count >= cfg.minQty && (
          <div className="srow"><span>Katta hajmda</span><b>{bulk}</b></div>
        )}
      </div>

      <button type="button" className="btn primary block" onClick={onCheckout}>
        <Icon name="i-receipt" /> {`Buyurtma berish · ${som(total)}`}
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

function fmtPhone(p) {
  const d = String(p || '').replace(/\D/g, '')
  if (d.length === 12 && d.startsWith('998')) {
    return `+998 ${d.slice(3, 5)} ${d.slice(5, 8)} ${d.slice(8, 10)} ${d.slice(10, 12)}`
  }
  return d ? '+' + d : ''
}

function botLink(me) {
  return 'https://t.me/' + ((me && me.customer_bot_username) || 'briket_mijoz_bot')
}

function openBot(me) {
  const tg = window.Telegram && window.Telegram.WebApp
  const url = botLink(me)
  try {
    if (tg && typeof tg.openTelegramLink === 'function' && tg.initData) {
      tg.openTelegramLink(url)
      return
    }
  } catch (e) {
    /* fallback */
  }
  window.open(url, '_blank', 'noopener')
}

function CheckoutSheet({ me, refreshMe, items, total, cfg, bulk, onClose, onSuccess, toast }) {
  const [name, setName] = useState(() => loadLS('bd_name', '') || (me && me.full_name) || '')
  const [phone, setPhoneVal] = useState(() => loadLS('bd_phone', ''))
  const [address, setAddress] = useState(() => loadLS('bd_address', ''))
  const [note, setNote] = useState('')
  const [mapUrl, setMapUrl] = useState('')
  const [picked, setPicked] = useState(null)
  const [picker, setPicker] = useState(false)
  const [busy, setBusy] = useState(false)
  const [verifying, setVerifying] = useState(false)
  const [verifyMsg, setVerifyMsg] = useState('')
  const count = items.reduce((a, it) => a + it.qty, 0)
  const verified = !!(me && me.in_telegram && me.verified && !me.is_blocked)

  useEffect(() => {
    if (me && me.full_name) setName((prev) => prev || me.full_name)
  }, [me])

  // Tasdiqlash bot chatida bo'lgan bo'lsa (eski Telegram mijozlari javob qaytarmaydi) — holatni qayta so'raymiz
  const pollMe = async (tries = 6) => {
    for (let i = 0; i < tries; i++) {
      await new Promise((res) => setTimeout(res, 1500))
      const r = await refreshMe()
      if (r && r.verified) return true
    }
    return false
  }

  const verifyPhone = () => {
    const tg = window.Telegram && window.Telegram.WebApp
    setVerifyMsg('')
    if (!tg || typeof tg.requestContact !== 'function') {
      setVerifyMsg("Telegram ilovangiz bu funksiyani qo'llab-quvvatlamaydi. Botga o'tib, «📱 Raqamni tasdiqlash» tugmasini bosing.")
      return
    }
    setVerifying(true)
    try {
      tg.requestContact(async (sent, event) => {
        try {
          const status = event && event.status
          if (!sent || status === 'cancelled') {
            setVerifyMsg("Raqam ulashilmadi. Buyurtma berish uchun raqamni tasdiqlash kerak.")
            return
          }
          if (event && event.response) {
            const r = await api.post('/api/mijoz/verify-contact', { response: event.response })
            await refreshMe()
            if (r && r.verified) {
              toast('Raqamingiz tasdiqlandi')
              return
            }
          }
          const ok = await pollMe()
          if (ok) toast('Raqamingiz tasdiqlandi')
          else setVerifyMsg("Tasdiqlash hali ko'rinmadi. Bot chatida «📱 Raqamni tasdiqlash» tugmasini bosgan bo'lsangiz, biroz kutib «Tekshirish»ni bosing.")
        } catch (e) {
          setVerifyMsg(errText(e))
        } finally {
          setVerifying(false)
        }
      })
    } catch (e) {
      setVerifying(false)
      setVerifyMsg("Raqamni so'rab bo'lmadi. Bot orqali tasdiqlang.")
    }
  }

  const submit = async () => {
    if (!verified) return
    if (!address.trim()) return toast('Yetkazib berish manzilini kiriting')
    if (!items.length) return toast("Savat bo'sh")
    setBusy(true)
    try {
      const payload = {
        customer_name: name.trim(),
        phone: phone.trim(),
        address: address.trim(),
        note: note.trim(),
        items: items.map(({ p, qty }) => ({ product_id: p.id, qty })),
      }
      const link = mapUrl.trim()
      if (picked) {
        payload.lat = picked.lat
        payload.lon = picked.lon
      }
      if (link) payload.map_url = link
      else if (picked) payload.map_url = osmLink(picked.lat, picked.lon)
      const order = await api.post('/api/orders', payload)
      rememberOrder(order)
      onSuccess(order, { name, phone: (me && me.phone) || phone, address })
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
          <div className="srow" key={p.id} style={{ fontSize: 12.5 }}>
            <span>{p.name} {p.weight} × {qty}</span>
            <b>{som(qty * price)}</b>
          </div>
        ))}
        <div className="srow total"><span>Jami</span><b>{som(total)}</b></div>
        {!cfg.enabled && bulk && count >= cfg.minQty && (
          <div className="srow"><span>Katta hajmda</span><b>{bulk}</b></div>
        )}
      </div>

      {!me && <Loading text="Tekshirilmoqda…" />}

      {me && !me.in_telegram && (
        <div className="verifycard" data-case="outside">
          <div className="stateico" style={{ background: 'var(--blue-soft)', color: '#2456B8' }}><Icon name="i-msg" /></div>
          <b>Buyurtma berish uchun Telegram bot orqali kiring</b>
          <small>Katalogni hamma ko'ra oladi. Buyurtma esa faqat Telegram'da ochilgan katalogdan, raqami tasdiqlangan mijozlardan qabul qilinadi.</small>
          <button type="button" className="btn primary block" onClick={() => openBot(me)}>
            <Icon name="i-msg" /> Telegram botda ochish
          </button>
        </div>
      )}

      {me && me.in_telegram && me.is_blocked && (
        <div className="note err" data-case="blocked">
          <Icon name="i-alert" />
          <span>Sizning hisobingiz buyurtma berish uchun cheklangan.{me.blocked_reason ? ` Sabab: ${me.blocked_reason}` : ''}</span>
        </div>
      )}

      {me && me.in_telegram && !me.is_blocked && !me.verified && (
        <div className="verifycard" data-case="unverified">
          <div className="stateico" style={{ background: 'var(--amber-soft)', color: '#8A5E0B' }}><Icon name="i-phone" /></div>
          <b>Soxta buyurtmalarni oldini olish uchun Telegram raqamingizni 1 marta tasdiqlang</b>
          <small>Telegram sizning haqiqiy raqamingizni yuboradi — qo'lda yozish shart emas. Keyingi safar qayta so'ralmaydi.</small>
          <button type="button" className="btn primary block" disabled={verifying} onClick={verifyPhone}>
            <Icon name="i-phone" /> {verifying ? 'Kutilmoqda…' : '📱 Raqamni tasdiqlash'}
          </button>
          {verifyMsg && (
            <>
              <div className="note warn" style={{ width: '100%' }}><Icon name="i-alert" /><span>{verifyMsg}</span></div>
              <div className="btnrow" style={{ width: '100%' }}>
                <button type="button" className="btn ghost sm" onClick={async () => { const r = await refreshMe(); if (!(r && r.verified)) toast('Hali tasdiqlanmagan') }}>Tekshirish</button>
                <button type="button" className="btn ghost sm" onClick={() => openBot(me)}>Botni ochish</button>
              </div>
            </>
          )}
        </div>
      )}

      {verified && (
      <>
      <div className="fld">
        <label>Ismingiz (ixtiyoriy)</label>
        <input className="inp" placeholder="Masalan: Dilnoza Rahimova" value={name} onChange={(e) => setName(e.target.value)} />
      </div>
      <div className="fld">
        <label>Telefon raqam</label>
        <div className="verifiedphone" data-case="verified">
          <Icon name="i-check" />
          <b>{fmtPhone(me.phone)}</b>
          <span>· Tasdiqlangan</span>
        </div>
      </div>
      <div className="fld">
        <label>Yetkazib berish manzili *</label>
        <input className="inp" placeholder="Tuman, mavze, ko'cha, uy" value={address} onChange={(e) => setAddress(e.target.value)} />
      </div>

      <div className="fld">
        <label>Xaritadagi joylashuv (ixtiyoriy)</label>
        {picked && !picker ? (
          <>
            <div className="maploc">
              <Icon name="i-pin" />
              <span>Joylashuv: {fmtCoord(picked.lat)}, {fmtCoord(picked.lon)}</span>
              <a href={osmLink(picked.lat, picked.lon)} target="_blank" rel="noreferrer">Xaritada ochish</a>
            </div>
            <div className="btnrow" style={{ marginTop: 6 }}>
              <button type="button" className="btn ghost sm" onClick={() => setPicker(true)}>O'zgartirish</button>
              <button type="button" className="btn ghost sm" onClick={() => setPicked(null)}>Olib tashlash</button>
            </div>
          </>
        ) : !picker ? (
          <button type="button" className="btn ghost block sm" onClick={() => setPicker(true)}>
            <Icon name="i-pin" /> Xaritadan joylashuvni belgilash
          </button>
        ) : null}
        {picker && (
          <LocationPicker
            initial={picked}
            onCancel={() => setPicker(false)}
            onPick={(p) => { setPicked(p); setPicker(false) }}
          />
        )}
      </div>
      <div className="fld">
        <label>Xarita havolasi (ixtiyoriy)</label>
        <input
          className="inp"
          inputMode="url"
          placeholder="https://maps.google.com/... yoki Yandex xarita havolasi"
          value={mapUrl}
          onChange={(e) => setMapUrl(e.target.value)}
        />
      </div>
      <div className="fld">
        <label>Izoh (ixtiyoriy)</label>
        <textarea className="inp" rows={2} placeholder="Masalan: Ertalab 10:00 gacha yetkazib bering" value={note} onChange={(e) => setNote(e.target.value)} />
      </div>

      <div className="note">
        <Icon name="i-alert" />
        To'lov buyurtma qabul qilingandan so'ng amalga oshiriladi: naqd yoki karta.
      </div>

      <button type="button" className="btn primary block" disabled={busy} onClick={submit}>
        <Icon name="i-send" /> {busy ? 'Yuborilmoqda…' : `Buyurtmani yuborish · ${som(total)}`}
      </button>
      </>
      )}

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
        <b style={{ fontSize: 18, fontWeight: 800 }}>Buyurtma qabul qilindi!</b>
        <div style={{ fontSize: 14, fontWeight: 700 }}>№ {order.code}{` · ${som(order.total)}`}</div>
        <small style={{ fontSize: 12.5, color: 'var(--coal-500)', lineHeight: 1.55, maxWidth: 280 }}>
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
function OrdersTab({ toast, onReorder, onGoCatalog }) {
  const [confirm, confirmNode] = useConfirm()
  const [orders, setOrders] = useState(null)
  const [state, setState] = useState({ loading: false, error: null })
  const [busy, setBusy] = useState(null)

  const fetchOrders = useCallback(async () => {
    const tokens = loadLS(ORDER_TOKENS_KEY, []).map((x) => x.token)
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

  const cancel = async (o) => {
    const ok = await confirm({
      title: 'Buyurtmani bekor qilish',
      text: `№ ${o.code} buyurtma bekor qilinsinmi? Bekor qilingandan keyin uni qayta tiklab bo'lmaydi.`,
      okLabel: 'Ha, bekor qilish',
      cancelLabel: "Yo'q",
      danger: true,
    })
    if (!ok) return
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
        <small style={{ fontSize: 11.5, color: 'var(--coal-400)', fontWeight: 600 }}>
          Buyurtmalar shu qurilmada saqlangan buyurtma kodlari bo'yicha ko'rsatiladi.
        </small>
      </div>

      {state.loading && <Loading text="Buyurtmalar yuklanmoqda…" />}
      {state.error && <ErrorState text={state.error} onRetry={() => fetchOrders()} />}

      {!state.loading && !state.error && orders && orders.length === 0 && (
        <Empty icon="i-receipt" title="Buyurtmalar topilmadi" text="Hozircha bu qurilmadan buyurtma bermagansiz.">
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
              <div className="oacts">
                <button type="button" className="btn ghost xs" onClick={() => onReorder(o)}>
                  <Icon name="i-cart" /> Yana buyurtma berish
                </button>
                {canCancel && (
                  <button type="button" className="btn ghost xs" disabled={busy === o.id} onClick={() => cancel(o)}>
                    {busy === o.id ? '…' : 'Bekor qilish'}
                  </button>
                )}
              </div>
            </div>
            {o.status !== 'bekor' && (
              <div className="odate">To'lov: qabul qilingandan so'ng — naqd yoki karta</div>
            )}
          </div>
        )
      })}
      {confirmNode}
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
