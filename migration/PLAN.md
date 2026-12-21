# Briket ERP → Black Diamond: to'liq ko'chirish rejasi

**Holat:** to'liq ko'chirish va arxivlash skripti (`migration/migrate_erp_to_yuk.py`) barcha **35 ta** Briket ERP jadvali (`schema.sql` + `migrations/004..015`) bo'yicha yozilgan va sintetik 35 jadvalli ERP bazasi hamda SQLite sinov bazalarida testdan o'tkazilgan. **Jonli bazaga hech narsa qo'llanmagan. Haqiqiy ERP ma'lumotining nusxasida hali sinovdan o'tkazilmagan.**

## 1. Doira va tamoyil

- **Manba:** Briket ERP (`schema.sql` + `migrations/004..015`, 35 ta jadval). Manba **faqat o'qiladi** (`SELECT` va sxema tekshiruvi).
- **Nishon:** Black Diamond jadvallari (`models.py`) + **`erp_archive`** jadvali (to'g'ridan-to'g'ri jadvali bo'lmagan ERP ma'lumotlarini yo'qotmasdan JSON shaklida saqlash uchun) + `legacy_map` (idempotentlik jurnali).
- **Sukut bo'yicha rejim:**
  - **Dry-run** (tranzaksiya rollback qilinadi, hech narsa yozilmaydi). Yozish uchun `--apply` talab qilinadi.
  - **To'liq ko'chirish** sukut bo'yicha yoqilgan (`include_extended=True`): manbada mavjud barcha 35 ta ERP jadvali ko'chiriladi yoki `erp_archive` ga saqlanadi. Faqat 4 asosiy jadval kerak bo'lsa `--core-only` bayrog'i mavjud.
- **Hech qanday jadval yo'qotilmaydi:** 20 ta ERP jadvali Black Diamond'ning ishchi jadvallariga to'g'ridan-to'g'ri ko'chiriladi; qolgan 15 ta ERP jadvali (va bog'lanmay qolgan/rad etilgan alohida yozuvlar) `erp_archive` jadvaliga 100% saqlanadi.

## 2. Jadvalma-jadval xarita (barcha 35 ta ERP jadvali)

### A. Black Diamond ishchi jadvallariga to'g'ridan-to'g'ri ko'chiriladigan jadvallar (20 ta)

| # | ERP jadvali (manba) | Black Diamond (nishon) | Qoida |
|---|---|---|---|
| 1 | `products` | `products` | `sku` → `name`, `weight_kg` → `weight`/`weight_kg`, `price` → `base_price`/`optom_price`, `description`, `image_urls[0]` → `image`, `is_active`. Avtomatik bog'lanadi; `--links` berilgan ID lar takrorlanmaydi. |
| 2 | `yuk_allowed_users` | `staff` + `yuk_allowed_users` | TEXT `telegram_id` musbat butun songa xavfsiz tekshiriladi; noto'g'ri ID hisobotga (`invalid_telegram_id`) va `erp_archive` ga yoziladi. |
| 3 | `agents` | `staff` + `yuk_allowed_users` | `approved`/`active`/`faol` agentlar `telegram_id` bo'yicha dublikatsiz qo'shiladi; tasdiqlanmagan yoki noto'g'ri `telegram_id` li agentlar `erp_archive` ga saqlanadi. |
| 4 | `yuk_access_requests` | `yuk_access_requests` | `pending`/`approved`/`rejected` → `kutilmoqda`/`tasdiqlangan`/`rad_etilgan`, `notified_at` → `owner_notified`. |
| 5 | `agent_access_requests` | `yuk_access_requests` | `telegram_id`, `telegram_username`, `full_name`, `status`, `created_at`, `decided_at`, `notify_message_id` → `owner_notified`. |
| 6 | `customers` | `stores` | 1:1 (`name`, `phone`, `address`, `is_active`). **`latitude`/`longitude`** bor bo'lsa `map_url = https://maps.google.com/?q={lat},{lng}` sifatida ko'chiriladi. Dublikat telefonlar hisobotda ko'rsatiladi. |
| 7 | `orders` | `orders` | `order_code` oxirgi raqami → `code`, `status` o'zbek holatlariga moslashtiriladi, `total_amount` → `total`, `ordered_at`/`created_at` (UTC naive). Raqamsiz yoki band raqamli buyurtmalar hisobotga va `erp_archive` ga saqlanadi. |
| 8 | `order_items` | `order_items` | `order_id` va `product_id` bog'lanadi (`sku` → `name`, `qty`, `unit_price` → `price`, `line_total`). |
| 9 | `waybills` | `yuk_xatlari` | `waybill_code` → `number`, `sale_date`/`created_at` (Toshkent kuni) → `date`, `customer_id` → `store_id`, `created_by_telegram_id`/`agent_id` → `staff_id`/`created_by_user_id`, `order_id` → `source_order_id` (unikal bo'lsa), `total`/`paid`/`due_date`/`note`. Qarz farqi bo'lsa `--apply` bloklanadi (exit 2). |
| 10 | `waybill_items` | `yuk_xati_items` | `waybill_id` → `yuk_xati_id`, `product_id` avtomatik yoki `--links` orqali bog'lanadi, `product_name` → `name`, `quantity` → `qty`, `price`, `subtotal` → `line_total`. |
| 11 | `agent_debt_payments` | `payments` (`applied = false`) | `customer_id` → `store_id`, `agent_id` → `staff_id`/`user_id`, `amount`, `date` (Toshkent), `notes` → `note`, `method = 'naqd'` (ERP bu jadvalda to'lov turi yo'q). **`applied = false`** qarzni qayta kamaytirmaslik uchun. |
| 12 | `yuk_commission_withdrawals` | `ulush_withdrawals` | `created_by_telegram_id` → `staff_id`/`user_id`, `amount`, `taken_on`/`created_at` → `date`. Xodim topilmasa hisobotga va `erp_archive` ga tushadi. |
| 13 | `agent_commission_withdrawals` | `ulush_withdrawals` | `agent_id` → `staff_id`/`user_id`, `amount`, `created_at` → `date`. Xodim topilmasa hisobotga va `erp_archive` ga tushadi. |
| 14 | `settings` | `settings` | Faqat nishon bazada yo'q kalitlar qo'shiladi; mavjud Black Diamond sozlamalari o'zgartirilmaydi. |
| 15 | `customer_order_notifications` | `notifications` (`kind = 'order'`) | `order_id`, `telegram_id` → `staff_id`, `status`, `sent_at`/`created_at`. |
| 16 | `debt_reminders` | `notifications` (`kind = 'reminder'`) | `waybill_id`, `customer_id`, `kind`, `sent_at`, `status`. |
| 17 | `materials` | `raw_materials` | `name`, `initial_stock` → `qty`, `unit`, `note` (+ narx eslatmasi). |
| 18 | `recipes` | `recipes` + `erp_archive` | Mahsulot bo'yicha tarkib (`composition`) jamlanib `recipes` ga yoziladi; aniq sonli qatorlar (`material_id`, `qty`, `line_amount`) `erp_archive` da ham to'liq saqlanadi. |
| 19 | `batches` | `batches` | `packaging` orqali `product_id` aniqlanadi (`batch_code` → `code`, `bags_count`/`estimated_kg` → `qty`, `packed_kg` → `packed`, `status`, `note`). Nishonda mahsulot bo'lmasa `erp_archive` ga saqlanadi. |
| 20 | `expenses` | `expenses` | `expense_date`/`created_at` → `date`, `category`, `note` → `title`, `amount`. |

### B. `erp_archive` jadvalida 100% saqlanadigan ERP jadvallari (15 ta)

Black Diamond sxemasida bu jadvallar uchun alohida ishchi jadval yo'q yoki ularni to'g'ridan-to'g'ri yozish ikki marta hisoblash xavfini tug'diradi. Shuning uchun barcha qatorlar **`erp_archive`** (`source_table`, `source_key`, `payload` JSON) jadvaliga idempotent tarzda saqlanadi:

| # | ERP jadvali | Nega `erp_archive` da saqlanadi |
|---|---|---|
| 21 | `payments` | ERP order/partner/yuk-sql/qaytarish to'lovlari (`method`, `order_id`, `partner_id`, `kind`, `reverses_payment_id` ustunlari bilan). `agent_debt_payments` bilan ikki marta hisoblanib ketmasligi uchun BD `payments` ga emas, `erp_archive` ga to'liq saqlanadi. |
| 22 | `partners` | Hamkorlar/dilerlar (BD da alohida `partners` jadvali yo'q). |
| 23 | `shipments` | Diler/hamkor jo'natmalari. |
| 24 | `reyslar` | Reys yozuvlari (BD da `reyslar` jadvali yo'q). |
| 25 | `reys_items` | Reys mahsulotlari. |
| 26 | `packaging` | Qadoqlash jurnali (shuningdek `batches.product_id` ni aniqlashda ishlatiladi). |
| 27 | `material_movements` | Xomashyo kirim-chiqim harakatlari. |
| 28 | `payment_allocations` | To'lovlarning yuk xatlariga taqsimoti. |
| 29 | `payment_claims` | Mijoz to'lov da'volari. |
| 30 | `store_credits` | Do'kon ortiqcha to'lov/kredit qoldiqlari. |
| 31 | `agent_commission_events` | Agent ulush hodisalari tarixi. |
| 32 | `agent_debt_allocations` | Agent qarz to'lovi taqsimoti. |
| 33 | `customer_map` | Eski tizim mijoz UUID xaritasi. |
| 34 | `product_map` | Eski tizim mahsulot UUID xaritasi. |
| 35 | `archived_rows` | ERP ning o'zidagi arxiv yozuvlari. |

Manbada kutilmagan qo'shimcha (tizim bo'lmagan) jadval bo'lsa, u ham avtomatik ravishda `erp_archive` ga saqlanadi.

**Nega `payments.applied = false`:** Taxmin: ERP `waybills.paid_amount` allaqachon to'lovlarni o'z ichiga oladi. Ko'chirilgan to'lovlar `applied = true` bo'lsa, Black Diamond FIFO (`store_ledger`) qarzni ikkinchi marta kamaytiradi. `applied = false` to'lovlar tarix sifatida saqlanadi va qarzni o'zgartirmaydi. **Bu taxmin haqiqiy ERP ma'lumotida hali tekshirilmagan** (§5).

## 3. Ishlatish tartibi

1. **ERP nusxasi.** Egasi `pg_dump` qiladi va nusxani alohida lokal/sinov bazasiga tiklaydi (jonli bazaga ulanilmaydi).
2. **Black Diamond nusxasi.** Bo'sh nusxa (nomida `copy`, `test` yoki `tmp` so'zi bo'lishi shart): `cd api && DATABASE_URL=<nusxa> python cli.py init-db`.
3. **Dry-run (sukut bo'yicha to'liq ko'chirish):** `python migration/migrate_erp_to_yuk.py --source <erp_nusxa> --target <bd_nusxa> --report report.json`.
4. **Nusxada `--apply`:** `python migration/migrate_erp_to_yuk.py --source <erp_nusxa> --target <bd_nusxa> --apply --report report_apply.json`.
5. **Solishtirish.** Do'konlar soni, yuk xatlari soni, Σ(total − paid) ERP qarziga tengligi, `erp_archive` qatorlari soni tekshiriladi.
6. **Takroriy `--apply`.** `inserted` va `archived` hamma joyda `0` bo'lishi shart (100% idempotent).
7. **Jonli bazaga ko'chirish** bu rejaning doirasida emas; haqiqiy nusxada muvaffaqiyatli sinov va egasining alohida tasdig'isiz bajarilmaydi.

## 4. Xavfsizlik

- Sukut: **dry-run** (rollback). Yozish faqat `--apply` bilan.
- Kodda `DELETE`, `UPDATE`, `DROP` yo'q (avtomatik test bilan tekshiriladi). Faqat `INSERT` va `SELECT`.
- Nishon baza nomi so'z bo'yicha `copy`, `test` yoki `tmp` bo'lishi shart; `live`, `prod`, `production` so'zi bo'lsa rad etiladi.
- `APP_ENV=production` da va manba == nishon bo'lganda rad etiladi.
- Manba sxemasi oldindan tekshiriladi; majburiy ustun yo'q bo'lsa hech narsa yozmasdan to'xtaydi.
- Qarz farqi (`total - paid != debt_amount`) bo'lsa `--apply` bloklanadi (exit 2).

## 5. Hali tekshirilmagan / ochiq qismlar

- **Haqiqiy ERP bazasi nusxasida sinov qilinmagan.** Barcha testlar hozircha `schema.sql` + `migrations/004..015` asosidagi sintetik ma'lumotda o'tgan.
- **`applied = false` taxmini** va **`waybill_code`/`order_code` formatlari** haqiqiy ERP ma'lumotida tasdiqlanishi kerak.
- **To'lov turi (`agent_debt_payments`):** ERP `agent_debt_payments` jadvalida `method` ustuni yo'q, shuning uchun `naqd` sukut qilinadi (`method_defaulted` hisobotda). ERP `payments` jadvalidagi haqiqiy `method` qiymatlari (`cash`/`card` va h.k.) `erp_archive` da to'liq saqlanadi.
- **Ombor qoldig'i:** ko'chirilgan yuk xatlari `products.stock` ni avtomatik o'zgartirmaydi; haqiqiy qoldiq ko'chirishdan keyin egasi tomonidan tasdiqlanishi kerak.

## 6. Sinovlar

- `api/tests/test_migration.py` (asosiy ko'chirish, himoyalar, idempotentlik)
- `api/tests/test_migration_ledger.py` (do'kon qarzi ERP qarziga tengligi)
- `api/tests/test_migration_full.py` (barcha 35 ta ERP jadvali: 20 ta to'g'ridan-to'g'ri + 15 ta `erp_archive`, koordinatalar, sozlamalar daxlsizligi, `--core-only`, manba daxlsizligi, `DELETE/UPDATE/DROP` yo'qligi)


## 7. 2026-12-21 dagi qo'shimcha o'zgarishlar (lokal)

- **ERP `payments`:** barcha qatorlar `erp_archive` da saqlanadi. Bundan tashqari, `agent_debt_payments` bilan mos kelmagan, do'koni aniqlangan, musbat va qaytarilmagan ERP to'lovlari `payments` ga tarixiy yozuv (`applied = false`) sifatida o'z `method` qiymati bilan yoziladi (`cash` → `naqd`, `card` → `karta`). Mos kelganlari qayta yozilmaydi. Bir xil mijoz + summa + kun bo'yicha `agent_debt_payments` bor, lekin moslik aniqlanmagan bo'lsa, dublikat xavfi sababli faqat arxivda qoladi (`erp_payments_possible_duplicate_archive_only`). Faqat hamkor/diler (partner) to'lovlari, qaytarishlar va musbat bo'lmagan summalar faqat arxivda.
- **Qarz to'lovi usuli:** `agent_debt_payments` da `method` ustuni yo'q. Usul ERP `payments` dan olinadi: avval `agent_debt_allocations` ↔ `payment_allocations` (bir xil yuk xati va summa), keyin mijoz + summa + Toshkent kuni bo'yicha. Yagona usul topilmasa `naqd` (`method_defaulted`).
- **Xomashyo qoldig'i:** `raw_materials.qty` = `materials.initial_stock` + kirim − chiqim (`material_movements`), ERP dagi qoldiq formulasi bilan bir xil. Harakatlar tarixi `erp_archive` da.
- **ERP arxivi ko'rinishi:** admin panelda "ERP arxivi" bo'limi va `GET /api/owner/erp-archive/tables`, `GET /api/owner/erp-archive?table=...` — faqat egasi (xodimga 403). Faqat o'qish.
- Ishchi jadvali yo'q yozuvlar (hamkorlar, jo'natmalar, reyslar, qadoqlash jurnali, to'lov da'volari, do'kon kreditlari, ulush hodisalari, xaritalar) ilova hisob-kitoblariga ta'sir qilmaydi; ular faqat arxiv ko'rinishida o'qiladi.
- Oldin eski skript bilan ko'chirilgan nusxada xomashyo qoldig'i va to'lov usuli qayta hisoblanmaydi (skript mavjud qatorlarni o'zgartirmaydi).
