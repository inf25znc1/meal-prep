# Plan Schema — спільний формат даних між скілами

Цей файл визначає єдиний структурований об'єкт `plan{}`, який:
- **генерує** `meal-prep-planner` після складання меню
- **валідує** `calorie-calculator` перед фіналізацією
- **рендерить** `meal-prep-ui` при побудові віджету

Усі скіли працюють з одним і тим самим об'єктом. Це усуває розбіжності між текстом і UI.

---

## Як це працює на практиці

Claude не "передає файл" між скілами — він тримає `plan{}` у контексті розмови.

**Правило:** Після фіналізації плану в `meal-prep-planner` — Claude виводить `plan{}` у вигляді блоку в чат. Далі `calorie-calculator` і `meal-prep-ui` читають його з контексту, не перераховують з нуля.

```
meal-prep-planner  →  генерує plan{} → виводить у чат як код-блок
calorie-calculator →  читає plan{} з контексту → валідує → повертає warnings[]
meal-prep-ui       →  читає plan{} з контексту → рендерить HTML
```

---

## Структура plan{}

```json
{
  "version": "1.0",
  "generated_at": "розмова N",

  "targets": {
    "roman":  { "kcal": 1720, "kcal_food": 1600, "protein": [100, 150], "fat": 47, "carbs": [150, 170] },
    "wife":   { "kcal": 1600, "kcal_food": 1600, "protein": [100, 150], "fat": 47, "carbs": [150, 170] },
    "shared_meals_kcal": 1600,
    "shared_meals_tolerance": 50,
    "note": "Сніданок+обід+вечеря = ОДНАКОВІ порції для обох (~1600 ккал). Перекусів немає в жодного. Роман додає лише каву (120 ккал) зверху = 1720."
  },

  "sets": {
    "A": {
      "prep_day": "Неділя",
      "days": 4,
      "label": "Пн–Чт",
      "summary": {
        "roman": { "kcal": 0, "protein": 0, "fat": 0, "carbs": 0, "coffee_note": "+120 ккал" },
        "wife":  { "kcal": 0, "protein": 0, "fat": 0, "carbs": 0 }
      },
      "meals": []
    },
    "B": {
      "prep_day": "Четвер",
      "days": 3,
      "label": "Пт–Нд",
      "summary": {
        "roman": { "kcal": 0, "protein": 0, "fat": 0, "carbs": 0, "coffee_note": "+120 ккал" },
        "wife":  { "kcal": 0, "protein": 0, "fat": 0, "carbs": 0 }
      },
      "meals": []
    }
  },

  "shopping": []
}
```

---

## Структура Meal

```json
{
  "type": "Сніданок | Обід | Вечеря",
  "name": "Назва страви",
  "shared": true,

  "macros": {
    "roman": { "kcal": 461, "protein": 18, "fat": 12, "carbs": 72 },
    "wife":  { "kcal": 357, "protein": 14, "fat": 6,  "carbs": 62 }
  },

  "components": [
    {
      "name": "Назва компонента (якщо є соус/гарнір окремо)",
      "ingredients": [],
      "recipe": {},
      "macros": {
        "roman": { "kcal": 0, "protein": 0, "fat": 0, "carbs": 0 },
        "wife":  { "kcal": 0, "protein": 0, "fat": 0, "carbs": 0 }
      }
    }
  ]
}
```

> Якщо страва проста (без окремих соусів/гарнірів) — `components` містить один елемент.
> Якщо страва складна (м'ясо + соус + гарнір) — `components` містить 2–3 елементи з окремими макросами.

---

## Структура Ingredient

```json
{
  "name": "Куряча грудка",
  "person_tag": null,
  "roman_portion": "100 г",
  "wife_portion": "100 г",
  "total": "800 г",
  "is_fresh": false,
  "pkg_note": null
}
```

Поля:
- `person_tag` — `"r"` | `"d"` | `null` (якщо для одного)
- `is_fresh` — `true` якщо не готується (огірки, помідори) → total = `"— (свіжий щодня)"`
- `pkg_note` — `"1 упак. 190 г"` або інша нотатка на упаковку

---

## Структура Recipe

```json
{
  "info_note": "Текст синього блоку (тільки для shared-страв)",
  "steps": [
    "800 г грудки нарізати дрібно → аерогриль 195°C · 12 хв без олії.",
    "320 г перцю + 160 г цибулі → сковорода 5 хв, охолодити."
  ]
}
```

---

## Структура ShopItem

```json
{
  "cat": "М'ясо та білки",
  "name": "Курячий фарш",
  "amount": "960 г",
  "tag": "b",
  "note": "Набір А · обід"
}
```

`tag`: `"r"` = Роман, `"d"` = Дружина, `"b"` = Обидва

---

## Validation — що перевіряє calorie-calculator

При отриманні `plan{}` calorie-calculator перевіряє кожен set:

```
для кожного set (A, B):
  shared_meals = sum(meals where type in [Сніданок, Обід, Вечеря])

  [ ] shared_meals.kcal ≈ targets.shared_meals_kcal  (±50 ккал)  → однаково для обох
  [ ] shared_meals.kcal + 120 ≈ targets.roman.kcal  (±50 ккал)
  [ ] shared_meals.kcal ≈ targets.wife.kcal  (±50 ккал)
  [ ] sum(all_meals.roman.protein) in targets.roman.protein
  [ ] sum(shared_meals.protein) in targets.wife.protein
```

Повертає:

```json
{
  "ok": true,
  "warnings": [
    { "set": "A", "person": "wife", "field": "protein", "actual": 96, "target": "100–150", "delta": -4 }
  ]
}
```

Якщо `warnings` не порожній — виводить їх у чат перед рендером. Роман вирішує чи виправляти.

---

## Правило рендеру

`meal-prep-ui` викликається **тільки** при явному тригері:

| Тригер | Дія |
|---|---|
| "покажи план" / "сформуй UI" / "оновити віджет" | Повний рендер з `plan{}` |
| "збільш гречку до 110 г" | Тільки calorie-calculator, план оновлюється в пам'яті |
| Кінець сесії правок: "все, оновити" | Повний рендер |

**Після точкових змін** — Claude оновлює відповідні значення в `plan{}` у контексті і підтверджує: `"Гречка Романа: 95 г → 110 г. Обід: 603 → 623 ккал. Віджет не оновлюю — скажи 'оновити' коли закінчиш."`, не рендерить заново.
