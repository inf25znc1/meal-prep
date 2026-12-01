#!/usr/bin/env python3
"""plan-checks — детерміновані перевірки для Meal Prep проєкту.

  intake     що ще треба спитати перед плануванням (cycle.json)
  packaging  zero-waste перевірка упаковок для А+Б разом (plan.json)
  validate   ккал/білок, арифметика порцій, макроси проти calorie-db, правила раціону

Усі шляхи до довідників беруться з meal-prep-planner/references (джерело істини).
Пороги й списки слів — у ../references/rules.json.
Код виходу: 0 — без ❌, 1 — є ❌, 2 — помилка вхідних даних.
"""
import argparse
import json
import math
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
RULES = json.loads((HERE.parent / "references" / "rules.json").read_text(encoding="utf-8"))
REF_CANDIDATES = [
    os.environ.get("MEALPREP_REFS", ""),
    "/mnt/skills/plugins/meal-prep-planner/references",
    "/mnt/skills/user/meal-prep-planner/references",
]


# ───────────────────────── загальні утиліти ─────────────────────────

def die(msg):
    print(f"Помилка: {msg}", file=sys.stderr)
    sys.exit(2)


def refs_dir(arg):
    for c in ([arg] if arg else []) + REF_CANDIDATES:
        if c and Path(c).is_dir():
            return Path(c)
    die("не знайдено references/ планера. Вкажи --refs <шлях> або MEALPREP_REFS.")


def load_json(path, what):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        die(f"{what}: файл {path} не знайдено")
    except json.JSONDecodeError as e:
        die(f"{what}: некоректний JSON ({e})")


def fmt(x, nd=1):
    s = f"{x:.{nd}f}".rstrip("0").rstrip(".") if nd else f"{x:.0f}"
    return s.replace(".", ",")


def stems(s):
    return {w[:5] for w in re.findall(r"[^\W\d_]{3,}", s.lower())}


def word_start(key, text):
    return re.search(r"(?<!\w)" + re.escape(key), text.lower()) is not None


def norm_name(s):
    return re.sub(r"\W+", " ", s.lower()).strip()


def parse_amount(s):
    """'800 г' / '1,5 кг' / '3 шт' → (значення, одиниця) або None."""
    if not isinstance(s, str):
        return None
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(кг|г|мл|л|шт)(?!\w)", s.lower())
    if not m:
        return None
    return float(m.group(1).replace(",", ".")), m.group(2)


def to_grams(s, row=None):
    a = parse_amount(s)
    if not a:
        return None
    v, u = a
    if u == "г" or u == "мл":
        return v
    if u in ("кг", "л"):
        return v * 1000
    if u == "шт":
        return v * row["piece_g"] if row and row.get("piece_g") else None
    return None


# ───────────────────────── довідники ─────────────────────────

def split_row(line):
    return [x.strip() for x in line.strip().strip("|").split("|")]


def load_db(refs):
    rows = []
    for line in (refs / "calorie-db.md").read_text(encoding="utf-8").splitlines():
        if not line.startswith("|"):
            continue
        c = split_row(line)
        if len(c) < 5 or not re.fullmatch(r"\d+(?:[.,]\d+)?", c[1]):
            continue

        def num(x):
            return float(re.sub(r"[^\d.]", "", x.replace(",", ".")) or 0)

        pm = re.search(r"1\s*шт\s*≈\s*(\d+)\s*г", c[0])
        rows.append({
            "name": c[0], "kcal": float(c[1].replace(",", ".")),
            "p": num(c[2]), "f": num(c[3]), "c": num(c[4]),
            "piece_g": int(pm.group(1)) if pm else None, "stems": stems(c[0]),
        })
    return rows


def match_db(name, rows):
    for key, target in RULES["db_aliases"].items():
        if word_start(key, name):
            for r in rows:
                if target.lower() in r["name"].lower():
                    return r
    st = stems(name)
    if not st:
        return None
    cands = [r for r in rows if st <= r["stems"]]
    return min(cands, key=lambda r: len(r["name"])) if cands else None


def load_packages(refs):
    pk, cat = [], ""
    for line in (refs / "package-sizes.md").read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            cat = line[3:].strip()
            continue
        if not line.startswith("|"):
            continue
        c = split_row(line)
        if len(c) < 2:
            continue
        m = re.search(r"(~?)\s*(\d+(?:[.,]\d+)?)\s*(кг|г)(?!\w)", c[1])
        if not m:
            continue
        size = float(m.group(2).replace(",", ".")) * (1000 if m.group(3) == "кг" else 1)
        strict = "ясо" in cat or any(re.search(p, c[0].lower()) for p in RULES["strict_package_patterns"])
        pk.append({"name": c[0], "size": size, "approx": bool(m.group(1)), "strict": strict, "stems": stems(c[0])})
    return pk


def match_pkg(name, pk):
    """→ (пакування | None, неоднозначні кандидати | None)."""
    for key, target in RULES["pkg_aliases"].items():
        if word_start(key, name):
            for p in pk:
                if target.lower() in p["name"].lower():
                    return p, None
    st = stems(name)
    if not st:
        return None, None
    cands = [p for p in pk if st <= p["stems"]]
    if not cands:
        return None, None
    if len({p["size"] for p in cands}) > 1:
        return None, cands
    return min(cands, key=lambda p: len(p["name"])), None


# ───────────────────────── plan.json → записи ─────────────────────────

def servings(plan, S, meal):
    d = plan["sets"][S].get("days") or (4 if S == "A" else 3)
    sv = meal.get("servings") or {}
    return sv.get("roman", d), sv.get("wife", d)


def ing_portions(ing, sr, sw):
    """Скільки порцій (на людину) покриває рядок total."""
    tag = ing.get("person_tag")
    return sr if tag == "r" else sw if tag == "d" else sr + sw


def records(plan):
    """Плоский потік інгредієнтів із plan{} або з чернетки {"items": [...]}."""
    if "items" in plan:
        days = plan.get("days", {"A": 4, "B": 3})
        for it in plan["items"]:
            S = it.get("set", "A")
            yield {"set": S, "meal": it.get("dish", "?"), "name": it["name"],
                   "grams": it.get("grams"), "np": it.get("portions", 2 * days.get(S, 4))}
        return
    if "sets" not in plan:
        die("у plan.json немає ні 'sets', ні 'items'")
    for S, st in plan["sets"].items():
        for m in st.get("meals", []):
            sr, sw = servings(plan, S, m)
            for comp in m.get("components", []):
                for ing in comp.get("ingredients", []):
                    if ing.get("is_fresh"):
                        continue
                    yield {"set": S, "meal": m.get("name", "?"), "name": ing["name"],
                           "grams": to_grams(ing.get("total")), "np": max(ing_portions(ing, sr, sw), 1)}


# ───────────────────────── packaging ─────────────────────────

def cmd_packaging(a):
    refs = refs_dir(a.refs)
    pk = load_packages(refs)
    plan = load_json(a.plan, "plan")
    agg, ambiguous, nopkg = {}, {}, set()
    for r in records(plan):
        if r["grams"] is None:
            continue
        p, amb = match_pkg(r["name"], pk)
        if amb:
            ambiguous.setdefault(r["name"], sorted({f'{c["name"]} {fmt(c["size"], 0)} г' for c in amb}))
            continue
        if not p:
            nopkg.add(r["name"])
            continue
        g = agg.setdefault(p["name"], {"pkg": p, "total": 0.0, "parts": []})
        g["total"] += r["grams"]
        g["parts"].append(r)

    out, bad = [], 0
    for g in sorted(agg.values(), key=lambda x: (not x["pkg"]["strict"], x["pkg"]["name"])):
        p, T = g["pkg"], g["total"]
        P = p["size"]
        tol = max(a.tol, 0.05 * P) if p["approx"] else a.tol
        n = int(T // P)
        rem = T - n * P
        short = p["name"].split(" Супер")[0]
        short = short if len(short) <= 40 else short[:38].rstrip() + "…"
        if rem <= tol or (P - rem) <= tol:
            packs = max(1, round(T / P))
            out.append(f"✅ {short}: {fmt(T, 0)} г = {packs}×{fmt(P, 0)} г")
            continue
        sev = "❌" if p["strict"] else "⚠️"
        bad += p["strict"]
        up, down = P - rem, rem
        line = f"{sev} {short}: {fmt(T, 0)} г при пачці {fmt(P, 0)} г ({fmt(T / P)} пач.)"
        opts = [f"↑ +{fmt(up, 0)} г → {fmt(T + up, 0)} г ({n + 1} пач.)"]
        if n >= 1:
            opts.append(f"↓ −{fmt(down, 0)} г → {fmt(T - down, 0)} г ({n} пач.)")
        out.append(line + "\n   " + " · ".join(opts))
        per = {}
        for part in g["parts"]:
            key = (part["meal"], part["set"])
            d = per.setdefault(key, [0.0, 0])
            d[0] += part["grams"]
            d[1] += part["np"]
        out.append("   на 1 порцію, якщо міняти лише в одній страві:")
        for (meal, S), (grams, np_) in sorted(per.items(), key=lambda kv: -kv[1][0])[:3]:
            dn = f"−{fmt(down / np_)}" if n >= 1 else "—"
            out.append(f"   • {meal} ({S}, {np_} порц.): +{fmt(up / np_)} / {dn} г")
    print("Упаковки (А+Б разом):")
    print("\n".join(out) if out else "— немає інгредієнтів із правилами упаковок")
    if ambiguous:
        print("ℹ️ Неоднозначна упаковка (уточни бренд): " + "; ".join(f"{k} → {', '.join(v)}" for k, v in ambiguous.items()))
    if nopkg and a.verbose:
        print("ℹ️ Без правила упаковки: " + ", ".join(sorted(nopkg)))
    elif nopkg:
        print(f"ℹ️ Без правила упаковки: {len(nopkg)} поз. (--verbose, щоб побачити)")
    if bad:
        print("→ Не виправляй мовчки: покажи Роману варіанти й чекай рішення.")
    sys.exit(1 if bad else 0)


# ───────────────────────── intake ─────────────────────────

def cmd_intake(a):
    cyc = load_json(a.cycle, "cycle") if Path(a.cycle).exists() else {}
    cfg = RULES["intake"]
    q = []
    days = cyc.get("days") or {}
    if not days.get("A") or not days.get("B"):
        q.append("Скільки днів у наборі А і в Б цього циклу? (типово 4+3)")
    if cyc.get("carryover") is None:
        q.append("Чи є залишки страв з попереднього циклу (які саме й скільки порцій)?")
    if cyc.get("unavailable") is None:
        q.append("Чи є продукти, яких немає в наявності (фарш, стегно тощо)?")
    for d in cyc.get("dishes", []):
        name, low = d.get("name", ""), d.get("name", "").lower()
        tag = f"{d.get('set', '?')} · {d.get('type', '?')} · {name}"
        if any(k in low for k in cfg["filler_keywords"]) and not d.get("filler"):
            q.append(f"Філер для «{tag}» (яблуко / ягоди / банан / інше)?")
        fixed = any(k in low for k in cfg["fixed_dish_keywords"])
        has_garnish = any(k in low for k in cfg["garnish_present_words"])
        needs = any(k in low for k in cfg["garnish_needed_keywords"])
        if needs and not fixed and not has_garnish and "garnish" not in d:
            q.append(f"Який гарнір до «{tag}»? (макарони / гречка / булгур / запечені овочі / кіноа / рис / картопля / полента / без)")
        if re.search(cfg["veg_mix_trigger"], low) and not d.get("veg_mix"):
            q.append(f"Які овочі й у яких пропорціях у «{tag}»? (рахую суму сирих ваг)")
    if not cyc.get("dishes"):
        q.append("Які страви на цей цикл (сніданок / обід / вечеря для А і Б)?")
    if not q:
        print("✅ Вхідні повні — можна рахувати.")
        return
    print("Перед розрахунком уточни одним повідомленням:")
    for i, t in enumerate(q, 1):
        print(f"{i}. {t}")


# ───────────────────────── validate ─────────────────────────

def cmd_validate(a):
    refs = refs_dir(a.refs)
    db = load_db(refs)
    plan = load_json(a.plan, "plan")
    cyc = load_json(a.cycle, "cycle") if a.cycle else {}
    if "sets" not in plan:
        die("validate працює з plan{} (потрібен ключ 'sets')")
    T = RULES["targets"]
    issues, summary, nodb = [], [], {}

    def add(sev, where, msg):
        issues.append((sev, where, msg))

    forb_hard = [re.compile(p, re.I) for p in RULES["forbidden_hard"]]
    forb_soft = [re.compile(p, re.I) for p in RULES["forbidden_soft"]]
    ign_macros = re.compile(RULES["ignore_in_macros"], re.I)
    ign_count = re.compile(RULES["ignore_in_count"], re.I)
    oats_re = re.compile(RULES["oats_pattern"], re.I)

    for S, st in plan["sets"].items():
        meals = st.get("meals", [])
        types = [m.get("type") for m in meals]
        for t in sorted({t for t in types if t not in RULES["meal_types"]}):
            add("❌", S, f"прийом «{t}» не передбачений: 3 прийоми, без перекусів")
        for t in sorted({t for t in types if types.count(t) > 1}):
            add("❌", S, f"двічі «{t}» в одному дні")

        sums = {w: {"kcal": 0.0, "protein": 0.0} for w in ("roman", "wife")}
        skipped = set()
        for m in meals:
            sr, sw = servings(plan, S, m)
            where = f"{S} · {m.get('type', '?')} · {m.get('name', '?')}"
            for who, srv in (("roman", sr), ("wife", sw)):
                if srv == 0:
                    skipped.add(who)
                    continue
                mac = (m.get("macros") or {}).get(who)
                if not mac:
                    add("❌", where, f"немає macros.{who}")
                    continue
                sums[who]["kcal"] += mac.get("kcal", 0)
                sums[who]["protein"] += mac.get("protein", 0)
            rng = RULES["meal_ranges"].get(m.get("type"))
            k = ((m.get("macros") or {}).get("roman") or {}).get("kcal")
            if rng and k is not None and not rng[0] <= k <= rng[1]:
                add("⚠️", where, f"{fmt(k, 0)} ккал поза орієнтиром {rng[0]}–{rng[1]}")

            # —— інгредієнти
            is_oats = bool(oats_re.search(m.get("name", "")))
            names, per_who = set(), {"roman": [0.0, 0.0, 0], "wife": [0.0, 0.0, 0]}  # kcal, protein, unmatched
            tags = set()
            for comp in m.get("components", []):
                is_salad = "салат" in comp.get("name", "").lower()
                for ing in comp.get("ingredients", []):
                    nm = ing.get("name", "")
                    if not ign_count.search(nm.lower()):
                        names.add(norm_name(nm))
                    tag = ing.get("person_tag")
                    if tag:
                        tags.add((tag, nm))
                    if is_salad and not ing.get("is_fresh"):
                        add("⚠️", where, f"салат «{nm}» має бути свіжим щодня (is_fresh), а не в batch")
                    pr, pw = ing.get("roman_portion"), ing.get("wife_portion")
                    row = match_db(nm, db)
                    gr, gw = to_grams(pr, row), to_grams(pw, row)

                    if tag is None and m.get("shared", True) and gr is not None and gw is not None and abs(gr - gw) > 1 and not is_oats:
                        add("❌", where, f"«{nm}»: порції різні ({pr} vs {pw}) — мають бути однакові")

                    if not ing.get("is_fresh") and ing.get("total"):
                        tot = to_grams(ing["total"], row)
                        exp = None
                        if tag == "r" and gr is not None:
                            exp = gr * sr
                        elif tag == "d" and gw is not None:
                            exp = gw * sw
                        elif tag is None and gr is not None and gw is not None:
                            exp = gr * sr + gw * sw
                        if tot is not None and exp is not None and abs(tot - exp) > max(2, 0.015 * exp):
                            add("❌", where, f"«{nm}»: total {fmt(tot, 0)} г ≠ {fmt(exp, 0)} г (порції×{sr}+{sw})")

                    for who, g, tg in (("roman", gr, "d"), ("wife", gw, "r")):
                        if tag == tg:
                            continue
                        if g is None:
                            if pr is None and pw is None:
                                continue
                            per_who[who][2] += 1
                            continue
                        if row:
                            per_who[who][0] += g * row["kcal"] / 100
                            per_who[who][1] += g * row["p"] / 100
                        elif not ign_macros.search(nm.lower()):
                            per_who[who][2] += 1
                            nodb.setdefault(nm, set()).add(where)
            if len(names) > RULES["max_ingredients_per_dish"]:
                add("⚠️", where, f"{len(names)} інгредієнтів (ліміт {RULES['max_ingredients_per_dish']})")

            # —— макроси проти calorie-db
            for who, srv in (("roman", sr), ("wife", sw)):
                mac = (m.get("macros") or {}).get(who)
                if srv == 0 or not mac or per_who[who][2]:
                    continue
                mt = RULES["macro_tol"]
                dk = per_who[who][0] - mac.get("kcal", 0)
                lim = max(mt["kcal_abs"], mt["kcal_pct"] / 100 * mac.get("kcal", 0))
                hard = max(mt["kcal_hard_abs"], mt["kcal_hard_pct"] / 100 * mac.get("kcal", 0))
                if abs(dk) > lim:
                    add("❌" if abs(dk) > hard else "⚠️", where,
                        f"{who}: ккал за calorie-db {fmt(per_who[who][0], 0)} vs у плані {fmt(mac.get('kcal', 0), 0)} ({'+' if dk > 0 else ''}{fmt(dk, 0)})")
                dp = per_who[who][1] - mac.get("protein", 0)
                if abs(dp) > max(mt["protein_abs"], mt["protein_pct"] / 100 * mac.get("protein", 0)):
                    add("⚠️", where, f"{who}: білок за calorie-db {fmt(per_who[who][1], 0)} vs у плані {fmt(mac.get('protein', 0), 0)}")

            # —— правила раціону
            blob = [m.get("name", "")] + [i.get("name", "") for c in m.get("components", []) for i in c.get("ingredients", [])]
            for pat in forb_hard:
                hit = next((b for b in blob if pat.search(b)), None)
                if hit:
                    add("❌", where, f"виключено з раціону: «{hit}»")
            for pat in forb_soft:
                hit = next((b for b in blob if pat.search(b)), None)
                if hit:
                    add("⚠️", where, f"риба/морепродукти: «{hit}» — лише за явним бажанням")
            low = " ".join(blob).lower()
            if re.search(r"сир кисломолочн", low) and not re.search(r"йогурт|кефір", low) and not re.search(RULES["cooked_dairy_markers"], low):
                add("⚠️", where, "кисломолочний сир окремим прийомом — додай йогурт")
            if is_oats:
                if not any(t == "r" and re.search(RULES["oats_milk_roman"], n.lower()) for t, n in tags):
                    add("⚠️", where, "oats: немає окремого коров'ячого молока для Романа (person_tag r)")
                if not any(t == "d" and re.search(RULES["oats_milk_wife"], n.lower()) for t, n in tags):
                    add("⚠️", where, "oats: немає рослинного молока для дружини (person_tag d)")
            elif tags:
                add("⚠️", where, "person_tag поза oats: " + ", ".join(sorted(n for _, n in tags)))
            if cyc.get("recent_dishes"):
                if norm_name(m.get("name", "")) in {norm_name(x) for x in cyc["recent_dishes"]}:
                    add("⚠️", where, "повтор зі страв попереднього циклу")

        # —— добові суми
        parts = []
        for who in ("roman", "wife"):
            label = "Роман" if who == "roman" else "Дружина"
            if who in skipped:
                parts.append(f"{label}: частину прийомів пропущено (servings=0) — не перевіряю")
                continue
            kc, pr = sums[who]["kcal"], sums[who]["protein"]
            dk = kc - T["food_kcal"]
            ik = "✅" if abs(dk) <= T["kcal_tol"] else "⚠️" if abs(dk) <= T["kcal_hard"] else "❌"
            lo, hi = T["protein"]
            ip = "✅" if lo <= pr <= hi else "⚠️" if lo - T["protein_soft_below"] <= pr <= hi + 20 else "❌"
            coffee = f"+{T['coffee_kcal']}={fmt(kc + T['coffee_kcal'], 0)}" if who == "roman" else ""
            parts.append(f"{label} {fmt(kc, 0)}{coffee} ккал {ik} · Б {fmt(pr, 0)} г {ip}")
            if ik != "✅":
                add(ik, S, f"{label}: їжа {fmt(kc, 0)} ккал, ціль {T['food_kcal']}±{T['kcal_tol']} ({'+' if dk > 0 else ''}{fmt(dk, 0)})")
            if ip != "✅":
                add(ip, S, f"{label}: білок {fmt(pr, 0)} г, ціль {lo}–{hi}")
        summary.append(f"Набір {S}: " + " | ".join(parts))

    # —— цикл: нові страви
    if cyc.get("known_dishes"):
        known = [norm_name(x) for x in cyc["known_dishes"]]
        new = []
        for st in plan["sets"].values():
            for m in st.get("meals", []):
                n = norm_name(m.get("name", ""))
                if not any(n == k or n in k or k in n for k in known):
                    new.append(m.get("name", "?"))
        if len(new) > RULES["max_new_dishes_per_cycle"]:
            add("⚠️", "цикл", f"нових страв {len(new)} (ліміт {RULES['max_new_dishes_per_cycle']}): {', '.join(new)}")

    print("\n".join(summary))
    order = {"❌": 0, "⚠️": 1}
    for sev, where, msg in sorted(issues, key=lambda x: order.get(x[0], 2)):
        print(f"{sev} [{where}] {msg}")
    if nodb:
        print("ℹ️ Немає в calorie-db (макроси цих страв не звірені): " + ", ".join(sorted(nodb)))
    e, w = sum(i[0] == "❌" for i in issues), sum(i[0] == "⚠️" for i in issues)
    print(f"Разом: ❌ {e} · ⚠️ {w}" + ("" if e or w else " — усе чисто ✅"))
    print("Вручну: сира молочка для дружини · рис і м'ясо не змішувати до фасування · гарнір не входить у Notion-рецепт")
    sys.exit(1 if e else 0)


# ───────────────────────── CLI ─────────────────────────

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--refs", help="шлях до meal-prep-planner/references")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("intake")
    p.add_argument("--cycle", required=True)
    p.set_defaults(fn=cmd_intake)

    p = sub.add_parser("packaging")
    p.add_argument("--plan", required=True)
    p.add_argument("--tol", type=float, default=5.0, help="допуск у грамах (типово 5)")
    p.add_argument("--verbose", action="store_true")
    p.set_defaults(fn=cmd_packaging)

    p = sub.add_parser("validate")
    p.add_argument("--plan", required=True)
    p.add_argument("--cycle")
    p.set_defaults(fn=cmd_validate)

    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
