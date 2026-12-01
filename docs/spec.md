# Meal Prep App — специфікація v0.1

Дата: 2026-12-01 · Власник: Роман · Статус: затверджено до етапу 0

---

## 1. Продукт

**Проблема.** Планування meal prep наперед для кількох людей з різними цілями — це ручна арифметика: порції під ккал кожного, сумарні грамовки на партію, кратність упаковок, список покупок на кілька днів готування.

**Рішення.** Застосунок, де household (1+ людей) обирає страви на цикл, а застосунок рахує порції на кожну людину, партії, упаковки і список покупок.

**Перший користувач.** Роман і дружина: 1600 ккал/день кожен, цикл А/Б, закупка в суботу. Застосунок має повністю замінити нинішній процес у чаті.

**Майбутні користувачі.** Будь-хто з іншими цілями, складом household, циклами і продуктами.

### Принципи
- Точність понад усе: сира вага, без грубих округлень, прозорі розрахунки.
- Мінімум ручної роботи: обрав страви → отримав порції і список.
- Ніколи порожній екран (див. §6).
- Рішення з наслідками (упаковки, заміни) приймає користувач, застосунок пропонує варіанти.

---

## 2. Скоуп

### MVP (етапи 0–5)
- Вхід: Google OAuth + magic link
- Профілі з цілями, household, запрошення за посиланням
- База продуктів: глобальна (стартовий набір) + продукти household, пошук з синонімами, перевизначення значень
- Рецепти: CRUD, інгредієнти в сирій вазі, scalable, гарнір/філер, yield_factor, зберігання/заморожування, кроки
- Шаблон циклу (А/Б за замовчуванням), створення плану, carryover
- Автоматичні порції на людину, таблиця «порція кожного / всього на набір»
- Перевірки: ккал/білок на день, діапазони прийомів, упаковки з варіантами вирішення, заборонені продукти
- Список покупок на весь цикл з чекбоксами

### Після MVP (етап 6)
PWA (встановлення, офлайн-список покупок), онбординг з вибором «що зазвичай купуєш», стартова бібліотека рецептів для нових користувачів.

### Пізніше (не робити без окремої задачі)
Скан штрихкоду → фото етикетки (vision API, платно) → глобальна база з верифікацією → мультизмінний розв'язувач порцій → Expo/iOS, HealthKit → трекінг ваги.

---

## 3. Модель даних

Усі КБЖВ — на 100 г сирого продукту. `scope`: `global | household | user`.

### Користувачі
**profiles** (1:1 з `auth.users`)
- `id`, `display_name`, `avatar_url`
- `kcal_target` (напр. 1600), `kcal_tolerance` (50)
- `protein_min_g`, `protein_max_g` (100–150)
- `fat_pct` (25), `carbs_pct_min`, `carbs_pct_max` (35–40)
- `meal_slots` jsonb: `[{key:"breakfast", label:"Сніданок", kcal:450, range:[350,470]}, {key:"lunch", …600, [530,660]}, {key:"dinner", …550, [530,660]}]`
- `daily_extras` jsonb: `[{name:"Кава з молоком", times:2, kcal:60, protein_g:…, fat_g:…, carbs_g:…}]`
- `excluded_product_ids` uuid[], `excluded_tags` text[] (напр. `fish`, `seafood`, `soup`)
- `rules` jsonb (напр. `{ "raw_dairy": false }`)

**households**: `id`, `name`, `created_by`
**household_members**: `household_id`, `user_id`, `role` (`owner|member`)
**household_invites**: `token`, `household_id`, `expires_at`, `used_by`

### Продукти
**products**
- `id`, `scope`, `owner_user_id?`, `household_id?`
- `name_uk`, `name_en?`, `synonyms` text[], `category` (м'ясо, молочка, крупи, овочі, фрукти, соуси, спеції, інше), `tags` text[]
- `kcal`, `protein_g`, `fat_g`, `carbs_g`, `fiber_g?`
- `barcode?`, `brand?`, `source` (`seed_calorie_db|usda|off|label_scan|manual`), `verified` bool, `notes`

**product_packages**: `product_id`, `household_id?` (null = глобальний типовий), `size_g`, `enforce_multiple` bool
**household_product_overrides**: `household_id`, `product_id`, перевизначені КБЖВ/назва, `favorite` bool

### Рецепти
**recipes**
- `id`, `scope`, власник, `name`, `kind` (`dish|garnish|filler|component`)
- `meal_slot_keys` text[], `base_servings`, `yield_factor?`
- `storage_days`, `freezable`, `is_fresh` (салати)
- `needs_garnish` bool, `has_filler` bool
- `equipment` text[], `method` jsonb (кроки з температурою/часом), `tags`, `notes`

**recipe_ingredients**: `recipe_id`, `product_id`, `raw_g_per_serving`, `scalable` bool, `role` (`main|sauce|filler_slot`), `optional` bool, `sort`

### Цикли і плани
**cycle_templates**: `household_id`, `name`, `shopping_weekday`, `sets` jsonb:
`[{key:"A", label:"Набір А", prep_weekday:0, eat_days:4}, {key:"B", label:"Набір Б", prep_weekday:4, eat_days:3}]`

**plans**: `id`, `household_id`, `template_id`, `start_date`, `status` (`draft|approved`), `snapshot` jsonb (повний результат engine на момент затвердження)

**plan_meals**: `plan_id`, `set_key`, `slot_key`, `recipe_id`, `garnish_recipe_id?`, `filler_product_id?`, `veg_mix?` jsonb

**plan_participation**: `plan_meal_id`, `profile_id`, `servings` (за замовчуванням = eat_days; 0 = пропускає; менше = carryover)

**plan_portions**: `plan_meal_id`, `profile_id`, `multiplier`, `garnish_raw_g?`, обчислені макроси (кеш)

**shopping_items**: `plan_id`, `product_id`, `total_raw_g`, `package_size_g?`, `packages?`, `checked`, `note`

### RLS
Читання глобальних продуктів/рецептів — усім автентифікованим. Усе інше — лише членам відповідного household (або власнику для `scope=user`). Запис у `global` — тільки адмін (service role / seed).

---

## 4. Engine (`packages/engine`)

Чисті функції. Вхід/вихід — Zod-схеми.

| Модуль | Функція | Суть |
|---|---|---|
| `nutrition` | `macrosFor(items, products)` | сума КБЖВ за сирою вагою, з ігноруванням спецій |
| | `checkProductConsistency(p)` | 4/9/4 vs kcal, попередження > 10% |
| | `cookedWeight(rawTotal, yieldFactor)` | готова вага для фасування |
| `portions` | `fitPortion(recipe, garnish?, slotTarget, profile)` | множник для scalable-інгредієнтів під ккал слоту; білок як перевірка |
| `plan` | `buildPlan(template, meals, participation, profiles, products)` | порції на людину + партії на набір + підсумки дня |
| `packaging` | `checkPackaging(plan, packages)` | сума по циклу vs кратність; варіанти ↑/↓ з новою вагою на порцію |
| `shopping` | `buildShoppingList(plan, packages)` | агрегація всіх наборів, категорії, к-сть упаковок, `is_fresh` окремо |
| `validate` | `validatePlan(plan, profiles, rules)` | ккал/день ±допуск, діапазони слотів, білок, заборони, ліміт інгредієнтів → `errors[]`, `warnings[]` |

### Підгонка порцій v1 (рішення)
Для кожної пари (страва, профіль): `k = (slot_kcal − fixed_kcal) / scalable_kcal`, де fixed — нескалабельні інгредієнти (напр. соус), scalable — решта + гарнір. `k` обмежений [0.5, 2.0]. Білок і діапазон слоту — перевірки з попередженнями. Якщо `k` впирається в межу → попередження «страва не вміщується в ціль».

**Відоме обмеження v1:** збільшення порції збільшує і м'ясо, і гарнір пропорційно; підняти білок без ккал не можна. Мультизмінна версія — пізніше.

### Golden-тести
Портувати перевірки з `docs/reference/legacy-skills/plan-checks/` і відтворити результати на `sample_plan.json` / `sample_cycle.json`. Розбіжність з `plan_checks.py` → або баг в engine, або задокументоване свідоме рішення.

---

## 5. Екрани MVP (дизайн — Роман, Figma)

1. **Вхід** — Google / email (magic link)
2. **Профіль** — цілі, слоти прийомів їжі, щоденні добавки, виключення
3. **Household** — учасники, запросити за посиланням
4. **Продукти** — пошук, фільтр за категорією, картка продукту, додати/перевизначити
5. **Рецепти** — список, редактор (інгредієнти в сирій вазі, scalable, гарнір/філер, кроки), живий підрахунок КБЖВ на порцію
6. **Новий план** — шаблон циклу → сітка «набір × прийом їжі» → вибір страв, гарніру, філера → carryover/пропуски
7. **План** — по наборах: картка страви з таблицею «порція кожного / всього», готова вага, кроки, зберігання; підсумки дня по людях; попередження і конфлікти упаковок з кнопками вибору
8. **Список покупок** — категорії, чекбокси, к-сть упаковок; мобільний

---

## 6. Стартові дані (seed)

- **Продукти:** `docs/reference/calorie-db.md` (верифіковані, `source=seed_calorie_db`) + ~300 базових продуктів USDA FoodData Central (public domain) з українськими назвами і синонімами. Кожен продукт проходить 4/9/4-перевірку; невідповідності — в звіт для Романа, не мовчки.
- **Упаковки:** `docs/reference/package-sizes.md`.
- **Рецепти:** перевірені страви Романа з Notion (експорт окремою задачею на етапі 2).
- **Шаблон циклу:** А/Б.

---

## 7. Етапи і критерії готовності

| # | Етап | Готово, коли |
|---|---|---|
| 0 | **Сетап**: монорепо, engine/web скелети, Tailwind+shadcn, Vitest, ESLint/Prettier, GitHub repo (private), CI (typecheck+test), Supabase-проєкт підключено (CLI, `.env.local`), деплой на Cloudflare Pages | сторінка «Hello» відкривається за публічним URL; CI зелений; `.env.local` у `.gitignore` |
| 1 | **Engine**: усі модулі §4 + тести | `pnpm test` зелений; golden-тести відтворюють `plan_checks.py`; звіт Роману з прикладом розрахунку реального циклу людською мовою |
| 2 | **Схема + seed**: міграції §3, RLS, тести RLS, імпорт продуктів/упаковок, шаблон А/Б | дані видно в Supabase; тест «чужий користувач не бачить household» зелений; звіт про продукти з 4/9/4-розбіжностями |
| 3 | **Auth + household**: Google + magic link, автостворення profile, household, інвайт | Роман і дружина входять, обоє бачать один household; об'єднання акаунтів з однаковим email перевірено |
| 4 | **Продукти і рецепти**: екрани 4–5 | рецепт створюється, КБЖВ рахується наживо; пошук знаходить за синонімом |
| 5 | **Планування** ← MVP: екрани 6–8 | один реальний цикл А/Б повністю зроблено в застосунку; цифри збігаються з розрахунком у чаті (±1 ккал на порцію) |
| 6 | **PWA + онбординг** | встановлюється на iPhone; список покупок відкривається офлайн; новий користувач отримує перший план за одну сесію |

---

## 8. Відкриті питання (вирішувати на відповідному етапі)
- Етап 2: формат експорту рецептів з Notion (через Notion MCP у чаті → JSON у `supabase/seed/`).
- Етап 3: назва застосунку і домен (поки `*.pages.dev`).
- Етап 5: як показувати конфлікт упаковки (модалка vs інлайн-картка) — за дизайном Романа.
- Етап 6: набір стартових рецептів для нових користувачів.
