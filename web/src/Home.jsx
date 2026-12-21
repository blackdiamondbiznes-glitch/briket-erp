// Kirish sahifasi — uchta ilovaga yo'naltiruvchi.
// Admin havolasi faqat egasiga ko'rinadi (server /api/me dan aniqlanadi).
import { useEffect, useState } from 'react'
import { Icon, Logo } from './ui'
import { api, getInitData } from './api'

const APPS = [
  {
    href: '/mijoz',
    icon: 'i-grid',
    title: 'Mijozlar ilovasi',
    desc: "Katalog, savat va buyurtmalar. Mijoz Telegram orqali (@briket_mijoz_bot) ham buyurtma beradi — buyurtma yuk xati ilovasiga darhol tushadi.",
    tags: ['Katalog', 'Savat', 'Buyurtmalar', 'Aloqa'],
    owner: false,
  },
  {
    href: '/yuk',
    icon: 'i-receipt',
    title: 'Yuk xati ilovasi',
    desc: "Sotuvchi uchun: sotuv va nakladnoy, do'konlar va qarzlar, ulush hisobi, eslatmalar, reklama katalogi va mijozdan kelgan buyurtmalar.",
    tags: ['Sotuv', "Do'kon", 'Ulush', 'Eslatma', 'Reklama'],
    owner: false,
  },
  {
    href: '/admin',
    icon: 'i-factory',
    title: 'Admin panel',
    desc: "Briket ERP: ishlab chiqarish, ombor va qadoqlash, narxlar, buyurtmalar, qarzlar, pul va hisobotlar — hammasi bitta bazada.",
    tags: ['Boshqaruv', 'Ishlab chiqarish', 'Ombor', 'Hisobotlar'],
    owner: true,
  },
]

export default function Home() {
  const [me, setMe] = useState(null)

  useEffect(() => {
    if (!getInitData()) {
      setMe({ is_owner: false })
      return
    }
    api
      .get('/api/me')
      .then((d) => setMe({ is_owner: !!d.is_owner }))
      .catch(() => setMe({ is_owner: false }))
  }, [])

  const isOwner = !!(me && me.is_owner)
  const cards = APPS.filter((a) => !a.owner || isOwner)

  return (
    <div className="home">
      <div className="home-in">
        <div className="home-top">
          <Logo kind="w" />
          <div className="bn">
            BLACK DIAMOND
            <i>BRIKET SAVDO TIZIMI</i>
          </div>
        </div>
        <h1>
          {isOwner ? 'Uchta ilova — ' : 'Ilovalar — '}
          <em>bitta tizim.</em>
        </h1>
        <p className="home-sub">
          Mijozlar katalogi, yuk xati{isOwner ? ' va admin panel' : ''} bir xil ma'lumot bazasida real vaqtda ishlaydi:
          mijoz buyurtmasi yuk xati ilovasiga tushadi, yuk xati esa ombor va hisobotlarni yangilaydi.
        </p>
        <div className="home-cards">
          {cards.map((a) => (
            <a className="hcard" href={a.href} key={a.href}>
              <span className="hi"><Icon name={a.icon} /></span>
              <b>{a.title}</b>
              <small>{a.desc}</small>
              <div className="tags">
                {a.tags.map((t) => <span key={t}>{t}</span>)}
              </div>
              <span className="go">Ochish <Icon name="i-chev" /></span>
            </a>
          ))}
        </div>
        <div className="home-foot">
          <span>Manzillar: <code>/mijoz</code> · <code>/yuk</code>{isOwner ? <> · <code>/admin</code></> : null}</span>
          <span>API: <code>/api/health</code></span>
          <span>Telegram: @briket_mijoz_bot · @briketborbot</span>
        </div>
      </div>
    </div>
  )
}
