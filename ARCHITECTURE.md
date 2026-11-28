# Архитектура и гайдлайн разработки `tg-car-moneycount-bot` («Автобухгалтерия»)

Единый справочник по устройству, инвариантам, данным и процессам разработки бота.
Пользовательское описание возможностей и команд — в [README.md](README.md).

---

## 1. Стек и рантайм

| Компонент | Технология | Зачем |
|---|---|---|
| Язык / образ | Python ≥3.11 (`python:3.12-slim-bookworm` в Docker) | Основной рантайм |
| Telegram | `aiogram>=3.30` (long-polling) | Апдейты `message`, `edited_message`, `callback_query`, HTML `parse_mode` |
| БД | `surrealdb>=2.0` (`AsyncSurreal`, `surrealkv://./data/carbot.db`) | Встроенная KV/документная БД в процессе бота; переносится на `ws://…` сменой `CARBOT_DB_URL` |
| Парсинг (без LLM) | `pymorphy3` + `rapidfuzz` (Jaro-Winkler) | Морфология, лемматизация, отлов опечаток |
| Рендер картинок | SVG + `fonttools` + `resvg-py` | Генерация PNG без браузера; точные метрики по тем же TTF (`assets/fonts/Inter-*.ttf`) |
| Планировщик | `APScheduler>=3.10` (`AsyncIOScheduler`) | Месячные отчёты, напоминания о ТО, очистка протухших вопросов |
| Конфиг | `pydantic-settings` + `python-dotenv` | Переменные окружения с префиксом `CARBOT_` |

Точка входа: `python -m carbot` (`src/carbot/__main__.py` → `carbot.bot.run()`).

---

## 2. Слои и карта модулей (`src/carbot/`)

```text
Telegram (long-polling)
  └─ handlers/ (aiogram Router: service_flow → private → commands → expenses)
        ├─ parsing/   (текст → ParseResult / Detection, без БД)
        ├─ garage.py  (единая сборка: машина + mileage + cost + service)
        │    ├─ mileage.py   (цепочка одометра, темп езды, экстраполяция)
        │    ├─ cost.py      (цена км с амортизацией крупных трат)
        │    └─ service.py   (каталог 14 позиций ТО, сроки, detect_kinds)
        ├─ reporting.py (+ titles.py, forecast.py) (отчёты, расход, титулы, факты)
        ├─ render/    (SVG + fontTools → resvg_py PNG в asyncio.to_thread)
        └─ db/        (Database + schema.surql + migrations.py + Repo)
APScheduler (scheduler.py) → те же garage.py, reporting.py, service_flow.py, Repo
```

| Модуль | Ответственность |
|---|---|
| `config.py` | `Settings` (`CARBOT_*`), `allowed_chat_ids`, пути к шрифтам и кэшу |
| `services.py` | DI-контейнер `Context` (`settings`, `repo`, `fonts`, `bot`), кэш выученного словаря чата (`LEXICON_TTL=300s`), `render_png()` через `asyncio.to_thread` |
| `models.py` | Доменные датаклассы и `Category` (6 категорий + legacy fallback `other` → `care`) |
| `parsing/amount.py` | Поиск денежных сумм (`find_amounts`, анти-паттерны, `BARE_MIN_AMOUNT=100`, сленг), `extract_liters`, `extract_odometer` |
| `parsing/lexicon.py` | Словари `WORDS`, `PHRASES`, `PREFIXES`, `VETO_WORDS`, `LEARN_STOPWORDS` |
| `parsing/morph.py` | Ленивый `pymorphy3`, `KeywordIndex` (фразы → леммы → префиксы → опечатки) |
| `parsing/detector.py` | `parse_message()`: явная форма `EXPLICIT_RE`, заглавное `ТО`, сегментация нескольких сумм, наследование категории, привязка литров/одометра |
| `db/client.py` | `Database` (подключение, автоприменение `schema.surql` на каждом старте) |
| `db/schema.surql` | Идемпотентная `SCHEMAFULL`-схема всех таблиц и индексов |
| `db/migrations.py` | Миграции данных на старте (`split_other`, разовая `split_tuning` через `meta:tuning_split`) |
| `db/repo.py` | Единственный слой с SurrealQL; конвертация строк БД ↔ доменные модели |
| `mileage.py` | Фильтрация опечаток одометра (`collect`), взвешенный дневной темп (`HALF_LIFE_DAYS=90`), `estimate`, `distance_between`, `window`, `when` |
| `forecast.py` | Разделение на регулярные/разовые (`is_lump`: `≥5000` и `≥3×median`), `month_forecast`, `year_pace` |
| `cost.py` | `per_km`: цена километра по окну одометра, без тюнинга и первой заправки, с амортизацией крупных трат |
| `service.py` | Каталог `CATALOG` (14 позиций), `ServicePlan`, `ServiceDue`, `evaluate`, `is_due`, `detect_kinds` (`sure`/`maybe`) |
| `garage.py` | Единый фасад `load_all` / `load_one` / `soon` для отчётов, `/cars` и напоминаний |
| `reporting.py` | `fuel_stats` (окно 180 дней, восстановление литров по средней цене), `build_month_report`, `build_personal_report`, 14 генераторов `fun_fact` |
| `titles.py` | Детерминированная раздача званий месяца по «силе» в 2 круга (до 2 на человека) |
| `render/*` | `theme.py`, `icons.py`, `svg.py`, `blocks.py`, `text.py` (`FontBook`), `monthly.py`, `yearly.py`, `personal.py`, `raster.py` |
| `handlers/__init__.py` | Сборка корневого роутера `build_router()` (синглтон `_root`) |
| `handlers/expenses.py` | Групповой детект трат и голого пробега, подтверждение `e:<msg_id>:<action>`, реакции |
| `handlers/service_flow.py` | Единый чеклист «Отметить в ТО?» (`sa:*`) + перехват реплая с пробегом |
| `handlers/private.py` | Личный кабинет в ЛС (`dm:*` + FSM `Wizard` для настройки ТО и просмотра трат) |
| `handlers/commands.py` | Команды `/help`, `/top`, `/year`, `/me`, `/undo`, `/car`, `/cars`, `/to`, `/detect`, `/lexicon`, `/export`, `/chatid` |
| `scheduler.py` | 3 джобы: `monthly-report`, `cleanup-pendings` (60s), `service-reminders` (11:00) |
| `avatars.py`, `timeutil.py`, `formatting.py` | Кэш аватарок (`data/cache/`), работа с TZ/UTC и русским форматированием |

---

## 3. Модель данных (SurrealDB)

Все таблицы `SCHEMAFULL` описаны в `src/carbot/db/schema.surql`. Используются составные record id для прямой адресации без лишних поисков:

| Таблица | Record ID | Назначение |
|---|---|---|
| `chat` | `chat:[chat_id]` | Активные чаты (источник списка для рассылок и напоминаний) |
| `person` | `person:[chat_id, tg_id]` | Участники чата (имя, username) |
| `car` | `car:[chat_id, owner_id, slug]` | Машины; одна `active = true` на владельца в чате; опциональный `monthly_km` |
| `expense` | авто-id | Траты (`amount` decimal, `category`, `note`, `liters`, `odometer`, `car`, `spent_at` UTC) |
| `odometer` | авто-id | Отдельные замеры пробега (`пробег 123456` или уточнение в ТО) |
| `service` | `service:[chat_id, owner_id, slug, kind]` | План ТО: `interval_km/days`, `last_km/at`, `next_km/at`, `reminded_at` |
| `lexicon` | `lexicon:[chat_id, word]` | Самообучаемый словарь чата (`votes_yes`, `votes_no`, порог активации `CARBOT_LEARN_THRESHOLD=2` и `votes_yes > votes_no * 2`) |
| `pending` | `pending:[chat_id, message_id]` | Ожидающие подтверждения вопросы «На тачку?» / «Записать пробег?» (JSON `payload`, `expires_at`) |
| `service_ask` | `service_ask:[msg_chat, message_id]` | Интерактивные чеклисты «Отметить в ТО?» в группе или ЛС (TTL 3 дня) |
| `detect_log` | `detect_log:[chat_id, message_id]` | Журнал всех сообщений с похожей на деньги суммой (`reason`, `asked`, `answer`) |
| `dm` | `dm:[tg_id]` | Привязка лички пользователя к конкретному групповому `chat_id` |
| `meta` | `meta:<name>` | Маркеры разовых миграций (`meta:tuning_split`) |

---

## 4. Ключевые потоки (User & Data Flows)

### 4.1. Детект и запись траты (групповой чат)
1. `expenses.on_message` принимает только `group`/`supergroup`, игнорирует ботов и пересланные сообщения (`forward_origin` / `is_automatic_forward`).
2. `parse_message()`:
   - Проверяет явную форму (`на тачку …`).
   - Ищет суммы (`find_amounts`). Если сумм нет → `_maybe_odometer` проверяет голый пробег (`пробег 123456` с валидацией `mileage.continues` против последней точки).
   - Если не явная форма — проверяет `VETO_WORDS`.
   - Для каждого сегмента ищет категорию: фразы → леммы (выученные чатом → базовые) → префиксы → опечатки (только для слов, неизвестных `pymorphy3`) → заглавное `ТО`. Если найдено `SERVICE`, но есть триггер `TUNING` — побеждает `TUNING`.
   - Прикрепляет литры/одометр к бензиновой (или единственной) трате.
3. Любое сообщение с `seen_amounts` пишется в `detect_log` (даже отброшенное).
4. Бот отвечает вопросом с кнопками (`e:<msg_id>:<action>`) и сохраняет `pending`.
5. `expenses.on_answer` проверяет, что нажал именно автор:
   - `no` → минусует `unknown_lemmas`, удаляет вопрос, пишет `answer='no'` в `detect_log`.
   - `yes` / `<category>` → `save_expenses()`, голосует за `unknown_lemmas` (только при выборе категории), ставит реакцию (`🫡` / `🔥` ≥10k / `💀` ≥50k).
   - Если `service.detect_kinds(note)` находит позиции ТО и у автора есть активная машина → вопрос **не удаляется**, а редактируется in-place в чеклист `service_flow` («Отметить в ТО?»).
6. Неотвеченные `pending` старше `CARBOT_PENDING_TTL` (600s) удаляются джобой `cleanup_pendings` раз в минуту с записью `timeout` в `detect_log`.

### 4.2. Отметка ТО (`service_flow.py`)
Единый механизм `service_ask` (`sa:*`) используется в трёх местах:
- после подтверждения траты в группе (`offer_in_place`);
- под утренним напоминанием в ЛС (`scheduler.send_service_reminders` → `offer_in_dm`);
- по кнопке «Заменил» в личном кабинете (`private.mark_done` → `offer_in_dm`).

При ответе числом (reply на сообщение с чеклистом) срабатывает `service_flow.on_km_reply`: обновляет пробег и дату (в чате или при `km >= latest` создаёт запись в `odometer`; в ЛС для прошлого пробега восстанавливает дату через `mileage.when()`). Подтверждение `sa:ok` вызывает `repo.mark_serviced()`, что **сбрасывает** `next_km`, `next_at` и `reminded_at`.

### 4.3. Личный кабинет (`private.py`)
Вход через `/start` в ЛС или кнопку `/to` из группы (которая вызывает `repo.bind_dm`).
Позволяет настраивать интервалы ТО (`Wizard` FSM: `interval_km`, `interval_days`, `value_km`, `value_date`, `monthly_km`), задавать средний пробег в месяц и листать свои траты за 6 месяцев с фильтром по категориям и пагинацией.

### 4.4. Аналитика и рендер отчётов
- `garage.load_all()` — единый источник данных о машине, пробеге, цене км и ближайшем ТО.
- `build_month_report()` / `build_personal_report()` собирают агрегаты, ранги, титулы (`titles.py`), прогноз (`forecast.py`), расход (`fuel_stats`) и `fun_fact`.
- `render_month()` / `render_personal()` формируют SVG с точным расчётом ширин через `fontTools`, а `ctx.render_png()` растеризует его через `resvg_py` в пуле потоков.

---

## 5. Архитектурные инварианты (не нарушать при правках)

1. **Никакой молчаливой записи.** Ни трата (даже `на тачку …`), ни голый пробег не пишутся в БД без подтверждения автора кнопкой.
2. **Порядок роутеров в `handlers/__init__.py` критичен:** `service_flow` → `private` → `commands` → `expenses`. Перехватчик реплаев пробега должен идти первым, а жадный детектор трат — последним.
3. **Роутеры — модульные синглтоны.** `build_router()` кэширует `_root`. В тестах используется один `session`-scoped `Dispatcher` (`tests/conftest.py`) с очисткой FSM между тестами.
4. **Весь SurrealQL только в `db/repo.py`.** Выше репозитория SQL не пишется. Все изменения схемы — в `db/schema.surql` идемпотентно (если меняется `ASSERT` существующего поля, использовать `DEFINE FIELD OVERWRITE`, как у `expense.category`).
5. **Точность и время:** деньги и литры — только `Decimal` (не `float`); в БД все `datetime` хранятся в **UTC**, перевод в `CARBOT_TIMEZONE` — только на границах периодов и при выводе пользователю (`timeutil.py`).
6. **Хранение состояния:** `pending` и `service_ask` живут в SurrealDB (переживают рестарт), а шаги `Wizard` в `private.py` — в `MemoryStorage` `aiogram` (сбрасываются при рестарте).
7. **Детект без LLM и защита от шума:** любая правка правил/словарей в `parsing/` обязана прогонять корпус `tests/test_noise.py` (22 реальные траты + 44 обычных фразы). Опечатки (`rapidfuzz`) проверяются **только** для слов, которых нет в словаре `pymorphy3`.
8. **Рендер без системных шрифтов:** `resvg_py` вызывается с `skip_system_fonts=True` и всегда через `asyncio.to_thread` (CPU-bound).
9. **Long-polling (`getUpdates` 409):** нельзя запускать локально копию бота с продовым токеном одновременно с контейнером на сервере.

---

## 6. Правила работы над задачами

### Локальный запуск и проверки
```bash
# Установка (если .venv ещё не создан)
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"

# Полный прогон тестов (in-memory SurrealDB, парсер, хендлеры, рендер PNG)
.venv/bin/python -m pytest

# Визуальное превью карточек без Telegram (кладёт PNG + SVG в preview/)
.venv/bin/python scripts/preview.py preview
```

### Где что править
- Новые слова / стоп-слова / паттерны сумм → `parsing/lexicon.py`, `parsing/amount.py`, `parsing/detector.py` + кейсы в `tests/test_parsing.py` и `tests/test_noise.py`.
- Новая позиция ТО или триггеры ТО → `service.py` (`CATALOG`, `_KIND_PREFIXES`, `detect_kinds`) + `tests/test_service_flow.py`.
- Новое поле/таблица в БД → `db/schema.surql` + методы в `db/repo.py` + (если нужны правки старых данных) идемпотентная миграция в `db/migrations.py` + `tests/test_db.py`.
- Новое звание / факт / метрика → `titles.py` / `reporting.py` / `cost.py` / `forecast.py` + `tests/test_titles.py` / `tests/test_facts.py` / `tests/test_forecast.py`.
- Правки дизайна картинок → [DESIGN_SYSTEM.md](DESIGN_SYSTEM.md) + `render/monthly.py`, `render/yearly.py`, `render/personal.py`, `render/blocks.py`, `render/theme.py` + проверка через `scripts/preview.py`.

### Деплой и прод-инфраструктура
- Прод: `vpn-fr:/root/tg-car-moneycount-bot`, контейнер `tg-car-moneycount-bot` (доступ транзитом `ssh -J vpn-sub-proxy vpn-fr` с keepalive и ретраями).
- Деплой выполняется скриптом `bash start` (`docker compose down` → `git pull` → `docker compose build` → `docker compose up -d`).
- Данные SurrealDB лежат на хосте в `./data` (bind-mount `./data:/app/data`). Бэкап: `tar czf carbot-backup-$(date +%F).tar.gz data/`.
- Зависимости едины: источник правды — `pyproject.toml`, `Dockerfile` ставит пакеты из него напрямую (отдельный `requirements.txt` не используется).
