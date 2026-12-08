# Telegram CRM Bot

Telegram-бот для операторів кол-центру: картки клієнтів, нагадування про дзвінки, фіксація результатів, ролі оператора й адміністратора, статистика та експорт у CSV.

Ядро CRM не залежить від ніші: тексти, кнопки, поля картки й логіка результатів дзвінка описані в одному файлі сценарію. За замовчуванням увімкнено сценарій для інтернет-провайдера (дзвінки абонентам щодо підключення).

![Python](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white)
![aiogram](https://img.shields.io/badge/aiogram-3-2CA5E0?logo=telegram&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-Supabase-4169E1?logo=postgresql&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-ready-2496ED?logo=docker&logoColor=white)

## Можливості

**Оператор**
- реєстрація в боті командою `/register`;
- створення картки з довільного тексту: телефон, ім'я, адреса й опис розпізнаються автоматично;
- нагадування про дзвінок у потрібний час, швидкі кнопки «через годину», «через день», «через 3 дні», «через тиждень»;
- фіксація результату дзвінка: заявка, відмова, недодзвон 1/2/3, передзвонити;
- редагування, видалення та передача картки іншому оператору.

**Адміністратор**
- перегляд операторів і всіх їхніх карток;
- архів закритих карток;
- статистика по кожному оператору та загальна;
- експорт карток у CSV.

**Під капотом**
- нагадування зберігаються в PostgreSQL через APScheduler і переживають перезапуск;
- перед новим нагадуванням старе скасовується, видалення картки знімає її нагадування;
- health-ендпоінт на порту `7860` для хостингу (Railway, Hugging Face Spaces тощо).

## Стек

Python 3.10, [aiogram 3](https://docs.aiogram.dev/), asyncpg, APScheduler, SQLAlchemy, PostgreSQL (Supabase), Docker.

## Структура проєкту

```
app/
  features/        роутери за функціями: cards, calls, operators, reports, admin
  shared/          доступ, форматування, FSM-стани, CSV
  routers.py       збирає всі роутери
config/business.py сценарій бізнесу: тексти, кнопки, поля, результати
database/          робота з БД і SQL-міграції
keyboards/         reply- та inline-клавіатури
utils/scheduler.py нагадування (APScheduler)
tests/             юніт-тести
main.py            точка входу
```

## Швидкий старт

1. Створіть бота через [@BotFather](https://t.me/BotFather) і отримайте токен.
2. Підготуйте базу PostgreSQL (наприклад, безкоштовний проєкт на [Supabase](https://supabase.com)).
3. Налаштуйте змінні середовища:

   ```bash
   cp .env.example .env
   # заповніть BOT_TOKEN і DATABASE_URL
   ```

4. Встановіть залежності, створіть таблиці й запустіть бота:

   ```bash
   python3 -m venv .venv && source .venv/bin/activate
   pip install -r requirements.txt
   python database/migrate.py
   python main.py
   ```

   Окремі SQL-міграції лежать у `database/migrations/` — їх можна застосувати вручну через SQL-редактор Supabase.

### Docker

```bash
docker build -t telegram-crm-bot .
docker run --env-file .env -p 7860:7860 telegram-crm-bot
```

### Змінні середовища

| Змінна | Опис |
|---|---|
| `BOT_TOKEN` | токен Telegram-бота |
| `DATABASE_URL` | рядок підключення до PostgreSQL |
| `BUSINESS_SCENARIO` | необов'язково: ключ сценарію з `config/business.py` |
| `SUPABASE_KEY` | необов'язково: резервний ключ для підключення планувальника |

### Як призначити адміністратора

```sql
UPDATE operators SET role = 'admin' WHERE telegram_id = <telegram_id_користувача>;
```

## Адаптація під іншу нішу

Увесь «бізнесовий» шар описаний у `config/business.py` як `BusinessScenario`. Без міграцій БД можна змінити:

- назву бізнесу, назви сутностей і всі тексти для користувача;
- кнопки меню та inline-кнопки;
- поля картки та їх відповідність колонкам БД;
- часовий пояс і швидкі кнопки вибору часу;
- кнопки результатів дзвінка і що кожна з них робить.

Приклад результату дзвінка:

```python
ResultAction(
    code="nedozvon_1",
    callback_key="no1",
    button_text="⏳ Недозвон 1",
    title="⏳ Недозвон 1",
    needs_reminder=True,          # запланувати повторний дзвінок
    status_line="⏳ Недозвон 1",
)
```

Також доступні прапорці `closes_card=True` (закрити картку) і `asks_request_number=True` (запитати номер заявки).

Приклади інших сценаріїв:

```text
Клініка:       пацієнт → записаний / не відповідає / перенесення → прийшов / скасував
Сервіс ремонту: клієнт → прийнято → діагностика → ціну погоджено → готово / відмова
Доставка:      замовлення → призначено → перенесено → доставлено / проблема
```

Потребують доопрацювання коду: нові поля картки понад `phone`, `name`, `address`, `description`, інтеграції (Google Sheets, CRM, оплати), нові звіти та мультитенантність.

## Тести

```bash
python3 -m unittest discover -s tests
```

## Обмеження

- Бот працює через long polling; режим webhook — наступний крок для продакшену.
- Інтерфейс бота російською мовою (так налаштовано сценарій за замовчуванням); мову можна змінити в `config/business.py`.

## Ліцензія

[MIT](LICENSE)
