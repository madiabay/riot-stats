# riot-stats

Бекенд: тянет данные о матчах игрока из Riot API, складывает в Postgres,
отдаёт через свой read-only API на FastAPI. Только LoL, аналитика по SoloQ.

## Запуск

Нужен только Docker.

```bash
cp .env.example .env
# открой .env и впиши свой ключ с https://developer.riotgames.com
# RIOT_API_KEY=RGAPI-xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx

docker compose up --build
```

Поднимется Postgres, накатятся миграции, стартанёт API на `http://localhost:8000`
(порт можно поменять через `API_HOST_PORT` в `.env`).

Swagger — `http://localhost:8000/docs`.

## Проверка

Тестовый игрок: `G2 SkewMond#3327`, EUW.

```bash
# 1) Резолв игрока. Возвращает PUUID за ~0.5 сек, а в фоне дотянет ranked и матчи.
curl "http://localhost:8000/api/v1/players/by-riot-id?game_name=G2%20SkewMond&tag_line=3327"

# Сохрани PUUID из ответа, например:
PUUID="u2LKRquaf3uJRBq-ZbPAaC1tLg1o6qh_z74hvfw9jcxY6ybCiB3eUZhGKof3zfymYK3mWwlMc5emwg"

# 2) Подожди ~10 сек пока фон догрузит, потом смотри всё остальное:
sleep 10

# профиль + ranked
curl "http://localhost:8000/api/v1/players/$PUUID"

# последние матчи (SoloQ)
curl "http://localhost:8000/api/v1/players/$PUUID/matches?queue_id=420&limit=10"

# топ чемпионов
curl "http://localhost:8000/api/v1/players/$PUUID/champion-stats?limit=10"

# принудительно обновить уже известного игрока
curl -X POST "http://localhost:8000/api/v1/admin/players/$PUUID/refresh"

# healthcheck
curl "http://localhost:8000/healthz"
```

Идемпотентность: повторный refresh не дёргает Riot за матчами, которые уже
лежат в БД. В логах увидишь `matches_new: 0`:

```bash
docker compose logs api | grep "admin refresh"
```

## Эндпоинты

| Метод | Путь | Что делает |
|------|------|-----------|
| GET  | `/healthz` | liveness |
| GET  | `/api/v1/players/by-riot-id` | поиск по Riot ID; с `sync=true` (дефолт) резолвит через Riot и шедулит фон-загрузку |
| GET  | `/api/v1/players/{puuid}` | профиль + ranked |
| GET  | `/api/v1/players/{puuid}/matches` | последние матчи, фильтр `queue_id` |
| GET  | `/api/v1/players/{puuid}/champion-stats` | агрегаты по чемпионам (games, win rate, KDA) |
| POST | `/api/v1/admin/players/{puuid}/refresh` | триггер обновления известного игрока |

## Архитектура

```
app/
  api/v1/         — FastAPI роуты (только чтение из БД + триггер фон-задач)
  services/       — IngestionService (Riot + Postgres)
  repositories/   — SQLAlchemy-запросы
  models/         — ORM-модели
  riot/           — async-клиент к Riot (rate-limiter, retry, routing)
  schemas/        — Pydantic-схемы наружу
  core/           — logging (с редактором ключа), exceptions
  db.py, config.py, main.py
alembic/          — миграции
```

API-хэндлеры никогда не дёргают Riot на основной запрос — все вызовы идут
через `IngestionService` либо синхронно для одного account-v1 lookup'а
(чтобы получить PUUID нового игрока), либо как `BackgroundTasks` для всего
остального.

## БД

Postgres, миграции через alembic. 4 таблицы:

- `players` — PK по PUUID, индекс по `lower(game_name) + lower(tag_line)`.
  `tag_line` — `text` (бывает не-ASCII).
- `league_entries` — по одной строке на (player, queue_type). Master+ имеют
  division = `"I"`, важна только LP.
- `matches` — PK match_id (типа `EUW1_7829724695`). Сырой ответ Riot
  хранится в `raw` (JSONB), нормализованные поля — рядом.
- `match_participants` — slice по интересующему нас игроку. Жирный
  `participants[i].challenges` (126 полей) не разворачиваем — лежит в
  `matches.raw`.

Все timestamp — `TIMESTAMPTZ` в UTC.

## Стратегия обновления

- Глубина: 20 последних матчей (`MATCH_HISTORY_DEPTH`), дефолт можно сменить
  в `.env`. Хватает для «последних матчей и топа чемпионов», не жжёт лимит.
- Когда тянем: при первом `?sync=true` для нового игрока (фон) и по триггеру
  `/admin/.../refresh` (фон).
- Что тянем при refresh:
  1. account-v1 (Riot ID может смениться)
  2. summoner-v4
  3. ranked entries
  4. match-v5 ids (последние 20)
  5. selectFROM matches WHERE match_id IN (...) — отфильтровываем уже известные
  6. для новых — match-v5 details, по одной транзакции на матч.
  
  Один матч = одна транзакция, чтобы 429 посреди пачки не терял уже
  записанное. Защита от дублей — `INSERT ... ON CONFLICT DO NOTHING`.

## Riot API: что учтено

- Два роутинга: platform host (`euw1`) для summoner-v4 и league-v4,
  regional cluster (`europe`) для account-v1 и match-v5.
- Для match-v5: OC1 живёт в SEA, не в AMERICAS (актуальная дока Riot).
- account-v1 знает только americas/asia/europe — SEA-платформы роутятся
  в asia.
- Match ID имеет префикс платформы → по нему определяем regional host.
- PUUID — единственный стабильный ID. summonerName/accountId/summonerId
  не используются.
- `X-Riot-Token` в заголовке (не query).
- Per-host token-bucket rate-limiter (20/s и 100/120s по дефолту,
  меняется в `.env`). На 429 уважаем `Retry-After`, никакого `time.sleep`.
- 403 — fail-fast (ключ протух), 404 — нормально для старых матчей,
  5xx — экспоненциальный backoff с джиттером.
- `gameDuration` нормализован: до патча 11.20 это были миллисекунды
  (`gameEndTimestamp` отсутствует в payload), сейчас секунды.
- `gameVersion` режется до патча (первые 2 сегмента, `16.10`).
- Лейн-роль берём из `teamPosition`, не `individualPosition`.
- Pydantic-схемы Riot — все с `extra="ignore"`, новый ключ в ответе
  не уронит парсинг.
- Один `httpx.AsyncClient` на процесс с кастомным таймаутом.
- SQLAlchemy: `expire_on_commit=False`, `lazy="selectin"` для to-many.

## Безопасность

- `.env` под `.gitignore`.
- Ключ редактируется в логах через `RiotKeyRedactor` → `RGAPI-***REDACTED***`.
- SQL параметризованный.

## Полезное

```bash
# заглянуть в Postgres (раскомментируй ports в docker-compose, если хочешь снаружи)
docker compose exec postgres psql -U riot -d riot

# применить новую миграцию
docker compose run --rm migrate

# логи API
docker compose logs -f api

# полный сброс с потерей данных
docker compose down -v && docker compose up --build
```
