import { useCallback, useEffect, useRef, useState } from 'react'

/** Mahsulot rasmlari ro'yxati: image_urls bo'lsa u, aks holda [image]. Takrorlar olib tashlanadi. */
export function productImages(p) {
  const list = Array.isArray(p && p.image_urls) ? p.image_urls : []
  const out = []
  for (const u of list) {
    const s = typeof u === 'string' ? u.trim() : ''
    if (s && !out.includes(s)) out.push(s)
  }
  if (!out.length && p && p.image) out.push(p.image)
  if (p && p.image && out[0] !== p.image && !Array.isArray(p.image_urls)) out.unshift(p.image)
  return out.length ? out : ['/img/1kg-umumiy.jpg']
}

/**
 * Suriladigan galereya: CSS scroll-snap, barmoq bilan surish, sichqoncha bilan sudrash,
 * kompyuterda chap/o'ng strelkalar, nuqtalar va "1 / 3" hisoblagichi.
 * Har bir slayd 4:3, oq fon, object-fit: cover — qora chet yo'q.
 */
export default function Gallery({ images, alt = '', className = '', showArrows = true, badge = null }) {
  const imgs = images && images.length ? images : ['/img/1kg-umumiy.jpg']
  const trackRef = useRef(null)
  const [idx, setIdx] = useState(0)
  const drag = useRef(null)
  const multi = imgs.length > 1

  const onScroll = useCallback(() => {
    const el = trackRef.current
    if (!el || !el.clientWidth) return
    const i = Math.round(el.scrollLeft / el.clientWidth)
    setIdx(Math.max(0, Math.min(imgs.length - 1, i)))
  }, [imgs.length])

  const goTo = useCallback((i, smooth = true) => {
    const el = trackRef.current
    if (!el) return
    const n = Math.max(0, Math.min(imgs.length - 1, i))
    el.scrollTo({ left: n * el.clientWidth, behavior: smooth ? 'smooth' : 'auto' })
    setIdx(n)
  }, [imgs.length])

  // O'lcham o'zgarsa joriy slayd joyida qolsin
  useEffect(() => {
    const el = trackRef.current
    if (!el || typeof ResizeObserver === 'undefined') return
    const ro = new ResizeObserver(() => { el.scrollTo({ left: idx * el.clientWidth, behavior: 'auto' }) })
    ro.observe(el)
    return () => ro.disconnect()
  }, [idx])

  const onPointerDown = (e) => {
    if (e.pointerType !== 'mouse' || !multi) return
    const el = trackRef.current
    drag.current = { x: e.clientX, left: el.scrollLeft, moved: false }
  }
  const onPointerMove = (e) => {
    const d = drag.current
    if (!d) return
    const dx = e.clientX - d.x
    if (Math.abs(dx) > 4) d.moved = true
    trackRef.current.scrollLeft = d.left - dx
  }
  const endDrag = () => {
    const d = drag.current
    if (!d) return
    drag.current = null
    const el = trackRef.current
    goTo(Math.round(el.scrollLeft / el.clientWidth))
  }

  const onKeyDown = (e) => {
    if (!multi) return
    if (e.key === 'ArrowRight') { e.preventDefault(); goTo(idx + 1) }
    if (e.key === 'ArrowLeft') { e.preventDefault(); goTo(idx - 1) }
  }

  const stop = (e) => e.stopPropagation()

  return (
    <div className={'gal' + (multi ? ' multi' : '') + (className ? ' ' + className : '')} onKeyDown={onKeyDown} tabIndex={multi ? 0 : -1}
      role={multi ? 'region' : undefined} aria-roledescription={multi ? 'karusel' : undefined} aria-label={alt || undefined}>
      <div
        className="gal-track"
        ref={trackRef}
        onScroll={onScroll}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={endDrag}
        onPointerLeave={endDrag}
        onPointerCancel={endDrag}
        onClick={(e) => { if (drag.current && drag.current.moved) stop(e) }}
      >
        {imgs.map((src, i) => (
          <div className="gal-slide" key={src + i} aria-hidden={i !== idx}>
            <img src={src} alt={alt ? alt + (multi ? ' — ' + (i + 1) : '') : ''} loading={i === 0 ? 'eager' : 'lazy'} draggable={false} />
          </div>
        ))}
      </div>
      {badge}
      {multi && (
        <>
          {showArrows && (
            <>
              <button type="button" className="gal-arrow prev" aria-label="Oldingi rasm" disabled={idx === 0}
                onClick={(e) => { stop(e); goTo(idx - 1) }}>‹</button>
              <button type="button" className="gal-arrow next" aria-label="Keyingi rasm" disabled={idx === imgs.length - 1}
                onClick={(e) => { stop(e); goTo(idx + 1) }}>›</button>
            </>
          )}
          <div className="gal-dots" aria-hidden="true">
            {imgs.map((_, i) => (
              <button type="button" key={i} tabIndex={-1} className={'gal-dot' + (i === idx ? ' on' : '')}
                onClick={(e) => { stop(e); goTo(i) }} />
            ))}
          </div>
          <span className="gal-count">{idx + 1} / {imgs.length}</span>
        </>
      )}
    </div>
  )
}

/** Ro'yxat kartasidagi kichik "N rasm" belgisi. */
export function PhotoCount({ p, className = '' }) {
  const n = productImages(p).length
  if (n < 2) return null
  return <span className={'pcount' + (className ? ' ' + className : '')}>{n} rasm</span>
}
