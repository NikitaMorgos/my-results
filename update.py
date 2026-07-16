#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Полный цикл обновления: DC -> пойнты WSDC -> data.js -> (опционально) git push.

  python update.py             # обновить данные и пересобрать
  python update.py --push      # + закоммитить и запушить

Требуются DC_EMAIL / DC_PASSWORD в окружении для шага DanceConvention
(если не заданы, шаг пропускается с предупреждением).
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def run(cmd: list[str], allow_fail: bool = False) -> int:
    print(f"\n>>> {' '.join(cmd)}")
    rc = subprocess.call(cmd, cwd=HERE)
    if rc != 0 and not allow_fail:
        sys.exit(rc)
    return rc


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--push", action="store_true", help="git commit + push после сборки")
    ap.add_argument("--skip-dc", action="store_true", help="не ходить в DanceConvention")
    args = ap.parse_args()

    py = sys.executable

    if not args.skip_dc:
        if os.environ.get("DC_EMAIL") and os.environ.get("DC_PASSWORD"):
            run([py, os.path.join("scripts", "update_from_dc.py")], allow_fail=True)
        else:
            print("[warn] DC_EMAIL/DC_PASSWORD не заданы — пропускаю DanceConvention")

    run([py, os.path.join("scripts", "refresh_points.py")], allow_fail=True)
    run([py, "build.py"])

    if args.push:
        run(["git", "add", "data/results.csv", "data.js"])
        rc = run(["git", "diff", "--cached", "--quiet"], allow_fail=True)
        if rc == 0:
            print("Изменений нет — коммит не нужен.")
            return
        run(["git", "commit", "-m", "Обновление результатов"])
        run(["git", "push"])


if __name__ == "__main__":
    main()
