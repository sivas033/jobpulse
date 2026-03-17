from flask import Flask, render_template, request, jsonify, session, redirect
import os
from werkzeug.security import generate_password_hash, check_password_hash
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-only-change-me")

# Local fallbacks (dev only). Production should use DATABASE_URL (Postgres).
BASE = os.path.dirname(os.path.abspath(__file__))
JOBS_DB    = os.path.join(BASE, "data", "jobs.db")
USERS_DB   = os.path.join(BASE, "data", "users.db")
TRACKER_DB = os.path.join(BASE, "data", "tracker.db")

def _sqlite_url(path: str) -> str:
    return f"sqlite:///{path}"

def get_engine(db_kind: str) -> Engine:
    """
    db_kind: 'app' (users+tracker) or 'jobs'
    """
    db_url = os.environ.get("DATABASE_URL")
    if db_url:
        # Some providers supply postgres://; SQLAlchemy expects postgresql://
        if db_url.startswith("postgres://"):
            db_url = "postgresql://" + db_url[len("postgres://"):]
        return create_engine(db_url, pool_pre_ping=True)

    # Dev fallback: separate sqlite files (previous behavior)
    if db_kind == "jobs":
        return create_engine(_sqlite_url(JOBS_DB), future=True)
    if db_kind == "app":
        # keep users+tracker separate like before, but via sqlite engine isn't possible with one URL
        # so we fall back to users.db for auth and tracker.db for tracker using per-call engines below
        return create_engine(_sqlite_url(USERS_DB), future=True)
    raise ValueError("Unknown db_kind")

def query(engine: Engine, sql: str, params=None, one: bool = False):
    params = params or {}
    with engine.begin() as conn:
        res = conn.execute(text(sql), params)
        try:
            rows = res.mappings().all()
        except Exception:
            rows = []
    if one:
        return dict(rows[0]) if rows else None
    return [dict(r) for r in rows]

def login_required(f):
    from functools import wraps
    @wraps(f)
    def dec(*a, **kw):
        if "user" not in session: return redirect("/login")
        return f(*a, **kw)
    return dec

# ── Auth helpers ──────────────────────────────────────────────────────────────
def hash_pw(p: str) -> str:
    return generate_password_hash(p)

def init_users():
    engine = get_engine("app")
    query(
        engine,
        """
        CREATE TABLE IF NOT EXISTS users (
          id INTEGER PRIMARY KEY GENERATED ALWAYS AS IDENTITY,
          username TEXT UNIQUE NOT NULL,
          email TEXT UNIQUE NOT NULL,
          password_hash TEXT NOT NULL,
          created TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """,
    )

def init_tracker():
    engine = get_engine("app")
    query(
        engine,
        """
        CREATE TABLE IF NOT EXISTS apps (
          id INTEGER PRIMARY KEY GENERATED ALWAYS AS IDENTITY,
          username TEXT NOT NULL,
          title TEXT,
          company TEXT,
          url TEXT,
          status TEXT DEFAULT 'Saved',
          notes TEXT,
          date TEXT,
          added TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """,
    )

def init_jobs():
    engine = get_engine("jobs")
    query(
        engine,
        """
        CREATE TABLE IF NOT EXISTS jobs (
          id TEXT PRIMARY KEY,
          source TEXT,
          title TEXT,
          company TEXT,
          location TEXT,
          tags TEXT,
          salary_min DOUBLE PRECISION,
          salary_max DOUBLE PRECISION,
          salary_avg DOUBLE PRECISION,
          url TEXT,
          date_posted TIMESTAMP,
          scraped_at TEXT,
          job_level TEXT,
          category TEXT,
          year_month TEXT
        )
        """,
    )

# ── Pages ─────────────────────────────────────────────────────────────────────
@app.route("/")
def index(): return redirect("/login" if "user" not in session else "/dashboard")

@app.route("/login")
def login(): return render_template("login.html")

@app.route("/dashboard")
@login_required
def dashboard(): return render_template("dashboard.html", user=session["user"])

@app.route("/search")
@login_required
def search(): return render_template("search.html", user=session["user"])

@app.route("/tracker")
@login_required
def tracker(): return render_template("tracker.html", user=session["user"])

@app.route("/logout")
def logout(): session.clear(); return redirect("/login")

# ── Auth API ──────────────────────────────────────────────────────────────────
@app.route("/api/login", methods=["POST"])
def api_login():
    init_users()
    d = request.json
    engine = get_engine("app")
    row = query(
        engine,
        "SELECT username, password_hash FROM users WHERE username=:u",
        {"u": d.get("username", "")},
        one=True,
    )
    if row and check_password_hash(row["password_hash"], d.get("password", "")):
        session["user"] = row["username"]
        return jsonify({"ok": True})
    return jsonify({"ok": False, "error": "Invalid username or password."})

@app.route("/api/register", methods=["POST"])
def api_register():
    init_users()
    d = request.json
    if d["password"] != d["confirm"]: return jsonify({"ok": False, "error": "Passwords do not match."})
    if len(d["username"]) < 3: return jsonify({"ok": False, "error": "Username too short."})
    if len(d["password"]) < 6: return jsonify({"ok": False, "error": "Password too short."})
    try:
        engine = get_engine("app")
        query(
            engine,
            "INSERT INTO users (username,email,password_hash) VALUES (:u,:e,:p)",
            {"u": d["username"], "e": d["email"], "p": hash_pw(d["password"])},
        )
        return jsonify({"ok": True})
    except: return jsonify({"ok": False, "error": "Username or email already exists."})

# ── Dashboard API ─────────────────────────────────────────────────────────────
@app.route("/api/stats")
@login_required
def api_stats():
    init_jobs()
    loc = request.args.get("location","")
    cat = request.args.get("category","")
    conds=[]; params=[]
    if loc: conds.append("location ILIKE :loc"); params.append(("loc", f"%{loc}%"))
    if cat: conds.append("category=:cat"); params.append(("cat", cat))
    w = "WHERE "+" AND ".join(conds) if conds else ""
    sal_w = ("WHERE salary_avg IS NOT NULL AND " + " AND ".join(conds)) if conds else "WHERE salary_avg IS NOT NULL"
    engine = get_engine("jobs")
    p = dict(params)
    return jsonify({
        "total":     query(engine, f"SELECT COUNT(*) c FROM jobs {w}", p, one=True)["c"],
        "companies": query(engine, f"SELECT COUNT(DISTINCT company) c FROM jobs {w}", p, one=True)["c"],
        "locations": query(engine, f"SELECT COUNT(DISTINCT location) c FROM jobs {w}", p, one=True)["c"],
        "avg_salary": query(engine, f"SELECT AVG(salary_avg) s FROM jobs {sal_w}", p, one=True)["s"]
    })

def chart_query(sql, params=()):
    init_jobs()
    engine = get_engine("jobs")
    return query(engine, sql, params or {})

@app.route("/api/chart/category")
@login_required
def chart_cat():
    loc = request.args.get("location","")
    w = "WHERE location ILIKE :loc" if loc else ""
    p = {"loc": f"%{loc}%"} if loc else {}
    return jsonify(chart_query(f"SELECT category, COUNT(*) count FROM jobs {w} GROUP BY category ORDER BY count DESC", p))

@app.route("/api/chart/level")
@login_required
def chart_lvl():
    loc = request.args.get("location","")
    w = "WHERE location ILIKE :loc" if loc else ""
    p = {"loc": f"%{loc}%"} if loc else {}
    return jsonify(chart_query(f"SELECT job_level, COUNT(*) count FROM jobs {w} GROUP BY job_level ORDER BY count DESC", p))

@app.route("/api/chart/companies")
@login_required
def chart_cos():
    loc = request.args.get("location","")
    w = "WHERE location ILIKE :loc" if loc else ""
    p = {"loc": f"%{loc}%"} if loc else {}
    return jsonify(chart_query(f"SELECT company, COUNT(*) count FROM jobs {w} GROUP BY company ORDER BY count DESC LIMIT 10", p))

@app.route("/api/chart/source")
@login_required
def chart_src():
    return jsonify(chart_query("SELECT source, COUNT(*) count FROM jobs GROUP BY source ORDER BY count DESC"))

@app.route("/api/chart/skills")
@login_required
def chart_skills():
    loc = request.args.get("location","")
    w = "AND location ILIKE :loc" if loc else ""
    p = {"loc": f"%{loc}%"} if loc else {}
    rows = chart_query(f"SELECT tags FROM jobs WHERE tags!='' {w}", p)
    from collections import Counter
    tags = []
    for r in rows: tags += [t.strip() for t in r["tags"].split(",") if t.strip()]
    return jsonify([{"skill":k,"count":v} for k,v in Counter(tags).most_common(15)])

# ── Jobs API ──────────────────────────────────────────────────────────────────
@app.route("/api/jobs")
@login_required
def api_jobs():
    init_jobs()
    q=request.args.get("q",""); loc=request.args.get("location","")
    cat=request.args.get("category",""); lvl=request.args.get("level","")
    src=request.args.get("source",""); sal=request.args.get("salary","")
    page=int(request.args.get("page",1)); pp=20
    conds=[]; params=[]
    if q:
        conds.append("(title ILIKE :q OR company ILIKE :q OR tags ILIKE :q)")
        params.append(("q", f"%{q}%"))
    if loc:
        conds.append("location ILIKE :loc")
        params.append(("loc", f"%{loc}%"))
    if cat:
        conds.append("category=:cat")
        params.append(("cat", cat))
    if lvl:
        conds.append("job_level=:lvl")
        params.append(("lvl", lvl))
    if src:
        conds.append("source=:src")
        params.append(("src", src))
    if sal=="has": conds.append("salary_avg IS NOT NULL")
    elif sal=="0-50": conds.append("salary_avg BETWEEN 0 AND 50000")
    elif sal=="50-100": conds.append("salary_avg BETWEEN 50000 AND 100000")
    elif sal=="100+": conds.append("salary_avg>=100000")
    w="WHERE "+" AND ".join(conds) if conds else ""
    engine = get_engine("jobs")
    p = dict(params)
    total = query(engine, f"SELECT COUNT(*) c FROM jobs {w}", p, one=True)["c"]
    p_paged = dict(p)
    p_paged.update({"limit": pp, "offset": (page - 1) * pp})
    jobs = query(
        engine,
        f"SELECT title,company,location,category,job_level,salary_avg,tags,url,source FROM jobs {w} LIMIT :limit OFFSET :offset",
        p_paged,
    )
    cats=[r["category"] for r in query(engine,"SELECT DISTINCT category FROM jobs WHERE category IS NOT NULL ORDER BY category")]
    lvls=[r["job_level"] for r in query(engine,"SELECT DISTINCT job_level FROM jobs WHERE job_level IS NOT NULL ORDER BY job_level")]
    srcs=[r["source"] for r in query(engine,"SELECT DISTINCT source FROM jobs WHERE source IS NOT NULL ORDER BY source")]
    return jsonify({"jobs":jobs,"total":total,"page":page,"per_page":pp,"categories":cats,"levels":lvls,"sources":srcs})

# ── Tracker API ───────────────────────────────────────────────────────────────
@app.route("/api/tracker", methods=["GET"])
@login_required
def trk_get():
    init_tracker()
    u=session["user"]
    engine = get_engine("app")
    apps=query(engine,"SELECT id,title,company,url,status,notes,date,added FROM apps WHERE username=:u ORDER BY added DESC",{"u":u})
    stats={}
    for r in query(engine,"SELECT status,COUNT(*) c FROM apps WHERE username=:u GROUP BY status",{"u":u}): stats[r["status"]]=r["c"]
    return jsonify({"applications":apps,"stats":stats})

@app.route("/api/tracker", methods=["POST"])
@login_required
def trk_add():
    init_tracker(); d=request.json
    from datetime import datetime
    engine = get_engine("app")
    query(
        engine,
        "INSERT INTO apps (username,title,company,url,status,notes,date) VALUES (:u,:t,:c,:url,:s,:n,:d)",
        {
            "u": session["user"],
            "t": d.get("title",""),
            "c": d.get("company",""),
            "url": d.get("url",""),
            "s": d.get("status","Saved"),
            "n": d.get("notes",""),
            "d": datetime.now().strftime("%Y-%m-%d"),
        },
    )
    return jsonify({"ok":True})

@app.route("/api/tracker/<int:aid>", methods=["PUT"])
@login_required
def trk_update(aid):
    d=request.json
    engine = get_engine("app")
    query(engine,"UPDATE apps SET status=:s,notes=:n WHERE id=:id",{"s": d.get("status",""), "n": d.get("notes",""), "id": aid})
    return jsonify({"ok":True})

@app.route("/api/tracker/<int:aid>", methods=["DELETE"])
@login_required
def trk_delete(aid):
    engine = get_engine("app")
    query(engine,"DELETE FROM apps WHERE id=:id",{"id": aid})
    return jsonify({"ok":True})

if __name__ == "__main__":
    # Ensure required databases and tables exist before serving
    try:
        init_users()
        init_tracker()
        init_jobs()
    except Exception as e:
        print(f"DB init error: {e}")
    debug = os.environ.get("FLASK_DEBUG", "").lower() in ("1", "true", "yes", "on")
    port = int(os.environ.get("PORT", "5000"))
    host = os.environ.get("HOST", "0.0.0.0")
    print(f"✅ Starting JobPulse at http://{host}:{port}")
    app.run(debug=debug, host=host, port=port)
