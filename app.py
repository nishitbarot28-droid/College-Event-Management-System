import os, sqlite3
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, flash, session, abort
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "change-this-secret-before-deployment")
DB_PATH = os.environ.get("DATABASE_PATH", "events.db")
ADMIN_USER = os.environ.get("ADMIN_USER", "admin")
ADMIN_PASSWORD_HASH = os.environ.get("ADMIN_PASSWORD_HASH")

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with db() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL, category TEXT NOT NULL, event_date TEXT NOT NULL,
            event_time TEXT NOT NULL, venue TEXT NOT NULL, description TEXT NOT NULL,
            capacity INTEGER NOT NULL DEFAULT 100
        )""")
        con.execute("""CREATE TABLE IF NOT EXISTS registrations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_id INTEGER NOT NULL, name TEXT NOT NULL, email TEXT NOT NULL,
            phone TEXT NOT NULL, student_id TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(event_id) REFERENCES events(id)
        )""")
        count = con.execute("SELECT COUNT(*) FROM events").fetchone()[0]
        if count == 0:
            con.executemany("""INSERT INTO events
                (title,category,event_date,event_time,venue,description,capacity)
                VALUES (?,?,?,?,?,?,?)""", [
                ("TechFest 2026", "Technology", "2026-12-05", "10:00", "Main Auditorium",
                 "A day of coding, innovation, project showcases and tech talks.", 150),
                ("Cultural Night", "Cultural", "2026-12-12", "17:00", "Open Air Stage",
                 "Music, dance, performances and student talent from across campus.", 250),
                ("Business Quiz", "Academic", "2026-12-18", "11:00", "Seminar Hall",
                 "Test your knowledge of business, startups and current affairs.", 80)
            ])

def admin_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if not session.get("admin"):
            return redirect(url_for("admin_login"))
        return fn(*args, **kwargs)
    return wrapped

@app.route("/")
def home():
    with db() as con:
        events = con.execute("""SELECT e.*, (SELECT COUNT(*) FROM registrations r
            WHERE r.event_id=e.id) AS registered FROM events e ORDER BY event_date, event_time""").fetchall()
    return render_template("index.html", events=events)

@app.route("/event/<int:event_id>")
def event_detail(event_id):
    with db() as con:
        event = con.execute("""SELECT e.*, (SELECT COUNT(*) FROM registrations r
            WHERE r.event_id=e.id) AS registered FROM events e WHERE id=?""", (event_id,)).fetchone()
    if not event: abort(404)
    return render_template("event.html", event=event)

@app.route("/register/<int:event_id>", methods=["POST"])
def register(event_id):
    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip().lower()
    phone = request.form.get("phone", "").strip()
    student_id = request.form.get("student_id", "").strip()
    if not all([name, email, phone, student_id]) or "@" not in email:
        flash("Please fill all fields with valid details.", "error")
        return redirect(url_for("event_detail", event_id=event_id))
    with db() as con:
        event = con.execute("SELECT * FROM events WHERE id=?", (event_id,)).fetchone()
        if not event: abort(404)
        registered = con.execute("SELECT COUNT(*) FROM registrations WHERE event_id=?", (event_id,)).fetchone()[0]
        duplicate = con.execute("SELECT id FROM registrations WHERE event_id=? AND email=?", (event_id,email)).fetchone()
        if duplicate:
            flash("This email is already registered for this event.", "error")
        elif registered >= event["capacity"]:
            flash("Sorry, this event is full.", "error")
        else:
            con.execute("INSERT INTO registrations(event_id,name,email,phone,student_id) VALUES(?,?,?,?,?)",
                        (event_id,name,email,phone,student_id))
            flash("Registration successful! Your details have been saved.", "success")
    return redirect(url_for("event_detail", event_id=event_id))

@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        username = request.form.get("username", "")
        password = request.form.get("password", "")
        # For local demo only, default is admin / EventAdmin123!
        valid = (username == ADMIN_USER and (
            check_password_hash(ADMIN_PASSWORD_HASH, password) if ADMIN_PASSWORD_HASH
            else password == "EventAdmin123!"
        ))
        if valid:
            session["admin"] = True
            return redirect(url_for("admin_dashboard"))
        flash("Incorrect username or password.", "error")
    return render_template("login.html")

@app.route("/admin/logout")
def admin_logout():
    session.clear()
    return redirect(url_for("home"))

@app.route("/admin")
@admin_required
def admin_dashboard():
    with db() as con:
        events = con.execute("""SELECT e.*, (SELECT COUNT(*) FROM registrations r
            WHERE r.event_id=e.id) AS registered FROM events e ORDER BY event_date""").fetchall()
        registrations = con.execute("""SELECT r.*, e.title AS event_title FROM registrations r
            JOIN events e ON e.id=r.event_id ORDER BY r.created_at DESC""").fetchall()
    return render_template("admin.html", events=events, registrations=registrations)

@app.route("/admin/events/add", methods=["POST"])
@admin_required
def add_event():
    fields = [request.form.get(k, "").strip() for k in
              ["title","category","event_date","event_time","venue","description","capacity"]]
    try:
        capacity = int(fields[6])
        if capacity < 1: raise ValueError()
    except ValueError:
        flash("Capacity must be a positive number.", "error")
        return redirect(url_for("admin_dashboard"))
    if not all(fields[:6]):
        flash("Please complete every event field.", "error")
        return redirect(url_for("admin_dashboard"))
    with db() as con:
        con.execute("""INSERT INTO events(title,category,event_date,event_time,venue,description,capacity)
            VALUES(?,?,?,?,?,?,?)""", (*fields[:6], capacity))
    flash("Event added successfully.", "success")
    return redirect(url_for("admin_dashboard"))

@app.route("/admin/events/delete/<int:event_id>", methods=["POST"])
@admin_required
def delete_event(event_id):
    with db() as con:
        con.execute("DELETE FROM registrations WHERE event_id=?", (event_id,))
        con.execute("DELETE FROM events WHERE id=?", (event_id,))
    flash("Event and its registrations deleted.", "success")
    return redirect(url_for("admin_dashboard"))

@app.route("/health")
def health():
    return {"status": "ok"}

@app.route("/robots.txt")
def robots():
    return "User-agent: *\nAllow: /\nSitemap: /sitemap.xml\n", 200, {"Content-Type":"text/plain"}

@app.route("/sitemap.xml")
def sitemap():
    base = request.url_root.rstrip("/")
    return render_template("sitemap.xml", base=base), 200, {"Content-Type":"application/xml"}

with app.app_context():
    init_db()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=True)
