#!/usr/bin/env python3
"""Регресійні тести: python3 tests/test_plan_checks.py  (потрібен доступ до references планера)."""
import copy, json, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = str(ROOT / "scripts" / "plan_checks.py")
BASE = json.loads((ROOT / "tests" / "sample_plan.json").read_text(encoding="utf-8"))
fails = 0


def run(args, data=None, name="x.json"):
    with tempfile.TemporaryDirectory() as d:
        full = []
        for a in args:
            if a == "@":
                p = Path(d) / name
                p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
                full.append(str(p))
            else:
                full.append(a)
        r = subprocess.run([sys.executable, SCRIPT] + full, capture_output=True, text=True)
        return r.returncode, r.stdout + r.stderr


def check(label, cond, out=""):
    global fails
    print(("PASS " if cond else "FAIL ") + label)
    if not cond:
        fails += 1
        print("   ↳ " + out.replace("\n", "\n     "))


def ing(plan, S, meal_idx, comp_idx, name):
    for i in plan["sets"][S]["meals"][meal_idx]["components"][comp_idx]["ingredients"]:
        if i["name"] == name:
            return i


# 1. baseline чистий
rc, out = run(["validate", "--plan", "@"], BASE)
check("validate: чистий baseline → exit 0, без ⚠️/❌", rc == 0 and "❌ 0 · ⚠️ 0" in out, out)
rc, out = run(["packaging", "--plan", "@"], BASE)
check("packaging: чистий baseline → exit 0", rc == 0 and "❌" not in out, out)

# 2. зламаний план
b = copy.deepcopy(BASE)
b["sets"]["B"]["meals"].append({"type": "Перекус", "name": "Мигдаль", "macros": {"roman": {"kcal": 170, "protein": 6}, "wife": {"kcal": 170, "protein": 6}}, "components": []})
ing(b, "A", 1, 0, "Курячий фарш")["total"] = "1100 г"                   # арифметика + упаковка
b["sets"]["A"]["meals"][1]["macros"]["roman"]["kcal"] += 80              # макроси ≠ calorie-db
ing(b, "A", 1, 1, "Гречка (суха)")["wife_portion"] = "70 г"              # різні порції
ing(b, "B", 2, 0, "Фарш яловичий")["name"] = "Лосось"                    # риба
ing(b, "A", 1, 2, "Огірки")["is_fresh"] = False                          # салат не свіжий
rc, out = run(["validate", "--plan", "@"], b)
check("validate: зламаний → exit 1", rc == 1, out)
for needle, label in [
    ("«Перекус» не передбачений", "перекус ловиться"),
    ("«Курячий фарш»: total 1100 г ≠", "total ≠ порції×кількість"),
    ("ккал за calorie-db", "макроси проти calorie-db"),
    ("«Гречка (суха)»: порції різні", "різні порції"),
    ("риба/морепродукти: «Лосось»", "риба — ⚠️"),
    ("має бути свіжим щодня", "салат не batch"),
]:
    check("validate: " + label, needle in out, out)
rc, out = run(["packaging", "--plan", "@"], b)
check("packaging: 1604 г фаршу → ❌ з варіантами", rc == 1 and "❌ Курячий фарш" in out and "↑ +" in out and "↓ −" in out, out)

# 3. servings=0 (дружина без сніданку): total мають бути перераховані, перевірка дружини пропускається
s = copy.deepcopy(BASE)
s["sets"]["A"]["meals"][0]["servings"] = {"wife": 0}
rc, out = run(["validate", "--plan", "@"], s)
check("validate: servings=0 + застарілі total → ❌ ловить", rc == 1 and "total" in out and "servings=0" in out, out)
for comp in s["sets"]["A"]["meals"][0]["components"]:
    for i in comp["ingredients"]:
        g = float(i["roman_portion"].split()[0])
        i["total"] = "0 г" if i["person_tag"] == "d" else f"{g * 4:g} г"
rc, out = run(["validate", "--plan", "@"], s)
check("validate: servings=0 + правильні total → без ❌, дружину пропущено", rc == 0 and "servings=0" in out, out)

# 4. цикл: повтор і нові страви
cyc = json.loads((ROOT / "tests" / "sample_cycle.json").read_text(encoding="utf-8"))
with tempfile.TemporaryDirectory() as d:
    cp = Path(d) / "c.json"
    cyc["known_dishes"] = ["Overnight Oats"]
    cp.write_text(json.dumps(cyc, ensure_ascii=False), encoding="utf-8")
    rc, out = run(["validate", "--plan", "@", "--cycle", str(cp)], BASE)
    check("validate: повтор зі страв попереднього циклу", "повтор зі страв" in out, out)
    check("validate: >2 нових страв", "нових страв" in out, out)

# 5. чернетка items для packaging
draft = {"days": {"A": 4, "B": 3}, "items": [
    {"set": "A", "dish": "Мітболи", "name": "Курячий фарш", "grams": 1000},
    {"set": "B", "dish": "Спагеті", "name": "Курячий фарш", "grams": 200}]}
rc, out = run(["packaging", "--plan", "@"], draft)
check("packaging: чернетка items → ❌ для 1200 г фаршу", rc == 1 and "❌ Курячий фарш" in out, out)

# 6. intake
rc, out = run(["intake", "--cycle", str(ROOT / "tests" / "sample_cycle.json")])
check("intake: повний cycle.json → вхідні повні", "Вхідні повні" in out, out)
minimal = {"dishes": [{"set": "A", "type": "Вечеря", "name": "Запечені овочі з курячим стегном"},
                      {"set": "B", "type": "Сніданок", "name": "Сирники"}]}
rc, out = run(["intake", "--cycle", "@"], minimal)
for needle, label in [("Скільки днів", "дні"), ("залишки", "залишки"), ("немає в наявності", "наявність"),
                      ("Філер для «B · Сніданок", "філер сирників"), ("Які овочі", "мікс овочів")]:
    check("intake: питає про " + label, needle in out, out)
check("intake: не питає гарнір до запечених овочів з стегном", "Який гарнір" not in out, out)

print("\n" + ("ВСІ ТЕСТИ ПРОЙДЕНО" if not fails else f"ПРОВАЛЕНО: {fails}"))
sys.exit(1 if fails else 0)
