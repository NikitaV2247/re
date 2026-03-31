import os
import sqlite3
from functools import wraps
from pathlib import Path

from flask import (
    Flask,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash


BASE_DIR = Path(__file__).resolve().parent
INSTANCE_DIR = BASE_DIR / "instance"
DB_PATH = INSTANCE_DIR / "upafisha.sqlite3"


def create_app() -> Flask:
    app = Flask(__name__)
    app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-secret-key-change-me")
    app.config["DB_PATH"] = str(DB_PATH)

    INSTANCE_DIR.mkdir(parents=True, exist_ok=True)
    init_db()
    ensure_default_admin()

    @app.before_request
    def load_logged_in_user():
        user_id = session.get("user_id")
        g.user = None
        if user_id is not None:
            g.user = query_one(
                "SELECT id, username, role FROM users WHERE id = ?",
                (user_id,),
            )

    @app.get("/")
    def index():
        return redirect(url_for("events"))

    @app.get("/events")
    def events():
        rows = query_all(
            """
            SELECT id, title, venue, starts_at, ends_at, description
            FROM events
            ORDER BY datetime(starts_at) ASC
            """
        )
        return render_template("events.html", events=rows)

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if request.method == "POST":
            username = (request.form.get("username") or "").strip()
            password = request.form.get("password") or ""

            if not username:
                flash("Введите логин.")
                return render_template("register.html")
            if len(password) < 4:
                flash("Пароль должен быть минимум 4 символа.")
                return render_template("register.html")

            try:
                execute(
                    "INSERT INTO users (username, password_hash, role) VALUES (?, ?, 'user')",
                    (username, generate_password_hash(password)),
                )
            except sqlite3.IntegrityError:
                flash("Такой логин уже существует.")
                return render_template("register.html")

            flash("Регистрация успешна. Теперь войдите.")
            return redirect(url_for("login"))

        return render_template("register.html")

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            username = (request.form.get("username") or "").strip()
            password = request.form.get("password") or ""

            user = query_one(
                "SELECT id, username, password_hash, role FROM users WHERE username = ?",
                (username,),
            )
            if user is None or not check_password_hash(user["password_hash"], password):
                flash("Неверный логин или пароль.")
                return render_template("login.html")

            session.clear()
            session["user_id"] = user["id"]
            flash("Вы вошли в систему.")
            return redirect(url_for("events"))

        return render_template("login.html")

    @app.get("/logout")
    def logout():
        session.clear()
        flash("Вы вышли из системы.")
        return redirect(url_for("events"))

    @app.get("/admin")
    @role_required("admin")
    def admin_index():
        return redirect(url_for("admin_events"))

    @app.get("/admin/events")
    @role_required("admin")
    def admin_events():
        rows = query_all(
            """
            SELECT id, title, venue, starts_at, ends_at
            FROM events
            ORDER BY datetime(starts_at) ASC
            """
        )
        return render_template("admin_events.html", events=rows)

    @app.route("/admin/events/new", methods=["GET", "POST"])
    @role_required("admin")
    def admin_event_new():
        if request.method == "POST":
            title = (request.form.get("title") or "").strip()
            venue = (request.form.get("venue") or "").strip()
            starts_at = (request.form.get("starts_at") or "").strip()
            ends_at = (request.form.get("ends_at") or "").strip()
            description = (request.form.get("description") or "").strip()

            if not title or not starts_at:
                flash("Поля 'Название' и 'Начало' обязательны.")
                return render_template("admin_event_form.html", event=request.form, mode="new")

            execute(
                """
                INSERT INTO events (title, venue, starts_at, ends_at, description)
                VALUES (?, ?, ?, NULLIF(?, ''), ?)
                """,
                (title, venue, starts_at, ends_at, description),
            )
            flash("Мероприятие создано.")
            return redirect(url_for("admin_events"))

        return render_template("admin_event_form.html", event=None, mode="new")

    @app.route("/admin/events/<int:event_id>/edit", methods=["GET", "POST"])
    @role_required("admin")
    def admin_event_edit(event_id: int):
        event = query_one(
            "SELECT id, title, venue, starts_at, ends_at, description FROM events WHERE id = ?",
            (event_id,),
        )
        if event is None:
            flash("Мероприятие не найдено.")
            return redirect(url_for("admin_events"))

        if request.method == "POST":
            title = (request.form.get("title") or "").strip()
            venue = (request.form.get("venue") or "").strip()
            starts_at = (request.form.get("starts_at") or "").strip()
            ends_at = (request.form.get("ends_at") or "").strip()
            description = (request.form.get("description") or "").strip()

            if not title or not starts_at:
                flash("Поля 'Название' и 'Начало' обязательны.")
                merged = dict(event)
                merged.update(request.form)
                return render_template("admin_event_form.html", event=merged, mode="edit")

            execute(
                """
                UPDATE events
                SET title = ?, venue = ?, starts_at = ?, ends_at = NULLIF(?, ''), description = ?
                WHERE id = ?
                """,
                (title, venue, starts_at, ends_at, description, event_id),
            )
            flash("Изменения сохранены.")
            return redirect(url_for("admin_events"))

        return render_template("admin_event_form.html", event=event, mode="edit")

    @app.post("/admin/events/<int:event_id>/delete")
    @role_required("admin")
    def admin_event_delete(event_id: int):
        execute("DELETE FROM events WHERE id = ?", (event_id,))
        flash("Удалено.")
        return redirect(url_for("admin_events"))

    return app


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        g.db = conn
    return g.db


def query_one(sql: str, params: tuple = ()) -> dict | None:
    cur = get_db().execute(sql, params)
    row = cur.fetchone()
    cur.close()
    return dict(row) if row else None


def query_all(sql: str, params: tuple = ()) -> list[dict]:
    cur = get_db().execute(sql, params)
    rows = cur.fetchall()
    cur.close()
    return [dict(r) for r in rows]


def execute(sql: str, params: tuple = ()) -> None:
    db = get_db()
    db.execute(sql, params)
    db.commit()


def init_db() -> None:
    INSTANCE_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL CHECK (role IN ('admin', 'user')),
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            venue TEXT NOT NULL DEFAULT '',
            starts_at TEXT NOT NULL,
            ends_at TEXT,
            description TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        """
    )
    conn.commit()
    conn.close()


def ensure_default_admin() -> None:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.execute("SELECT id FROM users WHERE role = 'admin' LIMIT 1")
    row = cur.fetchone()
    cur.close()
    if row is None:
        conn.execute(
            "INSERT INTO users (username, password_hash, role) VALUES (?, ?, 'admin')",
            ("admin", generate_password_hash("admin")),
        )
        conn.commit()
    conn.close()


def login_required(view):
    @wraps(view)
    def wrapped(**kwargs):
        if g.user is None:
            return redirect(url_for("login"))
        return view(**kwargs)

    return wrapped


def role_required(role: str):
    def decorator(view):
        @wraps(view)
        def wrapped(**kwargs):
            if g.user is None:
                return redirect(url_for("login"))
            if g.user.get("role") != role:
                flash("Доступ запрещён.")
                return redirect(url_for("events"))
            return view(**kwargs)

        return wrapped

    return decorator


app = create_app()


@app.teardown_appcontext
def close_db(exception):
    db = g.pop("db", None)
    if db is not None:
        db.close()


if __name__ == "__main__":
    app.run(debug=True)

