# upafisha — Афиша мероприятий (Flask + SQLite)

Минималистичное веб‑приложение для вывода данных из SQLite на экран.

## Стек

- Python
- Flask
- SQLite
- HTML/CSS (минимально)

## Запуск (Windows / PowerShell)

В папке проекта:

```bash
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

Открыть в браузере: `http://127.0.0.1:5000`

## Роли

- **user** — видит список мероприятий (`/events`)
- **admin** — CRUD мероприятий (`/admin/events`)

## Дефолтный админ

При первом запуске автоматически создаётся БД `instance/upafisha.sqlite3` и дефолтный админ:

- логин: `admin`
- пароль: `admin`

## Таблицы

- `users(id, username, password_hash, role, created_at)`
- `events(id, title, venue, starts_at, ends_at, description, created_at)`

