# Мои конкурсы — WCS дашборд

Статический дашборд моих результатов в конкурсах West Coast Swing.
Публикуется на GitHub Pages, данные обновляются из DanceConvention и реестра WSDC.

## Структура

- `data/results.csv` — **источник правды**: одна строка = один выход в номинации.
- `build.py` — считает все агрегаты и генерит `data.js`.
- `index.html` + `data.js` — сам дашборд (статика, Chart.js).
- `scripts/update_from_dc.py` — подтягивает новые результаты из danceconvention.net.
- `scripts/refresh_points.py` — проставляет пойнты из реестра WSDC (points.worldsdc.com).
- `scripts/import_from_xlsx.py` — одноразовый импорт истории из Excel (уже выполнен).
- `update.py` — весь цикл одной командой.

## Как обновить после ивента

```powershell
$env:DC_EMAIL = "..."       # аккаунт DanceConvention
$env:DC_PASSWORD = "..."
python update.py --push
```

Что происходит:

1. `update_from_dc.py` берёт мои прошедшие ивенты (`/v2/events/mine`) и результаты
   (`/v2/results/detailed-user-results`), дописывает новые строки в CSV
   (дедупликация по `dc_contest_id`). Тип/дивизион определяются по названию
   номинации — новые строки стоит проверить глазами.
2. `refresh_points.py` проставляет пойнты WSDC (матчинг: месяц + дивизион + роль).
3. `build.py` пересобирает `data.js`.
4. `--push` коммитит и пушит — GitHub Pages обновится сам.

Ивенты, которых нет на DanceConvention (Утренник, Первые шаги, ТДД-вечеринки и т.п.),
дописываются в `data/results.csv` руками — колонки описаны ниже.

## Схема results.csv

| колонка | значение |
|---|---|
| date | дата ивента, YYYY-MM-DD |
| city | город |
| event | короткое название ивента |
| nomination | название номинации |
| type | J&J WSDC / J&J прочее / Strictly / J&J Sophisticated / FUN / ТДД |
| subtype | ProAm / Jackpot / Switch / Stealing / Double trouble / Blind |
| wsdc | 1 — номинация с пойнтами WSDC |
| division | Newcomer / Novice / Intermediate / ... |
| role | L / F |
| points | пойнты WSDC за этот ивент |
| strictly, proam, switch, tdd | флаги (1/пусто) |
| final | 1 — прошёл в финал |
| place | место |
| participants | участников в моей роли |
| strictly_partner | партнёрша в Strictly |
| source | xlsx / dc / manual |
| dc_event_id, dc_contest_id | ID на DanceConvention (для дедупликации) |

## Локальный просмотр

```powershell
python -m http.server 8000
# http://localhost:8000
```
