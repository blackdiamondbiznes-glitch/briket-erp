// ADMIN PANEL — Briket ERP
import { useCallback, useEffect, useId, useMemo, useState } from 'react'
import { api, errText } from './api'
import { productImages } from './Gallery'
import { ConfirmSheet, DateInput, Empty, ErrorState, Icon, Loading, Logo, Sheet, ToastHost, useToast } from './ui'
import { NakladnoyBody } from './Nakladnoy'
import {
  batchStatus, copyText, daysWord, dmy, fmt, fmtDateTime, loadLS, mln, orderStatus, saveLS, som, spaLink, todayInput,
  todayWord,
} from './util'

const SECTIONS = [
  { key: 'boshqaruv', label: 'Boshqaruv', icon: 'i-grid', title: 'Boshqaruv paneli' },
  { key: 'ishlab', label: 'Ishlab chiqarish', icon: 'i-factory', title: 'Ishlab chiqarish' },
  { key: 'ombor', label: 'Ombor va qadoqlash', icon: 'i-box', title: 'Ombor va qadoqlash' },
  { key: 'mahsulotlar', label: 'Mahsulotlar va narxlar', icon: 'i-tag', title: 'Mahsulotlar va narxlar' },
  { key: 'sotuv', label: 'Sotuv va yuk xatlari', icon: 'i-receipt', title: 'Sotuv va yuk xatlari' },
  { key: 'mijozlar', label: 'Mijozlar va qarzlar', icon: 'i-users', title: 'Mijozlar va qarzlar' },
  { key: 'pul', label: 'Pul va hisobotlar', icon: 'i-chart', title: 'Pul va hisobotlar' },
  { key: 'sozlama', label: 'Sozlamalar', icon: 'i-sliders', title: 'Sozlamalar' },
  { key: 'arxiv', label: 'ERP arxivi', icon: 'i-box', title: 'ERP arxivi (faqat egasi)' },
]

export default function AdminApp() {
  return (
    <ToastHost bottom={30}>
      <AdminInner />
    </ToastHost>
  )
}

function useData(loader, deps = []) {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(true)
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const r = await loader()
      setData(r)
    } catch (e) {
      setError(errText(e))
    } finally {
      setLoading(false)
    }
  }, deps)
  useEffect(() => {
    load()
  }, [load])
  return { data, error, loading, reload: load, setData }
}

function AdminInner() {
  const [section, setSection] = useState(() => loadLS('bd_admin_section', 'boshqaruv'))
  const [sotuvSub, setSotuvSub] = useState('orders')
  const [newCount, setNewCount] = useState(0)
  const [mobMenuOpen, setMobMenuOpen] = useState(false)

  const goto = (key) => {
    setSection(key)
    saveLS('bd_admin_section', key)
    setMobMenuOpen(false)
  }
  const gotoOrders = () => {
    setSotuvSub('orders')
    goto('sotuv')
  }
  const gotoYukxati = () => {
    setSotuvSub('yx')
    goto('sotuv')
  }

  useEffect(() => {
    let stop = false
    const load = async () => {
      try {
        const r = await api.get('/api/orders?status=yangi')
        if (!stop) setNewCount((r.orders || []).length)
      } catch (e) {
        /* jim */
      }
    }
    load()
    const t = setInterval(load, 25000)
    return () => {
      stop = true
      clearInterval(t)
    }
  }, [section])

  const sec = SECTIONS.find((s) => s.key === section) || SECTIONS[0]

  return (
    <div className="admin-root">
      <div className="admin">
        <div className="abody">
          <aside className="asb">
            <div className="asb-logo">
              <Logo kind="w" />
              <b>BLACK DIAMOND<i>BRIKET ERP</i></b>
            </div>
            <a className="anav asb-back" {...spaLink('/yuk')}>
              <Icon name="i-back" />
              Yuk xati
            </a>
            {SECTIONS.map((s) => (
              <button type="button" key={s.key} className={'anav' + (section === s.key ? ' on' : '')} onClick={() => goto(s.key)}>
                <Icon name={s.icon} />
                {s.label}
                {s.key === 'sotuv' && newCount > 0 && <i className="nb">{newCount}</i>}
              </button>
            ))}
            <div className="asb-user">
              <span className="av">QB</span>
              <div>
                Qodirov B.
                <small>Boshqaruvchi · egasi</small>
              </div>
            </div>
          </aside>

          <main className="amain">
            <div className="mob-admin-bar">
              <button type="button" className="mob-sec-btn" onClick={() => setMobMenuOpen(true)}>
                <Icon name={sec.icon} />
                <span className="mob-sec-lbl">{sec.label}</span>
                {newCount > 0 && <span className="nb">{newCount}</span>}
                <Icon name="i-chev" className="chev" />
              </button>
              <a className="btn ghost sm" {...spaLink('/yuk')}>
                <Icon name="i-back" /> Yuk xati
              </a>
            </div>
            <div className="atop">
              <h3>{sec.title}</h3>
              <div className="aext">
                <a {...spaLink('/mijoz')}>Mijozlar ilovasi ↗</a>
                <a {...spaLink('/yuk')}>Yuk xati ilovasi ↗</a>
              </div>
              <div className="adate">{todayWord()}</div>
            </div>
            <div className="apad">
              {section === 'boshqaruv' && <BoshqaruvSection onGoOrders={gotoOrders} onGoYukxati={gotoYukxati} />}
              {section === 'ishlab' && <IshlabSection />}
              {section === 'ombor' && <OmborSection />}
              {section === 'mahsulotlar' && <MahsulotlarSection />}
              {section === 'sotuv' && <SotuvSection sub={sotuvSub} onSub={setSotuvSub} />}
              {section === 'mijozlar' && <MijozlarSection />}
              {section === 'pul' && <PulSection />}
              {section === 'sozlama' && <SozlamaSection />}
              {section === 'arxiv' && <ArxivSection />}
            </div>
          </main>
        </div>
        {mobMenuOpen && (
          <Sheet title="Bo'limlar" onClose={() => setMobMenuOpen(false)}>
            <div className="mob-nav-list">
              {SECTIONS.map((s) => (
                <button
                  type="button"
                  key={s.key}
                  className={'mob-nav-item' + (section === s.key ? ' on' : '')}
                  onClick={() => goto(s.key)}
                >
                  <Icon name={s.icon} />
                  <span>{s.label}</span>
                  {s.key === 'sotuv' && newCount > 0 && <span className="nb">{newCount}</span>}
                </button>
              ))}
            </div>
          </Sheet>
        )}
      </div>
    </div>
  )
}

/* =====================================================================
   BOSHQARUV
   ===================================================================== */
function BoshqaruvSection({ onGoOrders, onGoYukxati }) {
  const { data, error, loading, reload } = useData(() => api.get('/api/admin/dashboard'), [])
  if (loading && !data) return <Loading />
  if (error) return <ErrorState text={error} onRetry={reload} />

  const k = data.kpi
  const chart = data.chart || []
  const max = Math.max(...chart.map((c) => c.value), 1)
  const delta = k.today_delta_pct

  return (
    <>
      <div className="kpis">
        <div className="kpi">
          <div className="kl">Bugungi sotuv</div>
          <div className="kv">{fmt(k.today_sales)} <i>so'm</i></div>
          {delta === null || delta === undefined ? (
            <div className="kd mut">Kechagi sotuv yo'q</div>
          ) : (
            <div className={'kd ' + (delta >= 0 ? 'up' : 'down')}>
              {delta >= 0 ? '▲' : '▼'} {Math.abs(delta)}% kechagiga nisbatan
            </div>
          )}
        </div>
        <div className="kpi">
          <div className="kl">Oy savdosi</div>
          <div className="kv">{fmt(k.month_sales)} <i>so'm</i></div>
          <div className="kd mut">Shu oy boshidan</div>
        </div>
        <div className="kpi">
          <div className="kl">Umumiy qarz</div>
          <div className="kv">{fmt(k.total_debt)} <i>so'm</i></div>
          <div className={'kd ' + (k.overdue_count > 0 ? 'warn' : 'up')}>
            {k.overdue_count > 0 ? `${k.overdue_count} ta muddati o'tgan` : "Muddati o'tgan qarz yo'q"}
          </div>
        </div>
        <div className="kpi">
          <div className="kl">Ombordagi mahsulot</div>
          <div className="kv">{fmt(k.stock_total)} <i>dona</i></div>
          <div className={'kd ' + (k.low_stock.length ? 'warn' : 'up')}>
            {k.low_stock.length ? `${k.low_stock.join(', ')} kam qoldi` : 'Barcha mahsulot yetarli'}
          </div>
        </div>
      </div>

      <div className="agrid g21">
        <div className="apnl">
          <h4>Kunlik sotuv — oxirgi 7 kun <span>mln so'm</span></h4>
          <div className="chart">
            {chart.map((c, i) => (
              <div className={'cbar' + (i === chart.length - 1 ? ' hot' : '')} key={c.date} title={`${dmy(c.date)}: ${som(c.value)}`}>
                <em>{c.value > 0 ? mln(c.value) : '0'}</em>
                <i style={{ height: `${Math.max(3, Math.round((c.value / max) * 78))}%` }} />
                <span>{c.label}</span>
              </div>
            ))}
          </div>
        </div>
        <div className="apnl">
          <h4>Muddati yaqin qarzlar</h4>
          {data.due.length === 0 && <div className="dueitem"><span className="grow"><b>Qarzdor do'konlar yo'q</b></span></div>}
          {data.due.map((d) => {
            const dw = daysWord(d.days_left)
            return (
              <div className="dueitem" key={d.store_id}>
                <span className="grow">
                  <b>{d.name}</b>
                  <small>{d.due_date ? `Muddat: ${dmy(d.due_date)}` : 'Muddat belgilanmagan'}</small>
                </span>
                <span className="amt">{fmt(d.debt)}</span>
                <span className={'bg ' + dw.cls}>{dw.text}</span>
              </div>
            )
          })}
        </div>
      </div>

      <div className="agrid g21">
        <div className="apnl">
          <h4>
            So'nggi buyurtmalar
            <button type="button" className="link" onClick={onGoOrders}>Barchasi →</button>
          </h4>
          <div className="tblwrap">
            <table className="tbl">
              <thead>
                <tr><th>№</th><th>Mijoz</th><th>Mahsulotlar</th><th className="r">Summa</th><th>Holat</th></tr>
              </thead>
              <tbody>
                {data.recent_orders.map((o) => {
                  const st = orderStatus(o.status)
                  return (
                    <tr key={o.id}>
                      <td className="nowrap"><b>№ {o.code}</b></td>
                      <td>{o.customer_name}<div className="muted">{fmtDateTime(o.created_at)}</div></td>
                      <td className="muted">{o.items.map((i) => `${i.name} ×${i.qty}`).join(', ')}</td>
                      <td className="r">{fmt(o.total)}</td>
                      <td><span className={'bg ' + st.cls}>{st.label}</span></td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </div>
        <div className="apnl">
          <h4>
            So'nggi yuk xatlari
            <button type="button" className="link" onClick={onGoYukxati}>Barchasi →</button>
          </h4>
          <div className="tblwrap">
            <table className="tbl">
              <thead>
                <tr><th>№</th><th>Xaridor</th><th className="r">Jami</th><th className="r">Qarz</th></tr>
              </thead>
              <tbody>
                {data.recent_yukxati.map((y) => (
                  <tr key={y.id}>
                    <td className="nowrap"><b>№ {y.number}</b><div className="muted">{dmy(y.date)}</div></td>
                    <td>{y.buyer}</td>
                    <td className="r">{fmt(y.total)}</td>
                    <td className={'r' + (y.debt > 0 ? ' neg' : '')}>{fmt(y.debt)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </>
  )
}

/* =====================================================================
   ISHLAB CHIQARISH
   ===================================================================== */
function IshlabSection() {
  const toast = useToast()
  const raw = useData(() => api.get('/api/raw-materials'), [])
  const rec = useData(() => api.get('/api/recipes'), [])
  const bat = useData(() => api.get('/api/batches'), [])

  return (
    <>
      <div className="agrid g21 first">
        <div className="apnl">
          <h4>Xomashyo qoldiqlari</h4>
          {raw.error ? <ErrorState text={raw.error} onRetry={raw.reload} /> : !raw.data ? <Loading /> : (
            <div className="tblwrap">
              <table className="tbl">
                <thead><tr><th>Xomashyo</th><th className="r">Miqdor</th><th>Izoh</th><th /></tr></thead>
                <tbody>
                  {raw.data.items.map((r) => (
                    <RawRow key={r.id} r={r} toast={toast} onSaved={raw.reload} />
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
        <div className="apnl">
          <h4>Retseptlar <span>1 dona uchun</span></h4>
          {rec.error ? <ErrorState text={rec.error} onRetry={rec.reload} /> : !rec.data ? <Loading /> : (
            <div className="tblwrap">
              <table className="tbl">
                <thead><tr><th>Mahsulot</th><th>Tarkib</th></tr></thead>
                <tbody>
                  {rec.data.items.map((r) => (
                    <tr key={r.id}>
                      <td className="nowrap"><span className="pcell">{r.product_name} · {r.weight}</span></td>
                      <td>{r.composition}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>

      <div className="agrid">
        <div className="apnl">
          <h4>Partiyalar</h4>
          {bat.error ? <ErrorState text={bat.error} onRetry={bat.reload} /> : !bat.data ? <Loading /> : (
            <div className="tblwrap">
              <table className="tbl">
                <thead>
                  <tr><th>Kod</th><th>Sana</th><th>Mahsulot</th><th className="r">Miqdor</th><th style={{ width: 170 }}>Qadoqlash</th><th>Holat</th><th /></tr>
                </thead>
                <tbody>
                  {bat.data.batches.map((b) => (
                    <BatchRow key={b.id} b={b} toast={toast} onSaved={bat.reload} />
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </>
  )
}

function RawRow({ r, toast, onSaved }) {
  const [qty, setQty] = useState(r.qty === null || r.qty === undefined ? '' : String(r.qty))
  const [note, setNote] = useState(r.note || '')
  const [busy, setBusy] = useState(false)
  const dirty = qty !== (r.qty === null || r.qty === undefined ? '' : String(r.qty)) || note !== (r.note || '')

  const save = async () => {
    setBusy(true)
    try {
      await api.patch('/api/raw-materials/' + r.id, {
        qty: qty === '' ? null : parseFloat(qty.replace(',', '.')) || 0,
        note,
      })
      toast(`«${r.name}» yangilandi`)
      onSaved()
    } catch (e) {
      toast(errText(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <tr>
      <td className="nowrap"><b>{r.name}</b></td>
      <td className="r">
        <input
          className="inp sm num" style={{ width: 76, textAlign: 'right' }} inputMode="decimal"
          value={qty} placeholder="—" onChange={(e) => setQty(e.target.value)}
        />{' '}
        <span className="muted">{r.unit}</span>
      </td>
      <td>
        <input className="inp sm" style={{ width: 110 }} value={note} placeholder={r.qty === null ? 'Yetarli' : '—'} onChange={(e) => setNote(e.target.value)} />
      </td>
      <td className="r">
        <button type="button" className="btn soft xs" disabled={!dirty || busy} onClick={save}>
          {busy ? '…' : 'Saqlash'}
        </button>
      </td>
    </tr>
  )
}

function BatchRow({ b, toast, onSaved }) {
  const [busy, setBusy] = useState(false)
  const pct = b.qty > 0 ? Math.round((b.packed / b.qty) * 100) : 0
  const st = batchStatus(b.status)

  const finish = async () => {
    setBusy(true)
    try {
      await api.patch('/api/batches/' + b.id, { packed: b.qty, status: 'tayyor' })
      toast(`${b.code} partiya qadoqlashdan chiqdi`)
      onSaved()
    } catch (e) {
      toast(errText(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <tr>
      <td className="nowrap"><b>{b.code}</b></td>
      <td className="nowrap muted">{dmy(b.date)}</td>
      <td className="nowrap">{b.product_name} · {b.weight}</td>
      <td className="r">{fmt(b.qty)} dona</td>
      <td>
        <div className="prog" style={{ margin: '4px 0 2px' }}>
          <i style={{ width: pct + '%' }} className={b.status === 'tayyor' ? '' : undefined} />
        </div>
        <div className="muted">{fmt(b.packed)} / {fmt(b.qty)} · {pct}%</div>
      </td>
      <td><span className={'bg ' + st.cls}>{st.label}</span></td>
      <td className="r">
        {b.status !== 'tayyor' ? (
          <button type="button" className="btn dark xs" disabled={busy} onClick={finish}>
            {busy ? '…' : 'Qadoqlashni yakunlash'}
          </button>
        ) : (
          <span className="muted">—</span>
        )}
      </td>
    </tr>
  )
}

/* =====================================================================
   OMBOR VA QADOQLASH
   ===================================================================== */
function OmborSection() {
  const toast = useToast()
  const prod = useData(() => api.get('/api/products'), [])
  const bat = useData(() => api.get('/api/batches'), [])

  const products = prod.data?.products || []
  const stockTotal = products.reduce((a, p) => a + p.stock, 0)
  const stockValue = products.reduce((a, p) => a + p.stock * p.base_price, 0)
  const lowCount = products.filter((p) => p.low_stock && p.is_active).length
  const queue = (bat.data?.batches || []).filter((b) => b.status !== 'tayyor')

  const finish = async (b) => {
    try {
      await api.patch('/api/batches/' + b.id, { packed: b.qty, status: 'tayyor' })
      toast(`${b.code} qadoqlashdan chiqdi`)
      bat.reload()
    } catch (e) {
      toast(errText(e))
    }
  }

  return (
    <>
      <div className="statrow">
        <div className="statpill"><Icon name="i-box" /> Ombordagi jami: <b>{fmt(stockTotal)} dona</b></div>
        <div className="statpill"><Icon name="i-wallet" /> Ombor qiymati: <b>{fmt(stockValue)} so'm</b></div>
        <div className="statpill"><Icon name="i-alert" /> Kam qolgan: <b>{lowCount} ta</b></div>
      </div>

      <div className="agrid g21 first">
        <div className="apnl">
          <h4>Ombor qoldiqlari <span>real vaqtda</span></h4>
          {prod.error ? <ErrorState text={prod.error} onRetry={prod.reload} /> : !prod.data ? <Loading /> : (
            <div className="tblwrap">
              <table className="tbl">
                <thead>
                  <tr><th>Mahsulot</th><th className="r">Narx</th><th className="r">Qoldiq</th><th className="r">Min</th><th>Holat</th></tr>
                </thead>
                <tbody>
                  {products.map((p) => (
                    <tr key={p.id}>
                      <td>
                        <span className="pcell">
                          <span className="pimg" style={{ backgroundImage: `url(${p.image})` }} />
                          {p.name} · {p.weight}
                        </span>
                      </td>
                      <td className="r">{fmt(p.base_price)}</td>
                      <td className="r"><b>{fmt(p.stock)}</b> dona</td>
                      <td className="r muted">{fmt(p.min_stock)}</td>
                      <td>
                        {!p.is_active ? <span className="bg gray">Arxivda</span>
                          : p.stock <= 0 ? <span className="bg red">Tugadi</span>
                            : p.low_stock ? <span className="bg amber">Kam qoldi</span>
                              : <span className="bg green">Yetarli</span>}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        <div className="apnl">
          <h4>Qadoqlash navbati</h4>
          {bat.error ? <ErrorState text={bat.error} onRetry={bat.reload} /> : !bat.data ? <Loading /> : queue.length === 0 ? (
            <div className="dueitem"><span className="grow"><b>Navbat bo'sh</b><small>Barcha partiyalar qadoqlangan</small></span><span className="bg green">Tayyor</span></div>
          ) : queue.map((b) => {
            const pct = b.qty > 0 ? Math.round((b.packed / b.qty) * 100) : 0
            const st = batchStatus(b.status)
            return (
              <div className="dueitem" key={b.id} style={{ flexDirection: 'column', alignItems: 'stretch', gap: 2 }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                  <span className="grow">
                    <b>{b.code} · {b.product_name} {b.weight}</b>
                    <small>{fmt(b.packed)} / {fmt(b.qty)} dona qadoqlandi</small>
                  </span>
                  <span className={'bg ' + st.cls}>{st.label}</span>
                </div>
                <div className="prog"><i style={{ width: pct + '%' }} /></div>
                <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                  <span className="muted" style={{ fontSize: 12 }}><b>{pct}%</b>{b.note ? ` · ${b.note}` : ''}</span>
                  <button type="button" className="btn dark xs" style={{ marginLeft: 'auto' }} onClick={() => finish(b)}>
                    Qadoqlashni yakunlash
                  </button>
                </div>
              </div>
            )
          })}
        </div>
      </div>

      <div className="agrid">
        <div className="apnl">
          <h4>Barcha partiyalar</h4>
          {bat.data && (
            <div className="tblwrap">
              <table className="tbl">
                <thead><tr><th>Kod</th><th>Sana</th><th>Mahsulot</th><th className="r">Miqdor</th><th className="r">Qadoq</th><th>Holat</th></tr></thead>
                <tbody>
                  {bat.data.batches.map((b) => {
                    const st = batchStatus(b.status)
                    return (
                      <tr key={b.id}>
                        <td className="nowrap"><b>{b.code}</b></td>
                        <td className="muted nowrap">{dmy(b.date)}</td>
                        <td className="nowrap">{b.product_name} · {b.weight}</td>
                        <td className="r">{fmt(b.qty)}</td>
                        <td className="r">{fmt(b.packed)}</td>
                        <td><span className={'bg ' + st.cls}>{st.label}</span></td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </>
  )
}

/* =====================================================================
   MAHSULOTLAR VA NARXLAR
   ===================================================================== */
function MahsulotlarSection() {
  const toast = useToast()
  const { data, error, loading, reload } = useData(() => api.get('/api/products'), [])
  const [newOpen, setNewOpen] = useState(false)

  if (loading && !data) return <Loading />
  if (error) return <ErrorState text={error} onRetry={reload} />

  return (
    <>
      <div className="abar">
        <h4>Mahsulotlar · {data.products.length} ta</h4>
        <span className="muted" style={{ fontSize: 12, color: 'var(--coal-400)', fontWeight: 600 }}>
          Optom chegarasi: {data.optom_threshold} dona
        </span>
        <span className="sp" />
        <button type="button" className="btn primary sm" onClick={() => setNewOpen(true)}>
          <Icon name="i-plus" /> Yangi mahsulot
        </button>
      </div>

      <div className="agrid first">
        <div className="apnl">
          <div className="tblwrap desk-tbl">
            <table className="tbl">
              <thead>
                <tr>
                  <th>Mahsulot</th><th>Og'irlik</th><th className="r">Asosiy narx</th><th className="r">Optom narx</th>
                  <th className="r">Qoldiq</th><th>Holat</th><th />
                </tr>
              </thead>
              <tbody>
                {data.products.map((p) => (
                  <AdminProductRow key={p.id} p={p} toast={toast} onSaved={reload} />
                ))}
              </tbody>
            </table>
          </div>
          <div className="mob-cards">
            {data.products.map((p) => (
              <AdminProductCard key={p.id} p={p} toast={toast} onSaved={reload} />
            ))}
          </div>
        </div>
      </div>

      <div className="agrid">
        <div className="apnl">
          <div className="note">
            <Icon name="i-alert" />
            <span>Narx va qoldiq o'zgarishi mijozlar katalogi, reklama matni va yuk xati ilovasida darhol aks etadi — barchasi bitta mahsulot bazasidan o'qiydi.</span>
          </div>
        </div>
      </div>

      {newOpen && (
        <NewProductSheet
          toast={toast}
          onClose={() => setNewOpen(false)}
          onCreated={() => {
            setNewOpen(false)
            reload()
          }}
        />
      )}
    </>
  )
}

function AdminProductRow({ p, toast, onSaved }) {
  const [base, setBase] = useState(String(p.base_price))
  const [optom, setOptom] = useState(String(p.optom_price))
  const [stock, setStock] = useState(String(p.stock))
  const [busy, setBusy] = useState(false)
  const [photosOpen, setPhotosOpen] = useState(false)

  const dirty = base !== String(p.base_price) || optom !== String(p.optom_price) || stock !== String(p.stock)

  const save = async () => {
    const bp = parseInt(base || '0', 10) || 0
    const op = parseInt(optom || '0', 10) || 0
    if (bp <= 0) return toast("Asosiy narx 0 dan katta bo'lishi kerak")
    if (op <= 0) return toast("Optom narx 0 dan katta bo'lishi kerak")
    if (op > bp) return toast("Optom narx asosiy narxdan katta bo'lmasligi kerak")
    setBusy(true)
    try {
      await api.patch('/api/products/' + p.id, {
        base_price: bp,
        optom_price: op,
        stock: parseInt(stock || '0', 10) || 0,
      })
      toast(`«${p.name}» saqlandi`)
      onSaved()
    } catch (e) {
      toast(errText(e))
    } finally {
      setBusy(false)
    }
  }

  const toggleActive = async () => {
    try {
      await api.patch('/api/products/' + p.id, { is_active: !p.is_active })
      toast(p.is_active ? `«${p.name}» arxivlandi` : `«${p.name}» faollashtirildi`)
      onSaved()
    } catch (e) {
      toast(errText(e))
    }
  }

  return (
    <>
    <tr>
      <td>
        <span className="pcell">
          <span className="pimg" style={{ backgroundImage: `url(${productImages(p)[0]})` }} />
          {p.name}
        </span>
      </td>
      <td className="nowrap">{p.weight}</td>
      <td className="r">
        <input className="inp sm num" aria-label={`${p.name} asosiy narxi`} style={{ textAlign: 'right' }} inputMode="numeric" value={base} onChange={(e) => setBase(e.target.value.replace(/\D/g, ''))} />
      </td>
      <td className="r">
        <input className="inp sm num" aria-label={`${p.name} optom narxi`} style={{ textAlign: 'right' }} inputMode="numeric" value={optom} onChange={(e) => setOptom(e.target.value.replace(/\D/g, ''))} />
      </td>
      <td className="r">
        <input className="inp sm num" aria-label={`${p.name} qoldig'i`} style={{ textAlign: 'right', width: 72 }} inputMode="numeric" value={stock} onChange={(e) => setStock(e.target.value.replace(/\D/g, ''))} />
      </td>
      <td>
        {p.is_active ? (
          p.low_stock ? <span className="bg amber">Kam qoldi</span> : <span className="bg green">Faol</span>
        ) : (
          <span className="bg gray">Arxivda</span>
        )}
      </td>
      <td className="r">
        <div className="acts">
          <button type="button" className="btn ghost xs" onClick={() => setPhotosOpen(true)}>Rasmlar ({productImages(p).length})</button>
          <button type="button" className="btn ghost xs" onClick={toggleActive}>{p.is_active ? 'Arxivlash' : 'Faollashtirish'}</button>
          <button type="button" className="btn primary xs" disabled={!dirty || busy} onClick={save}>{busy ? '…' : 'Saqlash'}</button>
        </div>
      </td>
    </tr>
    {photosOpen && (
      <ProductPhotosSheet p={p} toast={toast} onClose={() => setPhotosOpen(false)} onSaved={() => { setPhotosOpen(false); onSaved() }} />
    )}
    </>
  )
}

function AdminProductCard({ p, toast, onSaved }) {
  const uid = useId()
  const [base, setBase] = useState(String(p.base_price))
  const [optom, setOptom] = useState(String(p.optom_price))
  const [stock, setStock] = useState(String(p.stock))
  const [busy, setBusy] = useState(false)
  const [photosOpen, setPhotosOpen] = useState(false)
  const dirty = base !== String(p.base_price) || optom !== String(p.optom_price) || stock !== String(p.stock)

  const save = async () => {
    const bp = parseInt(base || '0', 10) || 0
    const op = parseInt(optom || '0', 10) || 0
    if (bp <= 0) return toast("Asosiy narx 0 dan katta bo'lishi kerak")
    if (op <= 0) return toast("Optom narx 0 dan katta bo'lishi kerak")
    if (op > bp) return toast("Optom narx asosiy narxdan katta bo'lmasligi kerak")
    setBusy(true)
    try {
      await api.patch('/api/products/' + p.id, {
        base_price: bp,
        optom_price: op,
        stock: parseInt(stock || '0', 10) || 0,
      })
      toast(`«${p.name}» saqlandi`)
      onSaved()
    } catch (e) {
      toast(errText(e))
    } finally {
      setBusy(false)
    }
  }

  const toggleActive = async () => {
    try {
      await api.patch('/api/products/' + p.id, { is_active: !p.is_active })
      toast(p.is_active ? `«${p.name}» arxivlandi` : `«${p.name}» faollashtirildi`)
      onSaved()
    } catch (e) {
      toast(errText(e))
    }
  }

  return (
    <div className="mcard">
      <div className="ohead">
        <span className="pcell">
          <span className="pimg" style={{ backgroundImage: `url(${productImages(p)[0]})` }} />
          <div>
            <b>{p.name}</b>
            <div className="muted">{p.weight}</div>
          </div>
        </span>
        {p.is_active ? (
          p.low_stock ? <span className="bg amber">Kam qoldi</span> : <span className="bg green">Faol</span>
        ) : (
          <span className="bg gray">Arxivda</span>
        )}
      </div>
      <div className="mcard-grid">
        <div className="fld">
          <label htmlFor={uid + '-b'}>Asosiy narx</label>
          <input id={uid + '-b'} className="inp sm num" inputMode="numeric" value={base} onChange={(e) => setBase(e.target.value.replace(/\D/g, ''))} />
        </div>
        <div className="fld">
          <label htmlFor={uid + '-o'}>Optom narx</label>
          <input id={uid + '-o'} className="inp sm num" inputMode="numeric" value={optom} onChange={(e) => setOptom(e.target.value.replace(/\D/g, ''))} />
        </div>
        <div className="fld">
          <label htmlFor={uid + '-s'}>Qoldiq</label>
          <input id={uid + '-s'} className="inp sm num" inputMode="numeric" value={stock} onChange={(e) => setStock(e.target.value.replace(/\D/g, ''))} />
        </div>
      </div>
      <div className="btnrow" style={{ flexWrap: 'wrap' }}>
        <button type="button" className="btn ghost sm" onClick={() => setPhotosOpen(true)}>Rasmlar ({productImages(p).length})</button>
        <button type="button" className="btn ghost sm" onClick={toggleActive}>{p.is_active ? 'Arxivlash' : 'Faollashtirish'}</button>
        <button type="button" className="btn primary sm" disabled={!dirty || busy} onClick={save}>{busy ? '…' : 'Saqlash'}</button>
      </div>
      {photosOpen && (
        <ProductPhotosSheet p={p} toast={toast} onClose={() => setPhotosOpen(false)} onSaved={() => { setPhotosOpen(false); onSaved() }} />
      )}
    </div>
  )
}

function ProductPhotosSheet({ p, toast, onClose, onSaved }) {
  const [imgs, setImgs] = useState(() => productImages(p))
  const [busy, setBusy] = useState(false)
  const save = async () => {
    if (!imgs.length) return toast('Kamida bitta rasm tanlang')
    setBusy(true)
    try {
      await api.patch('/api/products/' + p.id, { image_urls: imgs, image: imgs[0] })
      toast(`«${p.name}» rasmlari saqlandi`)
      onSaved()
    } catch (e) {
      toast(errText(e))
    } finally {
      setBusy(false)
    }
  }
  return (
    <Sheet title={`Rasmlar · ${p.name}`} onClose={onClose} center wide>
      <GalleryPicker value={imgs} onChange={setImgs} />
      <button type="button" className="btn primary block" disabled={busy} onClick={save}>
        <Icon name="i-check" /> {busy ? '…' : 'Rasmlarni saqlash'}
      </button>
    </Sheet>
  )
}

const PRESET_IMGS = [
  '/img/1kg-umumiy.jpg', '/img/1kg-old.jpg', '/img/1kg-orqa.jpg', '/img/1kg-oddiy.jpg',
  '/img/1-5kg-umumiy.jpg', '/img/1-5kg-old.jpg', '/img/1-5kg-orqa.jpg',
  '/img/2kg-umumiy.jpg', '/img/2kg-old.jpg', '/img/2kg-orqa.jpg', '/img/2kg-oddiy.jpg',
  '/img/ochiq-quti.jpg', '/img/piramida-briket.jpg', '/img/qadoqlangan-quti.jpg',
]

/** Galereya tanlash: 14 ta standartdan bir nechtasini belgilash, tartibini o'zgartirish, URL qo'shish. */
function GalleryPicker({ value, onChange }) {
  const [url, setUrl] = useState('')
  const sel = value || []
  const toggle = (src) => onChange(sel.includes(src) ? sel.filter((u) => u !== src) : [...sel, src])
  const move = (i, d) => {
    const j = i + d
    if (j < 0 || j >= sel.length) return
    const next = [...sel]
    ;[next[i], next[j]] = [next[j], next[i]]
    onChange(next)
  }
  const addUrl = () => {
    const u = url.trim()
    if (!u) return
    if (!sel.includes(u)) onChange([...sel, u])
    setUrl('')
  }
  const extras = sel.filter((u) => !PRESET_IMGS.includes(u))
  return (
    <div>
      <div className="gpick">
        {[...PRESET_IMGS, ...extras].map((src) => {
          const i = sel.indexOf(src)
          return (
            <button
              type="button" key={src} onClick={() => toggle(src)} className={i >= 0 ? 'on' : ''}
              style={{ backgroundImage: `url(${src})` }}
              aria-pressed={i >= 0}
              aria-label={'Rasm ' + src}
              title={src}
            >
              {i >= 0 && <span className="gord">{i + 1}</span>}
            </button>
          )
        })}
      </div>
      {sel.length > 0 && (
        <div className="gorder">
          {sel.map((src, i) => (
            <div className="grow" key={src}>
              <span className="gthumb" style={{ backgroundImage: `url(${src})` }} />
              <span className="gname">{i + 1}. {src}{i === 0 ? ' · asosiy' : ''}</span>
              <button type="button" className="btn ghost xs" disabled={i === 0} onClick={() => move(i, -1)} aria-label="Yuqoriga">↑</button>
              <button type="button" className="btn ghost xs" disabled={i === sel.length - 1} onClick={() => move(i, 1)} aria-label="Pastga">↓</button>
              <button type="button" className="btn ghost xs" onClick={() => toggle(src)} aria-label="Olib tashlash">✕</button>
            </div>
          ))}
        </div>
      )}
      <div style={{ display: 'flex', gap: 6, marginTop: 8 }}>
        <input className="inp sm" style={{ flex: 1 }} value={url} onChange={(e) => setUrl(e.target.value)}
          onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); addUrl() } }} placeholder="Yoki rasm URL manzili: /img/... yoki https://..." />
        <button type="button" className="btn ghost sm" onClick={addUrl}>Qo'shish</button>
      </div>
      <div className="muted" style={{ fontSize: 12, marginTop: 6, color: 'var(--coal-400)', fontWeight: 600 }}>
        Bir nechta rasm tanlang — katalogda ularni surib ko'rish mumkin bo'ladi. Birinchi rasm asosiy.
      </div>
    </div>
  )
}

function NewProductSheet({ toast, onClose, onCreated }) {
  const [f, setF] = useState({
    name: '', weight: '1 kg', weight_kg: '1', description: '', base_price: '', optom_price: '', stock: '', min_stock: '100',
  })
  const [imgs, setImgs] = useState(['/img/1kg-umumiy.jpg'])
  const [busy, setBusy] = useState(false)
  const upd = (k, v) => setF((prev) => ({ ...prev, [k]: v }))

  const submit = async () => {
    if (!f.name.trim()) return toast('Mahsulot nomini kiriting')
    const bp = parseInt(f.base_price || '0', 10) || 0
    const op = f.optom_price ? (parseInt(f.optom_price, 10) || 0) : bp
    if (bp <= 0) return toast("Asosiy narx 0 dan katta bo'lishi kerak")
    if (op <= 0) return toast("Optom narx 0 dan katta bo'lishi kerak")
    if (op > bp) return toast("Optom narx asosiy narxdan katta bo'lmasligi kerak")
    setBusy(true)
    try {
      const res = await api.post('/api/products', {
        name: f.name.trim(), weight: f.weight.trim() || '1 kg',
        weight_kg: parseFloat(f.weight_kg.replace(',', '.')) || 1,
        description: f.description.trim(),
        base_price: bp,
        optom_price: op,
        stock: parseInt(f.stock || '0', 10) || 0,
        min_stock: parseInt(f.min_stock || '100', 10) || 100,
        image: imgs[0] || '/img/1kg-umumiy.jpg',
        image_urls: imgs.length ? imgs : ['/img/1kg-umumiy.jpg'],
      })
      toast(`«${res.name}» qo'shildi`)
      onCreated()
    } catch (e) {
      toast(errText(e))
    } finally {
      setBusy(false)
    }
  }

  const IMGS = [
    '/img/1kg-umumiy.jpg', '/img/1kg-old.jpg', '/img/1kg-orqa.jpg', '/img/1kg-oddiy.jpg',
    '/img/1-5kg-umumiy.jpg', '/img/1-5kg-old.jpg', '/img/1-5kg-orqa.jpg',
    '/img/2kg-umumiy.jpg', '/img/2kg-old.jpg', '/img/2kg-orqa.jpg', '/img/2kg-oddiy.jpg',
    '/img/ochiq-quti.jpg', '/img/piramida-briket.jpg', '/img/qadoqlangan-quti.jpg',
  ]

  return (
    <Sheet title="Yangi mahsulot" onClose={onClose} center wide>
      <div className="formgrid">
        <div className="fld"><label>Nomi *</label><input className="inp" value={f.name} onChange={(e) => upd('name', e.target.value)} placeholder="Masalan: Klassik briket" /></div>
        <div className="fld"><label>Og'irligi (yozuv)</label><input className="inp" value={f.weight} onChange={(e) => upd('weight', e.target.value)} placeholder="1 kg" /></div>
        <div className="fld"><label>Og'irligi, kg</label><input className="inp num" inputMode="decimal" value={f.weight_kg} onChange={(e) => upd('weight_kg', e.target.value)} /></div>
        <div className="fld"><label>Asosiy narx, so'm *</label><input className="inp num" inputMode="numeric" value={f.base_price} onChange={(e) => upd('base_price', e.target.value.replace(/\D/g, ''))} /></div>
        <div className="fld"><label>Optom narx, so'm</label><input className="inp num" inputMode="numeric" value={f.optom_price} onChange={(e) => upd('optom_price', e.target.value.replace(/\D/g, ''))} /></div>
        <div className="fld"><label>Qoldiq, dona</label><input className="inp num" inputMode="numeric" value={f.stock} onChange={(e) => upd('stock', e.target.value.replace(/\D/g, ''))} /></div>
        <div className="fld"><label>Minimal qoldiq</label><input className="inp num" inputMode="numeric" value={f.min_stock} onChange={(e) => upd('min_stock', e.target.value.replace(/\D/g, ''))} /></div>
        <div className="fld full"><label>Tavsif</label><textarea className="inp" rows={2} value={f.description} onChange={(e) => upd('description', e.target.value)} /></div>
        <div className="fld full">
          <label>Rasmlar (galereya) · {imgs.length} ta</label>
          <GalleryPicker value={imgs} onChange={setImgs} />
        </div>
      </div>
      <button type="button" className="btn primary block" disabled={busy} onClick={submit}>
        <Icon name="i-plus" /> {busy ? 'Saqlanmoqda…' : "Mahsulot qo'shish"}
      </button>
    </Sheet>
  )
}

/* =====================================================================
   SOTUV VA YUK XATLARI
   ===================================================================== */
function SotuvSection({ sub, onSub }) {
  const toast = useToast()
  const orders = useData(() => api.get('/api/orders'), [])
  const [yxItems, setYxItems] = useState([])
  const [yxMeta, setYxMeta] = useState({ total: 0, hasMore: false, loading: true, error: null, loadingMore: false })
  const loadYxPage = useCallback(async (offset = 0) => {
    setYxMeta((m) => ({ ...m, loading: offset === 0, loadingMore: offset > 0, error: null }))
    try {
      const r = await api.get(`/api/yukxati?limit=100&offset=${offset}`)
      setYxItems((prev) => (offset === 0 ? r.yukxati || [] : [...prev, ...(r.yukxati || [])]))
      setYxMeta({ total: r.total ?? 0, hasMore: !!r.has_more, loading: false, error: null, loadingMore: false })
    } catch (e) {
      setYxMeta((m) => ({ ...m, loading: false, loadingMore: false, error: errText(e) }))
    }
  }, [])
  useEffect(() => { loadYxPage(0) }, [loadYxPage])
  const yxs = {
    data: yxMeta.loading ? null : { yukxati: yxItems, total: yxMeta.total, has_more: yxMeta.hasMore },
    error: yxMeta.error,
    reload: () => loadYxPage(0),
    loadMore: () => loadYxPage(yxItems.length),
    loadingMore: yxMeta.loadingMore,
  }
  const stores = useData(() => api.get('/api/stores'), [])
  const staff = useData(() => api.get('/api/staff'), [])
  const [filter, setFilter] = useState('all')
  const [toYx, setToYx] = useState(null) // order
  const [nak, setNak] = useState(null) // yuk xati
  const [busyId, setBusyId] = useState(null)
  const [cancelTarget, setCancelTarget] = useState(null)

  const reloadAll = () => {
    orders.reload()
    yxs.reload()
    stores.reload()
  }

  const allOrders = orders.data?.orders || []
  const shown = filter === 'all' ? allOrders : allOrders.filter((o) => o.status === filter)
  const staffList = staff.data?.staff || []

  const setStatus = async (o, status) => {
    setBusyId(o.id)
    try {
      await api.post(`/api/orders/${o.id}/status`, { status })
      toast(status === 'qabul_qilindi' ? `№ ${o.code} qabul qilindi` : `№ ${o.code} bekor qilindi`)
      reloadAll()
    } catch (e) {
      toast(errText(e))
    } finally {
      setBusyId(null)
    }
  }

  const openNak = async (id) => {
    try {
      const y = await api.get('/api/yukxati/' + id)
      setNak(y)
    } catch (e) {
      toast(errText(e))
    }
  }

  const FILTERS = [
    ['all', 'Barchasi'], ['yangi', 'Yangi'], ['qabul_qilindi', 'Qabul qilindi'], ['yetkazilmoqda', 'Yetkazilmoqda'],
    ['yetkazildi', 'Yetkazildi'], ['bekor', 'Bekor'],
  ]

  return (
    <>
      <div className="abar">
        <div className="seg" style={{ maxWidth: 360, flex: 1 }}>
          <button type="button" className={sub === 'orders' ? 'on' : ''} onClick={() => onSub('orders')}>
            Buyurtmalar ({allOrders.filter((o) => o.status === 'yangi').length} yangi)
          </button>
          <button type="button" className={sub === 'yx' ? 'on' : ''} onClick={() => onSub('yx')}>
            Yuk xatlari ({yxs.data?.yukxati?.length ?? '…'})
          </button>
        </div>
      </div>

      {sub === 'orders' && (
        <>
          <div className="chipfilter" style={{ marginBottom: 10 }}>
            {FILTERS.map(([k, l]) => (
              <button type="button" key={k} className={filter === k ? 'on' : ''} onClick={() => setFilter(k)}>{l}</button>
            ))}
          </div>
          <div className="apnl">
            {orders.error ? <ErrorState text={orders.error} onRetry={orders.reload} /> : !orders.data ? <Loading /> : shown.length === 0 ? (
              <Empty icon="i-receipt" title="Buyurtmalar yo'q" text="Bu filtr bo'yicha buyurtma topilmadi." />
            ) : (
              <>
              <div className="tblwrap desk-tbl">
                <table className="tbl">
                  <thead>
                    <tr><th>№</th><th>Sana</th><th>Mijoz</th><th>Mahsulotlar</th><th className="r">Summa</th><th>Holat</th><th /></tr>
                  </thead>
                  <tbody>
                    {shown.map((o) => {
                      const st = orderStatus(o.status)
                      const canAccept = o.status === 'yangi'
                      const canYx = o.status === 'yangi' || o.status === 'qabul_qilindi'
                      return (
                        <tr key={o.id}>
                          <td className="nowrap"><b>№ {o.code}</b></td>
                          <td className="muted nowrap">{fmtDateTime(o.created_at)}</td>
                          <td>
                            <b>{o.customer_name}</b>
                            <div className="muted">{o.phone} · {o.address}</div>
                            {o.note && <div className="muted">Izoh: {o.note}</div>}
                          </td>
                          <td className="muted">{o.items.map((i) => `${i.name} ${i.weight} ×${i.qty}`).join(', ')}</td>
                          <td className="r">{fmt(o.total)}</td>
                          <td><span className={'bg ' + st.cls}>{st.label}</span></td>
                          <td className="r">
                            <div className="acts">
                              {canAccept && (
                                <button type="button" className="btn primary xs" disabled={busyId === o.id} onClick={() => setStatus(o, 'qabul_qilindi')}>
                                  Qabul qilish
                                </button>
                              )}
                              {canYx && (
                                <button type="button" className="btn dark xs" onClick={() => setToYx(o)}>
                                  Yuk xati
                                </button>
                              )}
                              {canYx && (
                                <button type="button" className="btn ghost xs" disabled={busyId === o.id} onClick={() => setCancelTarget(o)}>
                                  Bekor
                                </button>
                              )}
                            </div>
                          </td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
              <div className="mob-cards">
                {shown.map((o) => {
                  const st = orderStatus(o.status)
                  const canAccept = o.status === 'yangi'
                  const canYx = o.status === 'yangi' || o.status === 'qabul_qilindi'
                  return (
                    <div className="mcard" key={o.id}>
                      <div className="ohead">
                        <b>№ {o.code} · {o.customer_name}</b>
                        <span className={'bg ' + st.cls}>{st.label}</span>
                      </div>
                      <div className="muted">{fmtDateTime(o.created_at)} · {o.phone}</div>
                      {o.address && <div className="muted">{o.address}</div>}
                      <div className="oitems">
                        {o.items.map((it, i) => (
                          <div key={i}>{it.name} {it.weight} × {it.qty}</div>
                        ))}
                      </div>
                      <div className="srow total"><span>Jami</span><b>{som(o.total)}</b></div>
                      {(canAccept || canYx) && (
                        <div className="btnrow" style={{ flexWrap: 'wrap' }}>
                          {canAccept && (
                            <button type="button" className="btn primary sm" disabled={busyId === o.id} onClick={() => setStatus(o, 'qabul_qilindi')}>
                              Qabul qilish
                            </button>
                          )}
                          {canYx && (
                            <button type="button" className="btn dark sm" onClick={() => setToYx(o)}>
                              Yuk xati
                            </button>
                          )}
                          {canYx && (
                            <button type="button" className="btn ghost sm" disabled={busyId === o.id} onClick={() => setCancelTarget(o)}>
                              Bekor
                            </button>
                          )}
                        </div>
                      )}
                    </div>
                  )
                })}
              </div>
              </>
            )}
          </div>
        </>
      )}

      {sub === 'yx' && (
        <div className="apnl">
          {yxs.error ? <ErrorState text={yxs.error} onRetry={yxs.reload} /> : !yxs.data ? <Loading /> : (
            <div className="tblwrap">
              <table className="tbl">
                <thead>
                  <tr><th>№</th><th>Sana</th><th>Xaridor</th><th className="r">Jami</th><th className="r">To'langan</th><th className="r">Qarz</th><th>Holat</th><th /></tr>
                </thead>
                <tbody>
                  {yxs.data.yukxati.map((y) => (
                    <tr key={y.id}>
                      <td className="nowrap"><b>№ {y.number}</b></td>
                      <td className="muted nowrap">{dmy(y.date)}</td>
                      <td>{y.buyer}</td>
                      <td className="r">{fmt(y.total)}</td>
                      <td className="r">{fmt(y.paid)}</td>
                      <td className={'r' + (y.debt > 0 ? ' neg' : '')}>{fmt(y.debt)}</td>
                      <td>
                        {y.debt > 0 ? <span className="bg amber">Qarz</span> : <span className="bg green">To'langan</span>}
                      </td>
                      <td className="r">
                        <button type="button" className="btn ghost xs" onClick={() => openNak(y.id)}>Ko'rish</button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '10px 4px 2px', fontSize: 12 }}>
                <span className="muted">Ko'rsatilmoqda: {yxs.data.yukxati.length} / {yxs.data.total}</span>
                {yxs.data.has_more && (
                  <button type="button" className="btn ghost sm" disabled={yxs.loadingMore} onClick={yxs.loadMore}>
                    {yxs.loadingMore ? 'Yuklanmoqda…' : 'Yana yuklash'}
                  </button>
                )}
              </div>
            </div>
          )}
        </div>
      )}

      {toYx && (
        <OrderToYxModal
          order={toYx}
          stores={stores.data?.stores || []}
          staffList={staffList}
          toast={toast}
          onClose={() => setToYx(null)}
          onCreated={(yx) => {
            setToYx(null)
            reloadAll()
            setNak(yx)
          }}
        />
      )}

      {nak && (
        <NakladnoyModal
          yx={nak}
          toast={toast}
          onClose={() => setNak(null)}
          onUpdated={(nyx) => {
            setNak(nyx)
            reloadAll()
          }}
        />
      )}
      <ConfirmSheet
        open={!!cancelTarget}
        title="Buyurtmani bekor qilish"
        message={cancelTarget ? `№ ${cancelTarget.code} buyurtma bekor qilinsinmi?` : ''}
        confirmLabel="Ha, bekor qilish"
        onConfirm={() => {
          const o = cancelTarget
          setCancelTarget(null)
          if (o) setStatus(o, 'bekor')
        }}
        onCancel={() => setCancelTarget(null)}
      />
    </>
  )
}

function OrderToYxModal({ order, stores, staffList = [], toast, onClose, onCreated }) {
  const uid = useId()
  const [storeId, setStoreId] = useState('')
  const [selectedStaffId, setSelectedStaffId] = useState('')
  const [payType, setPayType] = useState('naqd')
  const [fullPaid, setFullPaid] = useState(true)
  const [paid, setPaid] = useState('')
  const [due, setDue] = useState('')
  const [busy, setBusy] = useState(false)

  const total = order.total
  const paidFinal = fullPaid ? total : Math.min(Math.max(0, parseInt(paid || '0', 10) || 0), total)
  const debt = total - paidFinal

  const submit = async () => {
    setBusy(true)
    try {
      const yx = await api.post(`/api/orders/${order.id}/to-yukxati`, {
        store_id: storeId ? Number(storeId) : null,
        staff_id: selectedStaffId ? Number(selectedStaffId) : null,
        payment_type: payType,
        paid: paidFinal,
        due_date: debt > 0 && due ? due : null,
      })
      toast(`Yuk xati № ${yx.number} yaratildi`)
      onCreated(yx)
    } catch (e) {
      toast(errText(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Sheet title={`Buyurtma № ${order.code} → yuk xati`} onClose={onClose} center wide>
      <div className="card">
        <div className="srow"><span>{order.customer_name} · {order.phone}</span><b>{som(order.total)}</b></div>
        <div className="muted" style={{ fontSize: 12, color: 'var(--coal-400)', fontWeight: 600 }}>{order.address}</div>
        <div style={{ marginTop: 6 }}>
          {order.items.map((it, i) => (
            <div className="srow" key={i} style={{ fontSize: 11.5 }}>
              <span>{it.name} {it.weight} × {it.qty} × {fmt(it.price)}</span>
              <b>{som(it.line_total)}</b>
            </div>
          ))}
        </div>
      </div>

      <div className="formgrid">
        <div className="fld">
          <label htmlFor={uid + '-st'}>Do'kon</label>
          <select id={uid + '-st'} className="inp" value={storeId} onChange={(e) => setStoreId(e.target.value)}>
            <option value="">— Do'konsiz (mijoz nomi bilan) —</option>
            {stores.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </select>
        </div>
        <div className="fld">
          <label htmlFor={uid + '-sf'}>Sotuvchi</label>
          <select id={uid + '-sf'} className="inp" value={selectedStaffId} onChange={(e) => setSelectedStaffId(e.target.value)}>
            <option value="">— Egasi (joriy) —</option>
            {staffList.filter((s) => s.is_active !== false).map((s) => (
              <option key={s.id} value={s.id}>{s.name} ({s.role})</option>
            ))}
          </select>
        </div>
        <div className="fld">
          <label>To'lov turi</label>
          <div className="seg">
            <button type="button" className={payType === 'naqd' ? 'on' : ''} onClick={() => setPayType('naqd')}>Naqd</button>
            <button type="button" className={payType === 'karta' ? 'on' : ''} onClick={() => setPayType('karta')}>Karta</button>
          </div>
        </div>
        <div className="fld full">
          <div className="togrow">
            <div><b style={{ fontSize: 12.5 }}>To'liq to'landi</b><small>O'chirilsa — qarz sifatida yoziladi</small></div>
            <button type="button" className={'switch' + (fullPaid ? ' on' : '')} onClick={() => setFullPaid((v) => !v)} aria-label="To'liq to'landi" />
          </div>
        </div>
        {!fullPaid && (
          <>
            <div className="fld"><label>To'langan summa</label><input className="inp num" inputMode="numeric" value={paid} placeholder="0" onChange={(e) => setPaid(e.target.value.replace(/\D/g, ''))} /></div>
            <div className="fld"><label>Qaytarish muddati</label><DateInput value={due} onChange={setDue} /></div>
          </>
        )}
      </div>

      <div className="note">
        <Icon name="i-alert" />
        <span>Ombor qoldig'i kamayadi, buyurtma «Yetkazilmoqda» holatiga o'tadi, ulush xodimga hisoblanadi.</span>
      </div>

      <button type="button" className="btn primary block" disabled={busy} onClick={submit}>
        <Icon name="i-receipt" /> {busy ? 'Yaratilmoqda…' : 'Yuk xati yaratish'}
      </button>
    </Sheet>
  )
}

function NakladnoyModal({ yx: initialYx, toast, onClose, onUpdated }) {
  const [yx, setYx] = useState(initialYx)
  const [form, setForm] = useState(null)
  const [busy, setBusy] = useState(false)

  const copy = async () => {
    const ok = await copyText(yx.doc_text)
    toast(ok ? 'Nakladnoy matni nusxalandi' : "Nusxalab bo'lmadi")
  }
  const send = async () => {
    try {
      const r = await api.post(`/api/yukxati/${yx.id}/send`)
      if (r.sent) toast('Nakladnoy botga yuborildi')
      else {
        await copyText(r.doc_text)
        toast("Bot sozlanmagan — matn nusxalandi, chatga qo'ying")
      }
    } catch (e) {
      toast(errText(e))
    }
  }
  const startEdit = () => setForm({ payment_type: yx.payment_type, paid: String(yx.paid), due_date: yx.due_date || '', note: yx.note || '' })

  const saveEdit = async () => {
    setBusy(true)
    try {
      const res = await api.patch('/api/yukxati/' + yx.id, {
        payment_type: form.payment_type,
        paid: Math.min(Math.max(0, parseInt(form.paid || '0', 10) || 0), yx.total),
        due_date: form.due_date || null,
        note: form.note,
      })
      toast(`Yuk xati № ${res.number} yangilandi`)
      setYx(res)
      setForm(null)
      onUpdated(res)
    } catch (e) {
      toast(errText(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Sheet title={`Yuk xati № ${yx.number}`} onClose={onClose} center wide>
      {!form ? (
        <NakladnoyBody yx={yx} onCopy={copy} onSend={send} onEdit={startEdit} />
      ) : (
        <>
          <div className="formgrid">
            <div className="fld">
              <label>To'lov turi</label>
              <div className="seg">
                <button type="button" className={form.payment_type === 'naqd' ? 'on' : ''} onClick={() => setForm((f) => ({ ...f, payment_type: 'naqd' }))}>Naqd</button>
                <button type="button" className={form.payment_type === 'karta' ? 'on' : ''} onClick={() => setForm((f) => ({ ...f, payment_type: 'karta' }))}>Karta</button>
              </div>
            </div>
            <div className="fld">
              <label>To'langan summa (jami {fmt(yx.total)})</label>
              <input className="inp num" inputMode="numeric" value={form.paid} onChange={(e) => setForm((f) => ({ ...f, paid: e.target.value.replace(/\D/g, '') }))} />
            </div>
            <div className="fld">
              <label>Qaytarish muddati</label>
              <DateInput value={form.due_date} onChange={(v) => setForm((f) => ({ ...f, due_date: v }))} />
            </div>
            <div className="fld">
              <label>Izoh</label>
              <input className="inp" value={form.note} onChange={(e) => setForm((f) => ({ ...f, note: e.target.value }))} />
            </div>
          </div>
          <div className="btnrow">
            <button type="button" className="btn ghost sm" onClick={() => setForm(null)}>Bekor qilish</button>
            <button type="button" className="btn primary sm" disabled={busy} onClick={saveEdit}>
              <Icon name="i-check" /> {busy ? 'Saqlanmoqda…' : 'Saqlash'}
            </button>
          </div>
        </>
      )}
    </Sheet>
  )
}

/* =====================================================================
   MIJOZLAR VA QARZLAR
   ===================================================================== */
function MijozlarSection() {
  const toast = useToast()
  const { data, error, loading, reload } = useData(() => api.get('/api/stores'), [])
  const [payStore, setPayStore] = useState(null)
  const [detailId, setDetailId] = useState(null)

  if (loading && !data) return <Loading />
  if (error) return <ErrorState text={error} onRetry={reload} />

  const stores = data.stores || []
  const totalDebt = stores.reduce((a, s) => a + s.debt, 0)
  const overdue = stores.filter((s) => s.debt > 0 && s.days_left !== null && s.days_left < 0).length
  const debtors = stores.filter((s) => s.debt > 0).length

  return (
    <>
      <div className="statrow">
        <div className="statpill"><Icon name="i-wallet" /> Jami qarz: <b className="neg">{fmt(totalDebt)} so'm</b></div>
        <div className="statpill"><Icon name="i-users" /> Qarzdor do'konlar: <b>{debtors} ta</b></div>
        <div className="statpill"><Icon name="i-alert" /> Muddati o'tgan: <b>{overdue} ta</b></div>
        <div className="statpill"><Icon name="i-check" /> Qarzsiz: <b>{stores.length - debtors} ta</b></div>
      </div>

      <div className="apnl">
        <h4>Do'konlar va qarzlar</h4>
        <div className="tblwrap desk-tbl">
          <table className="tbl">
            <thead>
              <tr><th>Do'kon</th><th>Telefon</th><th className="r">Jami</th><th className="r">To'langan</th><th className="r">Qarz</th><th>Muddat</th><th /></tr>
            </thead>
            <tbody>
              {stores.map((s) => {
                const dw = daysWord(s.days_left)
                return (
                  <tr key={s.id}>
                    <td><b>{s.name}</b><div className="muted">{s.address}</div></td>
                    <td className="nowrap muted">{s.phone}</td>
                    <td className="r">{fmt(s.total)}</td>
                    <td className="r">{fmt(s.paid)}</td>
                    <td className={'r' + (s.debt > 0 ? ' neg' : '')}><b>{fmt(s.debt)}</b></td>
                    <td className="nowrap">
                      {s.debt > 0 ? (
                        <>
                          {s.due_date ? dmy(s.due_date) : '—'}{' '}
                          <span className={'bg ' + dw.cls}>{dw.text}</span>
                        </>
                      ) : (
                        <span className="muted">—</span>
                      )}
                    </td>
                    <td className="r">
                      <div className="acts">
                        <button type="button" className="btn ghost xs" onClick={() => setDetailId(s.id)}>Batafsil</button>
                        {s.debt > 0 && (
                          <button type="button" className="btn primary xs" onClick={() => setPayStore(s)}>To'lov</button>
                        )}
                      </div>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
        <div className="mob-cards">
          {stores.map((s) => {
            const dw = daysWord(s.days_left)
            return (
              <div className="mcard" key={s.id}>
                <div className="ohead">
                  <div>
                    <b>{s.name}</b>
                    {s.address && <div className="muted">{s.address}</div>}
                  </div>
                  {s.debt > 0 ? <span className={'bg ' + dw.cls}>{dw.text}</span> : <span className="bg green">Qarzsiz</span>}
                </div>
                {s.phone && <div className="muted">{s.phone}</div>}
                <div className="srow"><span>Jami / To'langan</span><b>{fmt(s.total)} / {fmt(s.paid)} so'm</b></div>
                <div className="srow total"><span>Qarz</span><b className={s.debt > 0 ? 'neg' : ''}>{som(s.debt)}</b></div>
                <div className="btnrow">
                  <button type="button" className="btn ghost sm" style={{ flex: 1 }} onClick={() => setDetailId(s.id)}>Batafsil</button>
                  {s.debt > 0 && (
                    <button type="button" className="btn primary sm" style={{ flex: 1 }} onClick={() => setPayStore(s)}>To'lov</button>
                  )}
                </div>
              </div>
            )
          })}
        </div>
      </div>

      {payStore && (
        <PaymentModal
          store={payStore}
          toast={toast}
          onClose={() => setPayStore(null)}
          onDone={() => {
            setPayStore(null)
            reload()
          }}
        />
      )}

      {detailId && (
        <StoreDetailModal
          id={detailId}
          toast={toast}
          onClose={() => setDetailId(null)}
          onPay={(s) => {
            setDetailId(null)
            setPayStore(s)
          }}
          onChanged={reload}
        />
      )}
    </>
  )
}

function PaymentModal({ store, toast, onClose, onDone }) {
  const [amount, setAmount] = useState(String(store.debt))
  const [method, setMethod] = useState('naqd')
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)

  const val = parseInt(amount || '0', 10) || 0

  const submit = async () => {
    if (val <= 0) return toast('Summani kiriting')
    if (val > store.debt) return toast(`Qarz ${fmt(store.debt)} so'mdan oshmasin`)
    setBusy(true)
    try {
      await api.post('/api/payments', { store_id: store.id, amount: val, method, note: note.trim() })
      toast(`${store.name}: ${som(val)} to'lov qabul qilindi`)
      onDone()
    } catch (e) {
      toast(errText(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Sheet title={`To'lov — ${store.name}`} onClose={onClose} center>
      <div className="card">
        <div className="srow"><span>Jami qarz</span><b className="neg">{som(store.debt)}</b></div>
        <div className="srow"><span>To'lovdan keyin qoladi</span><b>{som(Math.max(store.debt - val, 0))}</b></div>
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
        <input className="inp" value={note} onChange={(e) => setNote(e.target.value)} />
      </div>
      <button type="button" className="btn primary block" disabled={busy} onClick={submit}>
        <Icon name="i-check" /> {busy ? 'Saqlanmoqda…' : "To'lovni qabul qilish"}
      </button>
    </Sheet>
  )
}

function StoreDetailModal({ id, toast, onClose, onPay, onChanged }) {
  const { data, error, loading, reload } = useData(() => api.get('/api/stores/' + id), [id])

  return (
    <Sheet title="Do'kon kartochkasi" onClose={onClose} center wide>
      {error ? <ErrorState text={error} onRetry={reload} /> : loading && !data ? <Loading /> : data && (
        <>
          <div className="card">
            <div className="ohead">
              <b style={{ fontSize: 15, fontWeight: 800 }}>{data.name}</b>
              {data.debt > 0 ? <span className="bg amber">Qarzdor</span> : <span className="bg green">Qarzsiz</span>}
            </div>
            <div className="srow"><span>Telefon</span><b>{data.phone || '—'}</b></div>
            <div className="srow"><span>Manzil</span><b style={{ textAlign: 'right' }}>{data.address}</b></div>
            <div className="srow"><span>Jami savdo</span><b>{som(data.total)}</b></div>
            <div className="srow"><span>To'langan</span><b>{som(data.paid)}</b></div>
            <div className="srow total"><span>Qarz</span><b className={data.debt > 0 ? 'neg' : ''}>{som(data.debt)}</b></div>
            {data.debt > 0 && (
              <div className="srow">
                <span>Muddat</span>
                <b>{data.due_date ? `${dmy(data.due_date)} · ${daysWord(data.days_left).text}` : 'belgilanmagan'}</b>
              </div>
            )}
          </div>

          {data.debt > 0 && (
            <button type="button" className="btn primary block sm" onClick={() => onPay(data)}>
              <Icon name="i-wallet" /> To'lov qabul qilish
            </button>
          )}

          <div className="apnl">
            <h4>Yuk xatlari · {data.yukxati.length} ta</h4>
            <div className="tblwrap">
              <table className="tbl">
                <thead><tr><th>№</th><th>Sana</th><th className="r">Jami</th><th className="r">To'langan</th><th className="r">Qarz</th><th>Holat</th></tr></thead>
                <tbody>
                  {data.yukxati.map((y) => (
                    <tr key={y.id}>
                      <td className="nowrap"><b>№ {y.number}</b></td>
                      <td className="muted nowrap">{dmy(y.date)}</td>
                      <td className="r">{fmt(y.total)}</td>
                      <td className="r">{fmt(y.paid)}</td>
                      <td className={'r' + (y.debt > 0 ? ' neg' : '')}>{fmt(y.debt)}</td>
                      <td>{y.debt > 0 ? <span className="bg amber">Qarz</span> : <span className="bg green">To'langan</span>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </Sheet>
  )
}

/* =====================================================================
   PUL VA HISOBOTLAR
   ===================================================================== */
function PulSection() {
  const toast = useToast()
  const rep = useData(() => api.get('/api/reports/monthly'), [])
  const exp = useData(() => api.get('/api/expenses'), [])
  const [addOpen, setAddOpen] = useState(false)

  if (rep.loading && !rep.data) return <Loading />
  if (rep.error) return <ErrorState text={rep.error} onRetry={rep.reload} />

  const r = rep.data
  const mix = r.mix || []
  const naqd = mix.find((x) => x.key === 'naqd') || { value: 0, pct: 0 }
  const karta = mix.find((x) => x.key === 'karta') || { value: 0, pct: 0 }
  const qarz = mix.find((x) => x.key === 'qarz') || { value: 0, pct: 0 }
  const whole = naqd.value + karta.value + qarz.value
  const a1 = naqd.pct
  const a2 = Math.min(100, naqd.pct + karta.pct)
  const donutBg = whole > 0
    ? `conic-gradient(var(--ember) 0 ${a1}%, var(--coal-800) ${a1}% ${a2}%, #C7BCA4 ${a2}% 100%)`
    : '#EFEADE'

  return (
    <>
      <div className="kpis">
        <div className="kpi">
          <div className="kl">Savdo (oy)</div>
          <div className="kv">{fmt(r.sales)} <i>so'm</i></div>
          <div className="kd mut">Naqd + karta + qarz</div>
        </div>
        <div className="kpi">
          <div className="kl">Tushum</div>
          <div className="kv">{fmt(r.income)} <i>so'm</i></div>
          <div className="kd mut">Naqd {fmt(r.cash)} · Karta {fmt(r.card)}</div>
        </div>
        <div className="kpi">
          <div className="kl">Xarajatlar</div>
          <div className="kv">{fmt(r.expenses_total)} <i>so'm</i></div>
          <div className="kd mut">Shu oy</div>
        </div>
        <div className="kpi">
          <div className="kl">Sof foyda</div>
          <div className="kv">{fmt(r.profit)} <i>so'm</i></div>
          <div className={'kd ' + (r.profit >= 0 ? 'up' : 'down')}>{r.profit >= 0 ? 'Foyda' : 'Zarar'}</div>
        </div>
      </div>

      <div className="agrid g21">
        <div className="apnl">
          <h4>Tushum tarkibi <span>shu oy</span></h4>
          <div className="donutwrap">
            <div className="donut" style={{ background: donutBg }}>
              <b>{mln(whole)}<small>mln so'm</small></b>
            </div>
            <div className="leg">
              <span><i style={{ background: 'var(--ember)' }} /> Naqd · {naqd.pct}% <b>{fmt(naqd.value)}</b></span>
              <span><i style={{ background: 'var(--coal-800)' }} /> Karta · {karta.pct}% <b>{fmt(karta.value)}</b></span>
              <span><i style={{ background: '#C7BCA4' }} /> Qarz · {qarz.pct}% <b>{fmt(qarz.value)}</b></span>
            </div>
          </div>
          <div className="muted" style={{ fontSize: 12, color: 'var(--coal-400)', fontWeight: 600, marginTop: 4 }}>
            Qarz — sotilgan, ammo hali to'lanmagan yuk xatlari summasi.
          </div>
          <h4 className="sub">Oylik xulosa</h4>
          <div className="lrow"><span>Savdo (jami)</span><b>{som(r.sales)}</b></div>
          <div className="lrow"><span>Naqd tushum</span><b>{som(r.cash)}</b></div>
          <div className="lrow"><span>Karta tushum</span><b>{som(r.card)}</b></div>
          <div className="lrow"><span>Qarzga sotilgan</span><b>{som(r.qarzga)}</b></div>
          <div className="lrow"><span>Xarajatlar</span><b className="neg">−{som(r.expenses_total)}</b></div>
          <div className="lrow"><span><b>Sof foyda</b></span><b>{som(r.profit)}</b></div>
        </div>

        <div className="apnl">
          <h4>
            Xarajatlar
            <button type="button" className="btn primary xs" onClick={() => setAddOpen(true)}>
              <Icon name="i-plus" /> Qo'shish
            </button>
          </h4>
          {exp.error ? <ErrorState text={exp.error} onRetry={exp.reload} /> : !exp.data ? <Loading /> : exp.data.expenses.length === 0 ? (
            <div className="dueitem"><span className="grow"><b>Xarajatlar yo'q</b></span></div>
          ) : (
            <div className="tblwrap">
              <table className="tbl">
                <thead><tr><th>Sana</th><th>Turkum</th><th>Izoh</th><th className="r">Summa</th></tr></thead>
                <tbody>
                  {exp.data.expenses.map((e) => (
                    <tr key={e.id}>
                      <td className="muted nowrap">{dmy(e.date)}</td>
                      <td className="nowrap"><span className="bg gray">{e.category}</span></td>
                      <td>{e.title}</td>
                      <td className="r">{fmt(e.amount)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>

      {addOpen && (
        <ExpenseModal
          toast={toast}
          onClose={() => setAddOpen(false)}
          onDone={() => {
            setAddOpen(false)
            rep.reload()
            exp.reload()
          }}
        />
      )}
    </>
  )
}

function ExpenseModal({ toast, onClose, onDone }) {
  const [f, setF] = useState({ category: 'Xomashyo', title: '', amount: '', date: todayInput() })
  const [busy, setBusy] = useState(false)
  const upd = (k, v) => setF((prev) => ({ ...prev, [k]: v }))

  const submit = async () => {
    const amount = parseInt(f.amount || '0', 10) || 0
    if (amount <= 0) return toast('Summani kiriting')
    setBusy(true)
    try {
      await api.post('/api/expenses', { category: f.category, title: f.title.trim(), amount, date: f.date || null })
      toast(`Xarajat qo'shildi: ${som(amount)}`)
      onDone()
    } catch (e) {
      toast(errText(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Sheet title="Xarajat qo'shish" onClose={onClose} center>
      <div className="formgrid">
        <div className="fld">
          <label>Turkum</label>
          <select className="inp" value={f.category} onChange={(e) => upd('category', e.target.value)}>
            {['Xomashyo', 'Oylik', 'Yetkazib berish', 'Boshqa'].map((c) => <option key={c}>{c}</option>)}
          </select>
        </div>
        <div className="fld">
          <label>Sana</label>
          <DateInput value={f.date} onChange={(v) => upd('date', v)} />
        </div>
        <div className="fld full">
          <label>Izoh</label>
          <input className="inp" placeholder="Masalan: Ko'mir kukuni xaridi" value={f.title} onChange={(e) => upd('title', e.target.value)} />
        </div>
        <div className="fld full">
          <label>Summa, so'm</label>
          <input className="inp num" inputMode="numeric" value={f.amount} onChange={(e) => upd('amount', e.target.value.replace(/\D/g, ''))} />
        </div>
      </div>
      <button type="button" className="btn primary block" disabled={busy} onClick={submit}>
        <Icon name="i-plus" /> {busy ? 'Saqlanmoqda…' : "Qo'shish"}
      </button>
    </Sheet>
  )
}


/* =====================================================================
   ERP ARXIVI — ko'chirishda erp_archive ga saqlangan yozuvlar (faqat egasi, faqat o'qish)
   ===================================================================== */
const ISO_DT = /^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2})(?::\d{2}(?:\.\d+)?)?(Z|[+-]\d{2}:?\d{2})?)?$/

function archiveCell(v) {
  if (v === null || v === undefined || v === '') return '—'
  if (typeof v === 'boolean') return v ? 'ha' : "yo'q"
  if (typeof v === 'object') return JSON.stringify(v)
  if (typeof v === 'string') {
    const mt = ISO_DT.exec(v)
    if (mt) {
      if (mt[4] && mt[6]) return fmtDateTime(v)
      const base = `${mt[3]}.${mt[2]}.${mt[1]}`
      return mt[4] ? `${base} · ${mt[4]}:${mt[5]}` : base
    }
  }
  return String(v)
}

function ArxivSection() {
  const tabs = useData(() => api.get('/api/owner/erp-archive/tables'), [])
  const [table, setTable] = useState(null)
  const [rows, setRows] = useState([])
  const [total, setTotal] = useState(0)
  const [err, setErr] = useState(null)
  const [busy, setBusy] = useState(false)
  const PAGE = 50

  const tables = tabs.data?.tables || []
  useEffect(() => {
    if (!table && tables.length) setTable(tables[0].table)
  }, [tables, table])

  const load = useCallback(async (t, offset) => {
    setBusy(true)
    setErr(null)
    try {
      const r = await api.get(`/api/owner/erp-archive?table=${encodeURIComponent(t)}&offset=${offset}&limit=${PAGE}`)
      setRows((prev) => (offset === 0 ? r.rows : [...prev, ...r.rows]))
      setTotal(r.total)
    } catch (e) {
      setErr(errText(e))
    } finally {
      setBusy(false)
    }
  }, [])

  useEffect(() => {
    if (table) load(table, 0)
  }, [table, load])

  if (tabs.loading && !tabs.data) return <Loading />
  if (tabs.error) return <ErrorState text={tabs.error} onRetry={tabs.reload} />
  if (!tables.length) {
    return <Empty icon="i-box" title="ERP arxivi bo'sh" text="Ko'chirish bajarilgandan keyin ERP yozuvlari shu yerda ko'rinadi." />
  }

  const cols = []
  rows.forEach((r) => {
    Object.keys(r.payload || {}).forEach((k) => {
      if (!cols.includes(k)) cols.push(k)
    })
  })

  return (
    <>
      <div className="note">
        <Icon name="i-lock" />
        <span>Bu bo'lim faqat egasiga ko'rinadi. ERP dan ko'chirilgan barcha arxiv yozuvlari asl holida saqlanadi (jami {fmt(tabs.data.total)} ta). "Ishchi jadvalda" — shu ERP jadvalidan ishchi ma'lumotga ko'chirilgan qatorlar soni.</span>
      </div>
      <div className="agrid first">
        <div className="apnl">
          <h4>Arxiv jadvallari</h4>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
            {tables.map((t) => (
              <button type="button" key={t.table} className={'btn xs ' + (table === t.table ? 'dark' : 'soft')} onClick={() => setTable(t.table)}>
                {t.label} · {t.count}
              </button>
            ))}
          </div>
          {tables.filter((t) => t.table === table).map((t) => (
            <div className="muted" key={t.table} style={{ marginTop: 8, fontSize: 11 }}>
              {t.table} · arxivda {t.count} ta · ishchi jadvalda {t.working_rows} ta
            </div>
          ))}
        </div>
      </div>
      <div className="agrid">
        <div className="apnl">
          <h4>Yozuvlar <span>ko'rsatilmoqda: {rows.length} / {total}</span></h4>
          {err ? <ErrorState text={err} onRetry={() => load(table, 0)} /> : busy && !rows.length ? <Loading /> : (
            <div className="tblwrap">
              <table className="tbl">
                <thead>
                  <tr><th>Kalit</th>{cols.map((c) => <th key={c} className="nowrap">{c}</th>)}<th>Holat</th></tr>
                </thead>
                <tbody>
                  {rows.map((r) => (
                    <tr key={r.id}>
                      <td className="nowrap muted">{r.source_key}</td>
                      {cols.map((c) => <td key={c} className="nowrap">{archiveCell(r.payload ? r.payload[c] : null)}</td>)}
                      <td className="nowrap">
                        {r.migrated_to ? <span className="bg green">{r.migrated_to.target_table} #{r.migrated_to.target_id}</span>
                          : <span className="bg gray">faqat arxivda</span>}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {rows.length < total && (
            <button type="button" className="btn soft sm" style={{ marginTop: 8 }} disabled={busy} onClick={() => load(table, rows.length)}>
              {busy ? 'Yuklanmoqda…' : `Yana yuklash (${total - rows.length} ta qoldi)`}
            </button>
          )}
        </div>
      </div>
    </>
  )
}

/* =====================================================================
   SOZLAMALAR
   ===================================================================== */
function SozlamaSection() {
  const toast = useToast()
  const st = useData(() => api.get('/api/settings'), [])
  const staff = useData(() => api.get('/api/staff'), [])
  const meta = useData(() => api.get('/api/meta'), [])

  if (st.loading && !st.data) return <Loading />
  if (st.error) return <ErrorState text={st.error} onRetry={st.reload} />

  const s = st.data.settings || {}

  return (
    <>
      <div className="agrid g11 first">
        <SettingsForm
          title="Kompaniya"
          toast={toast}
          onSaved={st.reload}
          fields={[
            { key: 'company_name', label: 'Kompaniya nomi' },
            { key: 'company_phone', label: 'Telefon' },
            { key: 'company_telegram', label: 'Telegram' },
            { key: 'company_address', label: "Manzil", full: true },
            { key: 'hours_week', label: 'Ish vaqti (Dush–Shan)' },
            { key: 'hours_sun', label: 'Ish vaqti (Yakshanba)' },
            { key: 'map_url', label: 'Xarita havolasi', full: true },
          ]}
          values={s}
        />
        <SettingsForm
          title="Savdo sozlamalari"
          toast={toast}
          onSaved={st.reload}
          fields={[
            { key: 'optom_threshold', label: 'Optom chegarasi (dona)', num: true },
            { key: 'reminder_time', label: 'Eslatma vaqti (HH:MM)' },
            { key: 'catalog_url', label: 'Katalog havolasi (bo\'sh — avtomatik)', full: true },
            { key: 'bot_customer', label: 'Mijozlar boti' },
            { key: 'bot_staff', label: 'Xodimlar boti' },
          ]}
          values={s}
        />
      </div>

      <div className="agrid g11">
        <SettingsForm
          title="To'lov kartasi"
          toast={toast}
          onSaved={st.reload}
          fields={[
            { key: 'card_type', label: 'Karta turi' },
            { key: 'card_holder', label: 'Karta egasi' },
            { key: 'card_number', label: 'Karta raqami', full: true },
          ]}
          values={s}
        />

        <div className="apnl">
          <h4>Xodimlar va ulush</h4>
          {staff.error ? <ErrorState text={staff.error} onRetry={staff.reload} /> : !staff.data ? <Loading /> : (
            <div className="tblwrap">
              <table className="tbl">
                <thead><tr><th>Xodim</th><th>Lavozim</th><th className="r">Ulush, %</th><th /></tr></thead>
                <tbody>
                  {staff.data.staff.map((x) => (
                    <StaffRow key={x.id} s={x} toast={toast} onSaved={staff.reload} />
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <div className="muted" style={{ fontSize: 12, color: 'var(--coal-400)', fontWeight: 600, marginTop: 8 }}>
            Ulush har bir yuk xati summasidan hisoblanadi va «Yuk xati» ilovasidagi Ulush bo'limida ko'rinadi.
          </div>
        </div>
      </div>

      <div className="agrid g11">
        <div className="apnl">
          <h4>Tizim</h4>
          {meta.data ? (
            <>
              <div className="lrow"><span>Baza</span><b>{meta.data.db}</b></div>
              <div className="lrow"><span>API versiya</span><b>{meta.data.version}</b></div>
              <div className="lrow">
                <span>Telegram bot (@briketborbot)</span>
                <b>{meta.data.telegram_configured ? <span className="bg green">Sozlangan</span> : <span className="bg amber">Sozlanmagan</span>}</b>
              </div>
              <div className="lrow">
                <span>Hujjatlar</span>
                <b><a href="/docs" target="_blank" rel="noreferrer" style={{ color: 'var(--ember-d)' }}>/docs</a> · <a href="/api/health" target="_blank" rel="noreferrer" style={{ color: 'var(--ember-d)' }}>/api/health</a></b>
              </div>
            </>
          ) : <Loading />}
        </div>
        <div className="apnl">
          <h4>Ilovalar</h4>
          <div className="lrow"><span>Mijozlar ilovasi</span><b><a {...spaLink('/mijoz')} style={{ color: 'var(--ember-d)' }}>/mijoz</a></b></div>
          <div className="lrow"><span>Yuk xati ilovasi</span><b><a {...spaLink('/yuk')} style={{ color: 'var(--ember-d)' }}>/yuk</a></b></div>
          <div className="lrow"><span>Admin panel</span><b><a href="/admin" style={{ color: 'var(--ember-d)' }}>/admin</a></b></div>
          <div className="lrow"><span>Barcha ilovalar bitta bazadan o'qiydi</span><b>✓</b></div>
        </div>
      </div>
    </>
  )
}

function SettingsForm({ title, fields, values, toast, onSaved }) {
  const uid = useId()
  const [form, setForm] = useState(() => Object.fromEntries(fields.map((f) => [f.key, values[f.key] ?? ''])))
  const [busy, setBusy] = useState(false)

  const dirty = fields.some((f) => String(form[f.key] ?? '') !== String(values[f.key] ?? ''))

  const save = async () => {
    setBusy(true)
    const payload = {}
    for (const f of fields) {
      let v = form[f.key]
      if (f.num) v = parseInt(String(v || '0'), 10) || 0
      payload[f.key] = v
    }
    try {
      await api.patch('/api/settings', payload)
      toast(`${title} saqlandi`)
      onSaved && onSaved()
    } catch (e) {
      toast(errText(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className={'apnl' + (dirty ? ' card-dirty' : '')}>
      <div className="ohead" style={{ marginBottom: 8 }}>
        <h4 style={{ margin: 0 }}>{title}</h4>
        {dirty && <span className="bg amber">Saqlanmagan o'zgarishlar</span>}
      </div>
      <div className="formgrid">
        {fields.map((f) => (
          <div className={'fld' + (f.full ? ' full' : '')} key={f.key}>
            <label htmlFor={`${uid}-${f.key}`}>{f.label}</label>
            <input
              id={`${uid}-${f.key}`}
              className={'inp' + (f.num ? ' num' : '')}
              inputMode={f.num ? 'numeric' : undefined}
              value={form[f.key] ?? ''}
              onChange={(e) => setForm((prev) => ({ ...prev, [f.key]: f.num ? e.target.value.replace(/\D/g, '') : e.target.value }))}
            />
          </div>
        ))}
      </div>
      <div className={dirty ? 'sticky-save' : ''} style={{ marginTop: 10 }}>
        <button type="button" className="btn primary sm" disabled={busy || !dirty} onClick={save}>
          <Icon name="i-check" /> {busy ? 'Saqlanmoqda…' : dirty ? 'Saqlash' : 'Saqlangan'}
        </button>
      </div>
    </div>
  )
}

function StaffRow({ s, toast, onSaved }) {
  const [share, setShare] = useState(String(s.share_pct))
  const [role, setRole] = useState(s.role || '')
  const [busy, setBusy] = useState(false)
  const dirty = share !== String(s.share_pct) || role !== (s.role || '')

  const save = async () => {
    setBusy(true)
    try {
      await api.patch('/api/staff/' + s.id, { share_pct: parseFloat(share.replace(',', '.')) || 0, role })
      toast(`${s.name} saqlandi`)
      onSaved()
    } catch (e) {
      toast(errText(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <tr>
      <td className="nowrap"><b>{s.name}</b></td>
      <td><input className="inp sm" style={{ width: 130 }} value={role} onChange={(e) => setRole(e.target.value)} /></td>
      <td className="r"><input className="inp sm num" style={{ width: 56, textAlign: 'right' }} inputMode="decimal" value={share} onChange={(e) => setShare(e.target.value.replace(/[^\d.,]/g, ''))} /></td>
      <td className="r">
        <button type="button" className="btn soft xs" disabled={!dirty || busy} onClick={save}>{busy ? '…' : 'Saqlash'}</button>
      </td>
    </tr>
  )
}
