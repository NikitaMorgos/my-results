#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Подтягивает мои результаты из danceconvention.net и дописывает новые строки
в data/results.csv (дедупликация по dc_contest_id и по дата+ивент+номинация).

Учётные данные DC (аккаунт, под которым регистрировался на ивенты):
  set DC_EMAIL=...
  set DC_PASSWORD=...

Использование:
  python scripts/update_from_dc.py                # все прошедшие мои ивенты
  python scripts/update_from_dc.py --event 301108262   # конкретный ивент
  python scripts/update_from_dc.py --dry-run      # показать, ничего не писать

Что берём из DC: место (rank финала или прелима), число участников
(по прелиму/финалу в моей роли), выход в финал, партнёрша (Strictly),
дата/город ивента. Тип/дивизион/флаги определяются по названию номинации —
проверь новые строки глазами, редкие случаи можно поправить прямо в CSV.
Ивенты, которых нет на DC (Утренник, Первые шаги и т.п.), дописывай в CSV руками.
"""
from __future__ import annotations

import argparse
import csv
import os
import re
import sys
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import requests

BASE = "https://danceconvention.net/eventdirector/rest"
HERE = os.path.dirname(os.path.abspath(__file__))
CSV_PATH = os.path.join(HERE, "..", "data", "results.csv")

FIELDS = [
    "date", "city", "event", "nomination", "type", "subtype", "wsdc",
    "division", "role", "points", "strictly", "proam", "switch", "tdd",
    "final", "place", "participants", "strictly_partner",
    "source", "dc_event_id", "dc_contest_id",
]

# Известные соответствия названий/городов (DC пишет по-английски)
CITY_MAP = {
    "moscow": "Москва",
    "st. petersburg": "Санкт-Петербург",
    "st.petersburg": "Санкт-Петербург",
    "saint petersburg": "Санкт-Петербург",
    "samara": "Самара",
    "ufa": "Уфа",
    "istra": "Истра",
    "peterhof": "Петергоф",
    "helsinki": "Хельсинки",
    "dusseldorf": "Дюссельдорф",
    "düsseldorf": "Дюссельдорф",
    "amsterdam": "Амстердам",
}

# Короткие имена ивентов как в results.csv (по подстроке имени на DC)
EVENT_MAP = [
    ("swing & snow", "Swing & Snow"),
    ("swing&snow", "Swing & Snow"),
    ("westie fest", "Westie Fest"),
    ("sea dance", "SeaDanceFest"),
    ("americano", "Americano"),
    ("wcs nights", "WCS Nights"),
    ("honey", "Honey"),
    ("life is life", "Life is Life"),
    ("shooba", "Shooba Dooba Swing"),
    ("cinema", "Cinema Swing"),
    ("spicy", "Spicy Spring Swing"),
    ("neva swing", "Neva Swing Jam"),
    ("moscow open", "Moscow Open"),
    ("finnfest", "Finnfest"),
    ("d-town", "D-Town"),
    ("neverland", "NeverLand"),
]


def login(session: requests.Session, email: str, password: str) -> None:
    r = session.post(
        f"{BASE}/v2/auth/login",
        data={"email": email, "password": password},
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        timeout=60,
    )
    r.raise_for_status()
    sid = r.json().get("sessionId")
    if not sid:
        raise RuntimeError("login: no sessionId in response")
    session.cookies.set("DCNET_SESSION", sid, domain="danceconvention.net")


def get_json(session: requests.Session, path: str, ok_codes=(200,)) -> Any:
    for attempt in range(4):
        try:
            r = session.get(f"{BASE}{path}", timeout=90)
            if r.status_code in ok_codes:
                return r.json() if r.status_code == 200 else None
            if r.status_code in (401, 403, 404):
                return None
            r.raise_for_status()
        except requests.exceptions.RequestException:
            if attempt == 3:
                raise
            time.sleep(2.0 * (attempt + 1))
    return None


def classify(contest_name: str, is_wsdc: bool) -> Dict[str, str]:
    """Тип/подтип/дивизион/флаги по названию номинации."""
    n = contest_name.lower()
    out = {"type": "", "subtype": "", "division": "", "wsdc": "1" if is_wsdc else "",
           "strictly": "", "proam": "", "switch": "", "tdd": ""}

    if "strictly" in n:
        out["type"] = "Strictly"
        out["strictly"] = "1"
    elif "тдд" in n or "tdd" in n:
        out["type"] = "ТДД"
        out["tdd"] = "1"
    elif "switch" in n or "steal" in n or "double" in n or "blind" in n and "strictly" not in n:
        out["type"] = "FUN"
    elif "sophisticated" in n:
        out["type"] = "J&J Sophisticated"
    elif is_wsdc:
        out["type"] = "J&J WSDC"
    else:
        out["type"] = "J&J прочее"

    if "switch" in n:
        out["subtype"] = "Switch"
        out["switch"] = "1"
    elif "steal" in n:
        out["subtype"] = "Stealing"
    elif "double" in n:
        out["subtype"] = "Double trouble"
    elif "jackpot" in n or "jack pot" in n:
        out["subtype"] = "Jackpot"
    elif "blind" in n:
        out["subtype"] = "Blind"
    if "pro" in n and "am" in n and "proam" in n.replace("-", "").replace(" ", ""):
        out["subtype"] = out["subtype"] or "ProAm"
        out["proam"] = "1"

    for pat, div in [
        (r"newcomer", "Newcomer"), (r"novice|начинающ", "Novice"),
        (r"inter", "Intermediate"), (r"advanced", "Advanced"),
        (r"all[- ]?star", "All-Stars"),
    ]:
        if re.search(pat, n):
            out["division"] = div
            break
    return out


def short_event_name(dc_name: str) -> str:
    low = dc_name.lower()
    for pat, short in EVENT_MAP:
        if pat in low:
            return short
    return dc_name.strip()


def map_city(location: str) -> str:
    low = (location or "").lower()
    for pat, city in CITY_MAP.items():
        if pat in low:
            return city
    return (location or "").split(",")[0].strip()


def load_existing() -> List[Dict[str, str]]:
    if not os.path.exists(CSV_PATH):
        return []
    with open(CSV_PATH, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--event", type=int, action="append",
                    help="ID ивента на DC (можно несколько раз); без флага — все прошедшие мои ивенты")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    email = os.environ.get("DC_EMAIL", "").strip()
    password = os.environ.get("DC_PASSWORD", "").strip()
    if not email or not password:
        print("Задай переменные окружения DC_EMAIL и DC_PASSWORD", file=sys.stderr)
        return 1

    existing = load_existing()
    known_contests = {r.get("dc_contest_id", "") for r in existing if r.get("dc_contest_id")}
    known_manual = {(r["date"][:7], r["event"], r["nomination"].lower()) for r in existing}

    session = requests.Session()
    session.headers.update({"User-Agent": "my-results/update_from_dc.py",
                            "Accept": "application/json"})
    login(session, email, password)

    if args.event:
        event_ids = args.event
    else:
        mine = get_json(session, "/v2/events/mine") or {}
        past = mine.get("past") or []
        event_ids = [e["eventId"] for e in past]
        print(f"Мои прошедшие ивенты на DC: {len(event_ids)}")

    new_rows: List[Dict[str, str]] = []

    for eid in event_ids:
        detailed = get_json(session, f"/v2/results/detailed-user-results/{eid}")
        if not detailed or not detailed.get("detailedContestResults"):
            continue

        ev = get_json(session, f"/v2/events/{eid}") or {}
        ev_info = ev.get("eventInfo") or {}
        comps = {c.get("contestId"): c for c in (ev.get("competitions") or [])}
        start_ms = ev_info.get("startDate")
        ev_date = (datetime.fromtimestamp(start_ms / 1000, tz=timezone.utc).date().isoformat()
                   if start_ms else "")
        event_short = short_event_name(detailed.get("eventName") or ev_info.get("name") or str(eid))
        city = map_city(ev_info.get("location") or "")

        for contest in detailed["detailedContestResults"]:
            cid = contest.get("contestId")
            cname = (contest.get("contestName") or "").strip()
            if str(cid) in known_contests:
                continue
            if (ev_date[:7], event_short, cname.lower()) in known_manual:
                continue

            rounds = contest.get("detailedRoundResults") or []
            if not rounds:
                continue

            final_r = next((r for r in rounds if r.get("finalRound")), None)
            last_r = final_r or rounds[-1]
            place = last_r.get("resultRank")
            partner = (final_r or rounds[0]).get("partnerName") or ""
            my_bib = rounds[0].get("bibNumber")

            comp = comps.get(cid) or {}
            is_wsdc = comp.get("affiliationType") == "WSDC"
            cls = classify(cname, is_wsdc)

            # Роль и число участников — по прелиму (или финалу, если раундов один)
            role, participants = "", None
            first_round_id = rounds[0].get("roundId")
            all_res, my_role = None, None
            if len(rounds) > 1 and first_round_id:
                data = get_json(session, f"/v2/results/prelim-round-results/{first_round_id}")
                all_res = (data or {}).get("results")
            if all_res is None and cid:
                data = get_json(session, f"/v2/results/final-round-results/{cid}")
                all_res = (data or {}).get("results")
            if all_res:
                mine_line = next((x for x in all_res if x.get("bibNumber") == my_bib), None)
                my_role = (mine_line or {}).get("competitorRole")
                if my_role in ("LEADER", "FOLLOWER"):
                    participants = sum(1 for x in all_res if x.get("competitorRole") == my_role)
                else:
                    participants = len(all_res)
            role = {"LEADER": "L", "FOLLOWER": "F"}.get(my_role or "", "L")

            row = {f: "" for f in FIELDS}
            row.update(cls)
            row.update({
                "date": ev_date,
                "city": city,
                "event": event_short,
                "nomination": cname,
                "role": role,
                # финал = прошёл прелимы; если раунд один, отметка финала не ставится
                "final": "1" if final_r and len(rounds) > 1 else "",
                "place": "" if place is None else str(place),
                "participants": "" if participants is None else str(int(participants)),
                "strictly_partner": partner if cls["strictly"] else "",
                "source": "dc",
                "dc_event_id": str(eid),
                "dc_contest_id": str(cid),
            })
            new_rows.append(row)
            print(f"  + {ev_date} {event_short} · {cname}: место {place}"
                  f"{f' из {participants}' if participants else ''}"
                  f"{' · финал' if row['final'] else ''}")
        time.sleep(0.3)

    if not new_rows:
        print("Новых результатов нет.")
        return 0

    if args.dry_run:
        print(f"[dry-run] Было бы добавлено строк: {len(new_rows)}")
        return 0

    all_rows = existing + new_rows
    all_rows.sort(key=lambda r: (r.get("date", ""), r.get("event", "")))
    with open(CSV_PATH, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for r in all_rows:
            w.writerow({k: r.get(k, "") for k in FIELDS})
    print(f"Добавлено {len(new_rows)} строк -> data/results.csv. Проверь тип/дивизион глазами.")
    print("Дальше: python scripts/refresh_points.py && python build.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
