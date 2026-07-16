#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Одноразовый импорт истории из Excel (лист data) в data/results.csv.

  python scripts/import_from_xlsx.py --xlsx "c:/Users/user/Downloads/рейтинг_ТЗ.xlsx"

После импорта источником правды становится data/results.csv:
новые строки добавляет scripts/update_from_dc.py (или руками для ивентов не на DC).
"""
from __future__ import annotations

import argparse
import csv
import os
import sys

import openpyxl

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_CSV = os.path.join(HERE, "..", "data", "results.csv")

# Итоговая схема CSV (см. README)
FIELDS = [
    "date", "city", "event", "nomination", "type", "subtype", "wsdc",
    "division", "role", "points", "strictly", "proam", "switch", "tdd",
    "final", "place", "participants", "strictly_partner",
    "source", "dc_event_id", "dc_contest_id",
]

# колонки листа data -> поля CSV
SHEET_COLS = {
    "дата": "date",
    "локация": "city",
    "название": "event",
    "номинация": "nomination",
    "тип": "type",
    "подтип": "subtype",
    "wsdc": "wsdc",
    "дивизион": "division",
    "роль": "role",
    "пойнты": "points",
    "strictly": "strictly",
    "ProAm": "proam",
    "switch": "switch",
    "ТДД": "tdd",
    "финал": "final",
    "место": "place",
    "участники": "participants",
    "стриктли партнерша": "strictly_partner",
}

FLAG_FIELDS = {"wsdc", "strictly", "proam", "switch", "tdd", "final"}


def norm_flag(v) -> str:
    s = str(v or "").strip().lower()
    return "1" if s in ("да", "1", "true", "yes") else ""


def norm_num(v) -> str:
    if v is None or str(v).strip() == "":
        return ""
    f = float(v)
    return str(int(f)) if f == int(f) else str(f)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--xlsx", required=True)
    ap.add_argument("--sheet", default="data")
    args = ap.parse_args()

    wb = openpyxl.load_workbook(args.xlsx, data_only=True)
    ws = wb[args.sheet]

    header = [str(c.value or "").strip() for c in ws[1]]
    col_idx = {}
    for i, name in enumerate(header):
        if name in SHEET_COLS:
            col_idx[SHEET_COLS[name]] = i

    missing = [k for k in ("date", "event", "nomination") if k not in col_idx]
    if missing:
        print(f"Не найдены колонки: {missing}", file=sys.stderr)
        return 1

    rows = []
    for r in ws.iter_rows(min_row=2, values_only=True):
        raw = {f: (r[i] if i < len(r) else None) for f, i in col_idx.items()}
        if raw.get("date") is None or str(raw.get("nomination") or "").strip() == "":
            continue
        row = {f: "" for f in FIELDS}
        for f, v in raw.items():
            if f == "date":
                row[f] = str(v)[:10]
            elif f in FLAG_FIELDS:
                row[f] = norm_flag(v)
            elif f in ("points", "place", "participants"):
                row[f] = norm_num(v)
            else:
                row[f] = str(v or "").strip()
        row["source"] = "xlsx"
        rows.append(row)

    rows.sort(key=lambda x: x["date"])
    os.makedirs(os.path.dirname(OUT_CSV), exist_ok=True)
    with open(OUT_CSV, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    print(f"OK: {len(rows)} строк -> {os.path.normpath(OUT_CSV)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
