#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Сборка данных дашборда: data/results.csv -> data.js (window.DASH).

  python build.py

Все агрегаты (сводка, полугодия, типы, места/доли, пойнты, география,
партнёрши) считаются здесь; index.html только рисует.
"""
from __future__ import annotations

import csv
import json
import os
from collections import defaultdict
from datetime import date, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
CSV_PATH = os.path.join(HERE, "data", "results.csv")
OUT_PATH = os.path.join(HERE, "data.js")

DIVISION_ORDER = ["Newcomer", "Novice", "Intermediate", "Advanced", "All-Stars"]
TYPE_ORDER = ["J&J WSDC", "J&J прочее", "Strictly", "J&J Sophisticated", "FUN", "ТДД"]


def sprint_of(d: date) -> str:
    return f"{d.year}-{1 if d.month <= 6 else 2}"


def fnum(s: str):
    s = (s or "").strip()
    if not s:
        return None
    return float(s)


def load_rows():
    rows = []
    with open(CSV_PATH, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            if not (r.get("date") or "").strip():
                continue
            d = datetime.strptime(r["date"].strip(), "%Y-%m-%d").date()
            place = fnum(r.get("place"))
            parts = fnum(r.get("participants"))
            share = round(place / parts, 4) if place and parts else None
            rows.append({
                "date": d.isoformat(),
                "sprint": sprint_of(d),
                "year": d.year,
                "city": (r.get("city") or "").strip(),
                "event": (r.get("event") or "").strip(),
                "nomination": (r.get("nomination") or "").strip(),
                "type": (r.get("type") or "").strip() or "прочее",
                "subtype": (r.get("subtype") or "").strip(),
                "wsdc": bool((r.get("wsdc") or "").strip()),
                "division": (r.get("division") or "").strip(),
                "role": (r.get("role") or "").strip() or "L",
                "points": fnum(r.get("points")),
                "final": bool((r.get("final") or "").strip()),
                "place": place,
                "participants": parts,
                "share": share,
                "partner": (r.get("strictly_partner") or "").strip(),
                "strictly": bool((r.get("strictly") or "").strip()),
            })
    rows.sort(key=lambda x: (x["date"], x["event"], x["nomination"]))
    return rows


def build(rows):
    sprints = sorted({r["sprint"] for r in rows})
    events_by_key = {}  # (event, sprint) -> визит на ивент
    for r in rows:
        key = (r["event"], r["date"][:7], r["city"])
        events_by_key.setdefault(key, {"event": r["event"], "city": r["city"],
                                       "date": r["date"], "sprint": r["sprint"],
                                       "noms": 0, "finals": 0})
        ev = events_by_key[key]
        ev["noms"] += 1
        ev["finals"] += 1 if r["final"] else 0
        ev["date"] = min(ev["date"], r["date"])
    events = sorted(events_by_key.values(), key=lambda e: e["date"])

    scored = [r for r in rows if r["share"] is not None]
    finals = [r for r in rows if r["final"]]

    # ── Сводка ────────────────────────────────────────────────────────────
    points_by_div = defaultdict(float)
    for r in rows:
        if r["points"]:
            points_by_div[r["division"]] += r["points"]

    cur_division = "—"
    for r in reversed(rows):
        if r["wsdc"] and r["role"] == "L":
            cur_division = r["division"]
            break

    summary = {
        "events": len(events),
        "cities": len({e["city"] for e in events if e["city"]}),
        "nominations": len(rows),
        "finals": len(finals),
        "finalsShare": round(len(finals) / len(rows), 3) if rows else 0,
        "wins": sum(1 for r in rows if r["place"] == 1),
        "avgShare": round(sum(r["share"] for r in scored) / len(scored), 3) if scored else None,
        "pointsByDivision": {d: int(v) for d, v in points_by_div.items()},
        "currentDivision": cur_division,
        "firstDate": rows[0]["date"] if rows else None,
        "lastDate": rows[-1]["date"] if rows else None,
    }

    # ── Динамика по полугодиям ────────────────────────────────────────────
    by_sprint = []
    for s in sprints:
        rs = [r for r in rows if r["sprint"] == s]
        sc = [r for r in rs if r["share"] is not None]
        ev_cnt = len({(e["event"], e["date"][:7]) for e in events if e["sprint"] == s})
        fin = [r for r in rs if r["final"]]
        by_sprint.append({
            "sprint": s,
            "events": ev_cnt,
            "nominations": len(rs),
            "finals": len(fin),
            "finalsShare": round(len(fin) / len(rs), 3) if rs else None,
            "avgPlace": round(sum(r["place"] for r in rs if r["place"]) /
                              max(1, sum(1 for r in rs if r["place"])), 2),
            "avgShare": round(sum(r["share"] for r in sc) / len(sc), 3) if sc else None,
            "points": int(sum(r["points"] or 0 for r in rs)),
        })

    # ── Типы номинаций по полугодиям ──────────────────────────────────────
    types = [t for t in TYPE_ORDER if any(r["type"] == t for r in rows)]
    types += sorted({r["type"] for r in rows} - set(types))
    types_by_sprint = {
        t: [sum(1 for r in rows if r["sprint"] == s and r["type"] == t) for s in sprints]
        for t in types
    }
    finals_by_type = {}
    for t in types:
        rs = [r for r in rows if r["type"] == t]
        fin = sum(1 for r in rs if r["final"])
        finals_by_type[t] = {"total": len(rs), "finals": fin,
                             "share": round(fin / len(rs), 3) if rs else None}

    # ── Дивизионы по полугодиям (в скольких номинациях каждого дивизиона) ─
    divisions = [d for d in DIVISION_ORDER if any(r["division"] == d for r in rows)]
    div_by_sprint = {
        d: [sum(1 for r in rows if r["sprint"] == s and r["division"] == d) for s in sprints]
        for d in divisions
    }

    # ── Результаты: точки для скаттера ────────────────────────────────────
    results_points = [{
        "date": r["date"], "share": r["share"], "place": r["place"],
        "participants": r["participants"], "type": r["type"],
        "event": r["event"], "nomination": r["nomination"],
        "final": r["final"], "division": r["division"], "role": r["role"],
    } for r in scored]

    # ── Пойнты WSDC: накопительно по дивизионам ───────────────────────────
    points_series = defaultdict(list)
    cum = defaultdict(float)
    for r in rows:
        if r["points"]:
            cum[r["division"]] += r["points"]
            points_series[r["division"]].append({
                "date": r["date"], "event": r["event"],
                "points": int(r["points"]), "cum": int(cum[r["division"]]),
            })

    # ── География ─────────────────────────────────────────────────────────
    geo = defaultdict(lambda: {"visits": 0, "events": defaultdict(int)})
    for e in events:
        c = e["city"] or "?"
        geo[c]["visits"] += 1
        geo[c]["events"][e["event"]] += 1
    geography = sorted(
        [{"city": c, "visits": g["visits"], "events": dict(g["events"])}
         for c, g in geo.items()],
        key=lambda x: -x["visits"])

    # ── Партнёрши Strictly ────────────────────────────────────────────────
    pt = defaultdict(list)
    for r in rows:
        if r["partner"]:
            pt[r["partner"]].append(r)
    partners = []
    for name, rs in pt.items():
        sc = [r for r in rs if r["share"] is not None]
        partners.append({
            "name": name,
            "count": len(rs),
            "finals": sum(1 for r in rs if r["final"]),
            "bestPlace": min((r["place"] for r in rs if r["place"]), default=None),
            "avgShare": round(sum(r["share"] for r in sc) / len(sc), 3) if sc else None,
            "items": [{"date": r["date"], "event": r["event"],
                       "nomination": r["nomination"], "place": r["place"],
                       "participants": r["participants"], "final": r["final"]} for r in rs],
        })
    partners.sort(key=lambda p: (-p["count"], p["avgShare"] if p["avgShare"] is not None else 1))

    return {
        "generated": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "sprints": sprints,
        "summary": summary,
        "bySprint": by_sprint,
        "types": types,
        "typesBySprint": types_by_sprint,
        "finalsByType": finals_by_type,
        "divisions": divisions,
        "divBySprint": div_by_sprint,
        "results": results_points,
        "pointsSeries": {d: v for d, v in points_series.items()},
        "geography": geography,
        "partners": partners,
        "events": events,
        "rows": rows,
    }


def main():
    rows = load_rows()
    dash = build(rows)
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        f.write("window.DASH = ")
        json.dump(dash, f, ensure_ascii=False)
        f.write(";\n")
    print(f"OK: {len(rows)} строк, {dash['summary']['events']} ивентов -> data.js")


if __name__ == "__main__":
    main()
