#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Подтягивает мои пойнты из реестра WSDC (points.worldsdc.com) и проставляет
их в колонку points соответствующих строк data/results.csv.

Матчинг: месяц ивента + дивизион + роль (в реестре дата — только месяц).
Пойнты ставятся на строку J&J WSDC этого ивента.

  python scripts/refresh_points.py
"""
from __future__ import annotations

import csv
import os
import sys
from datetime import datetime

import requests
from bs4 import BeautifulSoup

MY_WSDC_ID = 22562

HERE = os.path.dirname(os.path.abspath(__file__))
CSV_PATH = os.path.join(HERE, "..", "data", "results.csv")

LOOKUP_URL = "https://points.worldsdc.com/lookup2020/"
FIND_URL = "https://points.worldsdc.com/lookup2020/find"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) my-results/refresh_points",
    "Accept": "application/json, text/html",
}

ROLE_MAP = {"leader": "L", "follower": "F"}


def fetch_registry() -> list[dict]:
    """[{month: 'YYYY-MM', division, role, points, event_name}, ...]"""
    session = requests.Session()
    r = session.get(LOOKUP_URL, headers=HEADERS, timeout=45)
    r.raise_for_status()
    token_input = BeautifulSoup(r.text, "html.parser").find("input", {"name": "_token"})
    if not token_input or not token_input.get("value"):
        raise RuntimeError("CSRF _token не найден на странице lookup2020")

    r = session.post(FIND_URL, data={"_token": token_input["value"], "num": MY_WSDC_ID},
                     headers=HEADERS, timeout=45)
    r.raise_for_status()
    data = r.json()

    entries = []
    for role_key, role in ROLE_MAP.items():
        block = data.get(role_key) or {}
        if block.get("type") != "dancer":
            continue
        placements = block.get("placements") or {}
        if not isinstance(placements, dict):
            continue
        for divisions in placements.values():
            if not isinstance(divisions, dict):
                continue
            for div_data in divisions.values():
                if not isinstance(div_data, dict):
                    continue
                division = ((div_data.get("division") or {}).get("name") or "").strip()
                for comp in div_data.get("competitions") or []:
                    ev = comp.get("event") or {}
                    month = ""
                    raw_date = (ev.get("date") or "").strip()
                    for fmt in ("%B %Y", "%b %Y"):
                        try:
                            month = datetime.strptime(raw_date, fmt).strftime("%Y-%m")
                            break
                        except ValueError:
                            pass
                    pts = comp.get("points")
                    if month and pts:
                        entries.append({
                            "month": month, "division": division, "role": role,
                            "points": int(pts), "event_name": ev.get("name") or "",
                        })
    return entries


def main() -> int:
    entries = fetch_registry()
    if not entries:
        print("Реестр WSDC не вернул начислений.", file=sys.stderr)
        return 1
    print(f"Начислений в реестре WSDC: {len(entries)}")

    with open(CSV_PATH, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        fields = reader.fieldnames
        rows = list(reader)

    updated = 0
    unmatched = []
    for e in entries:
        candidates = [
            r for r in rows
            if r["date"][:7] == e["month"]
            and (r.get("division") or "").strip() == e["division"]
            and (r.get("role") or "L") == e["role"]
            and r.get("wsdc")
        ]
        if not candidates:
            unmatched.append(e)
            continue
        target = candidates[0]
        new_val = str(e["points"])
        if (target.get("points") or "").strip() != new_val:
            target["points"] = new_val
            updated += 1
            print(f"  {target['date']} {target['event']} · {target['nomination']}: points={new_val}")

    with open(CSV_PATH, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)

    print(f"Обновлено строк: {updated}")
    for e in unmatched:
        print(f"  [не сматчилось] {e['month']} {e['event_name']} ({e['division']}, {e['role']}): "
              f"{e['points']} pts — добавь строку ивента в CSV", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
