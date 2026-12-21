// Xaritadan joylashuv tanlash — Leaflet + OpenStreetMap (bepul, API kalitsiz).
// Xarita plitkalari internetdan yuklanadi; internet bo'lmasa (masalan, sandbox ko'rinish)
// xarita foni bo'sh qoladi, lekin «Mening joylashuvim» (GPS) va pinni qo'lda qo'yish ishlayveradi.
// Bu komponent varaq (Sheet) ichida inline ochiladi — ichma-ich modal bo'lmasligi uchun.
import { useEffect, useRef, useState } from 'react'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { Icon } from './ui'

const TASHKENT = [41.311081, 69.240562]

export function fmtCoord(v) {
  const n = Number(v)
  return Number.isFinite(n) ? n.toFixed(5) : ''
}

export default function LocationPicker({ initial, onPick, onCancel }) {
  const boxRef = useRef(null)
  const mapRef = useRef(null)
  const markerRef = useRef(null)
  const startPos = initial && Number.isFinite(Number(initial.lat)) && Number.isFinite(Number(initial.lon))
    ? { lat: Number(initial.lat), lon: Number(initial.lon) }
    : null
  const [pos, setPos] = useState(startPos)
  const [msg, setMsg] = useState('')
  const [locating, setLocating] = useState(false)

  // Xarita va bosish → pin
  useEffect(() => {
    const el = boxRef.current
    if (!el || mapRef.current) return undefined
    let map
    try {
      map = L.map(el, { center: startPos ? [startPos.lat, startPos.lon] : TASHKENT, zoom: startPos ? 16 : 12, zoomControl: true })
      try { map.attributionControl.setPrefix('') } catch (e) { /* ignore */ }
      L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
        maxZoom: 19,
        attribution: '&copy; OpenStreetMap',
      }).addTo(map)
      map.on('click', (e) => setPos({ lat: e.latlng.lat, lon: e.latlng.lng }))
    } catch (err) {
      setMsg("Xarita yuklanmadi — «Mening joylashuvim» tugmasidan foydalaning")
      return undefined
    }
    mapRef.current = map
    const t = setTimeout(() => { try { map.invalidateSize() } catch (e) { /* ignore */ } }, 80)
    return () => {
      clearTimeout(t)
      try { map.remove() } catch (e) { /* ignore */ }
      mapRef.current = null
      markerRef.current = null
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // Pin: joylashuv o'zgarganda qo'yiladi / suriladi
  useEffect(() => {
    const map = mapRef.current
    if (!map) return
    if (!pos) {
      if (markerRef.current) {
        try { map.removeLayer(markerRef.current) } catch (e) { /* ignore */ }
        markerRef.current = null
      }
      return
    }
    const ll = [pos.lat, pos.lon]
    if (markerRef.current) {
      markerRef.current.setLatLng(ll)
    } else {
      const icon = L.divIcon({
        className: 'bdpin',
        html: '<div class="bdpin-dot"></div>',
        iconSize: [24, 24],
        iconAnchor: [12, 12],
      })
      const mk = L.marker(ll, { icon, draggable: true }).addTo(map)
      mk.on('dragend', () => {
        const p = mk.getLatLng()
        setPos({ lat: p.lat, lon: p.lng })
      })
      markerRef.current = mk
    }
    try { map.panTo(ll) } catch (e) { /* ignore */ }
  }, [pos])

  const locateMe = () => {
    setMsg('')
    if (typeof navigator === 'undefined' || !navigator.geolocation) {
      setMsg("Brauzer joylashuvni aniqlashni qo'llamaydi")
      return
    }
    setLocating(true)
    navigator.geolocation.getCurrentPosition(
      (g) => {
        setLocating(false)
        const p = { lat: g.coords.latitude, lon: g.coords.longitude }
        setPos(p)
        if (mapRef.current) {
          try { mapRef.current.setView([p.lat, p.lon], 16) } catch (e) { /* ignore */ }
        }
      },
      () => {
        setLocating(false)
        setMsg("Joylashuvni aniqlab bo'lmadi — xaritani bosib qo'lda belgilang")
      },
      { enableHighAccuracy: true, timeout: 12000, maximumAge: 30000 },
    )
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
      <div className="mappick" ref={boxRef} aria-label="Xarita" />
      <div className="mapinfo">
        <span>{pos ? `${fmtCoord(pos.lat)}, ${fmtCoord(pos.lon)}` : 'Xaritani bosib joyni belgilang'}</span>
        <button type="button" className="btn dark xs" onClick={locateMe} disabled={locating}>
          <Icon name="i-pin" /> {locating ? 'Aniqlanmoqda…' : 'Mening joylashuvim'}
        </button>
      </div>
      {msg && <div className="note warn"><Icon name="i-alert" /><span>{msg}</span></div>}
      <div className="note">
        <Icon name="i-pin" />
        <span>Xaritani bosib yoki pinni surib yetkazib berish joyini belgilang, so'ng «Tasdiqlash»ni bosing.</span>
      </div>
      <div className="btnrow">
        <button type="button" className="btn ghost sm" onClick={onCancel}>Bekor qilish</button>
        <button type="button" className="btn primary sm" disabled={!pos} onClick={() => pos && onPick(pos)}>
          <Icon name="i-check" /> Tasdiqlash
        </button>
      </div>
    </div>
  )
}
