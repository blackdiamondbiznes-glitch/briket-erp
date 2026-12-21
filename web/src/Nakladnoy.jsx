// Yuk xati (nakladnoy) tarkibi — yuk ilovasida ham, admin panelda ham ishlatiladi
import { Icon } from './ui'
import { dmy, fmt, som } from './util'

export function NakladnoyBody({ yx, onCopy, onSend, onEdit, sendLabel = 'Yuborish' }) {
  if (!yx) return null
  return (
    <>
      <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 3 }}>
        <div className="ohead" style={{ marginBottom: 4 }}>
          <div>
            <div className="slabel">Yuk xati</div>
            <div style={{ fontSize: 22, fontWeight: 800, letterSpacing: '-.01em', lineHeight: 1.15 }}>№ {yx.number}</div>
          </div>
          <span className={'bg ' + (yx.debt > 0 ? 'amber' : 'green')}>
            {yx.debt > 0 ? `Qarz · ${som(yx.debt)}` : "To'langan"}
          </span>
        </div>
        <div className="srow"><span>Xaridor</span><b style={{ textAlign: 'right' }}>{yx.buyer}</b></div>
        {yx.map_url && (
          <div className="srow">
            <span>Xarita</span>
            <b><a href={yx.map_url} target="_blank" rel="noreferrer" style={{ color: 'var(--ember-d)' }}>Xaritada ochish</a></b>
          </div>
        )}
        <div className="srow"><span>Sana</span><b>{dmy(yx.date)}</b></div>
        <div className="srow"><span>To'lov turi</span><b>{yx.payment_type === 'karta' ? 'Karta' : 'Naqd'}</b></div>
        {yx.note && (
          <div className="ocard" style={{ boxShadow: 'none', padding: 0 }}>
            <div className="onote" style={{ marginTop: 4 }}>{yx.note}</div>
          </div>
        )}
      </div>

      <div className="card">
        <div className="slabel" style={{ marginBottom: 2 }}>Mahsulotlar</div>
        {yx.items.map((it, i) => (
          <div className="citem" key={i}>
            <div className="ci-info">
              <b>{it.name} <span style={{ color: 'var(--coal-400)', fontWeight: 600 }}>· {it.weight}</span></b>
              <small>{it.qty} dona × {fmt(it.price)} so'm</small>
            </div>
            <div className="ci-sum">{som(it.line_total)}</div>
          </div>
        ))}
        <div style={{ marginTop: 6 }}>
          <div className="srow"><span>Jami</span><b>{som(yx.total)}</b></div>
          <div className="srow"><span>To'landi</span><b>{som(yx.paid)}</b></div>
          {yx.debt > 0 && (
            <div className="srow total"><span>Qarz</span><b className="neg">{som(yx.debt)}</b></div>
          )}
          {yx.debt > 0 && yx.due_date && (
            <div className="srow"><span>Qaytarish muddati</span><b>{dmy(yx.due_date)}</b></div>
          )}
        </div>
      </div>

      <details className="docdet">
        <summary>
          <span className="slabel">Nakladnoy matni</span>
          <span className="dopen"><span className="b">Ko'rsatish ▾</span><span className="a">Yopish ▴</span></span>
        </summary>
        <div className="docbox">{yx.doc_text}</div>
      </details>

      {(onCopy || onSend || onEdit) && (
        <div className="btnrow" style={{ flexWrap: 'wrap' }}>
          {onCopy && (
            <button type="button" className="btn ghost sm" onClick={onCopy}>
              <Icon name="i-copy" /> Nusxalash
            </button>
          )}
          {onSend && (
            <button type="button" className="btn dark sm" onClick={onSend}>
              <Icon name="i-send" /> {sendLabel}
            </button>
          )}
          {onEdit && (
            <button type="button" className="btn soft sm" onClick={onEdit}>
              <Icon name="i-edit" /> Tahrirlash
            </button>
          )}
        </div>
      )}
    </>
  )
}
