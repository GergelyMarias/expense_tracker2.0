import os
import sqlite3
import psycopg2
from psycopg2.extras import RealDictCursor
from contextlib import contextmanager
from config import DATABASE_URL

# ------------------------------ [Database Connection] ------------------------------
if DATABASE_URL:
    conn = psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor)
    conn.autocommit = True
    IS_POSTGRES = True
    SQL_PLACEHOLDER = "%s"
else:
    conn = sqlite3.connect(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "local.db"), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    IS_POSTGRES = False
    SQL_PLACEHOLDER = "?"

@contextmanager
def get_cursor():
    """Cursor that commits when the block succeeds and rolls back if it raises.
    (Postgres runs in autocommit mode; SQLite needs the explicit commit, otherwise
    writes stay pending and keep the database file locked.)"""
    cur = conn.cursor()
    try:
        yield cur
        if not IS_POSTGRES:
            conn.commit()
    except Exception:
        if not IS_POSTGRES:
            conn.rollback()
        raise
    finally:
        cur.close()

# ------------------------------ [Initialize Tables] ------------------------------
def init_db():
    with get_cursor() as cur:
        if IS_POSTGRES:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS expense_record (
                    id SERIAL PRIMARY KEY,
                    date DATE NOT NULL,
                    description VARCHAR(200),
                    amount NUMERIC(10,2),
                    currency VARCHAR(3),
                    category VARCHAR(50),
                    forint NUMERIC(12,2)
                );
                CREATE TABLE IF NOT EXISTS income_record (
                    id SERIAL PRIMARY KEY,
                    date DATE NOT NULL,
                    description VARCHAR(200),
                    amount NUMERIC(10,2),
                    currency VARCHAR(3),
                    forint NUMERIC(12,2)
                );
            """)
        else:
            cur.execute("CREATE TABLE IF NOT EXISTS expense_record (id INTEGER PRIMARY KEY AUTOINCREMENT, date TEXT, description TEXT, amount REAL, currency TEXT, category TEXT, forint REAL);")
            cur.execute("CREATE TABLE IF NOT EXISTS income_record (id INTEGER PRIMARY KEY AUTOINCREMENT, date TEXT, description TEXT, amount REAL, currency TEXT, forint REAL);")

def init_targets():
    with get_cursor() as cur:
        if IS_POSTGRES:
            cur.execute("CREATE TABLE IF NOT EXISTS expense_target (id SERIAL PRIMARY KEY, month CHAR(7), category VARCHAR(50), amount NUMERIC(12,2));")
        else:
            cur.execute("CREATE TABLE IF NOT EXISTS expense_target (id INTEGER PRIMARY KEY AUTOINCREMENT, month TEXT, category TEXT, amount REAL);")

def init_money_log():
    with get_cursor() as cur:
        if IS_POSTGRES:
            cur.execute("CREATE TABLE IF NOT EXISTS money_log (id SERIAL PRIMARY KEY, date DATE NOT NULL, platform VARCHAR(100), amount NUMERIC(12,2), currency CHAR(3) DEFAULT 'HUF', liquid INTEGER DEFAULT 0, eur_rate NUMERIC(12,4), usd_rate NUMERIC(12,4), forint NUMERIC(12,2));")
        else:
            cur.execute("CREATE TABLE IF NOT EXISTS money_log (id INTEGER PRIMARY KEY AUTOINCREMENT, date TEXT NOT NULL, platform TEXT, amount REAL, currency TEXT DEFAULT 'HUF', liquid INTEGER DEFAULT 0, eur_rate REAL, usd_rate REAL, forint REAL);")

def init_portfolio():
    """portfolio_tx: one row per transaction; `type` decides which columns are used:
         fx     - currency (from), amount (from), to_currency, to_amount
         yahoo  - side, symbol, name, currency, quantity, amount (total invested / received)
         manual - side, name, currency, quantity, price, amount
         zcb    - name, currency, amount (invested), face_value, maturity
       external = 1 on a non-HUF BUY: paid with money from outside the portfolio (not from that
       currency's cash) - its cost is the amount at the HUF rate of the purchase date.
       portfolio_price: manual updates (quantity + current value -> price = value / quantity) for 'manual' securities (matched by name + currency)."""
    with get_cursor() as cur:
        if IS_POSTGRES:
            cur.execute("""CREATE TABLE IF NOT EXISTS portfolio_tx (
                id SERIAL PRIMARY KEY, date DATE NOT NULL, type VARCHAR(10) NOT NULL, side VARCHAR(4) DEFAULT 'BUY',
                symbol VARCHAR(40), name VARCHAR(200), currency CHAR(3), quantity NUMERIC(20,6), price NUMERIC(20,6),
                amount NUMERIC(20,2), to_currency CHAR(3), to_amount NUMERIC(20,2), face_value NUMERIC(20,2),
                maturity DATE, note VARCHAR(300));""")
            cur.execute("ALTER TABLE portfolio_tx ADD COLUMN IF NOT EXISTS external INTEGER DEFAULT 0;")
            cur.execute("ALTER TABLE portfolio_tx ADD COLUMN IF NOT EXISTS platform VARCHAR(100);")
            cur.execute("""CREATE TABLE IF NOT EXISTS portfolio_price (
                id SERIAL PRIMARY KEY, name VARCHAR(200) NOT NULL, currency CHAR(3) NOT NULL, date DATE NOT NULL, price NUMERIC(20,6) NOT NULL);""")
            cur.execute("ALTER TABLE portfolio_price ADD COLUMN IF NOT EXISTS quantity NUMERIC(24,8);")
            cur.execute("ALTER TABLE portfolio_price ADD COLUMN IF NOT EXISTS value NUMERIC(20,2);")
        else:
            cur.execute("""CREATE TABLE IF NOT EXISTS portfolio_tx (
                id INTEGER PRIMARY KEY AUTOINCREMENT, date TEXT NOT NULL, type TEXT NOT NULL, side TEXT DEFAULT 'BUY',
                symbol TEXT, name TEXT, currency TEXT, quantity REAL, price REAL,
                amount REAL, to_currency TEXT, to_amount REAL, face_value REAL,
                maturity TEXT, note TEXT);""")
            cur.execute("PRAGMA table_info(portfolio_tx)")
            have = [r[1] for r in cur.fetchall()]
            if "external" not in have:
                cur.execute("ALTER TABLE portfolio_tx ADD COLUMN external INTEGER DEFAULT 0;")
            if "platform" not in have:
                cur.execute("ALTER TABLE portfolio_tx ADD COLUMN platform TEXT;")
            cur.execute("""CREATE TABLE IF NOT EXISTS portfolio_price (
                id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, currency TEXT NOT NULL, date TEXT NOT NULL, price REAL NOT NULL);""")
            cur.execute("PRAGMA table_info(portfolio_price)")
            have = [r[1] for r in cur.fetchall()]
            for col in ("quantity", "value"):
                if col not in have:
                    cur.execute(f"ALTER TABLE portfolio_price ADD COLUMN {col} REAL;")

# ------------------------------ [Gift: massage tickets] ------------------------------
def init_gift():
    """gift_ticket: massage tickets on the Gift page (minutes, comma-separated body parts,
       Hungarian message, expiry date, status available/used). Seeded with 54 tickets once."""
    with get_cursor() as cur:
        if IS_POSTGRES:
            cur.execute("""CREATE TABLE IF NOT EXISTS gift_ticket (
                id SERIAL PRIMARY KEY, minutes INTEGER NOT NULL, parts VARCHAR(100) NOT NULL, title VARCHAR(150) NOT NULL,
                message VARCHAR(500), expires DATE NOT NULL, status VARCHAR(20) DEFAULT 'available', used_at TIMESTAMP);""")
        else:
            cur.execute("""CREATE TABLE IF NOT EXISTS gift_ticket (
                id INTEGER PRIMARY KEY AUTOINCREMENT, minutes INTEGER NOT NULL, parts TEXT NOT NULL, title TEXT NOT NULL,
                message TEXT, expires TEXT NOT NULL, status TEXT DEFAULT 'available', used_at TEXT);""")
        import gift_service
        gift_service.seed_if_empty(cur)

# ------------------------------ [Grid cell comments] ------------------------------
def init_comments():
    """cell_comment: free-text note on one cell of a month grid (Targets / CashFlow).
       Kept apart from the value tables because saving a cell deletes and re-inserts its rows."""
    with get_cursor() as cur:
        if IS_POSTGRES:
            cur.execute("""CREATE TABLE IF NOT EXISTS cell_comment (
                id SERIAL PRIMARY KEY, grid VARCHAR(30) NOT NULL, label VARCHAR(200) NOT NULL, period CHAR(7) NOT NULL,
                text TEXT NOT NULL, updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, UNIQUE (grid, label, period));""")
        else:
            cur.execute("""CREATE TABLE IF NOT EXISTS cell_comment (
                id INTEGER PRIMARY KEY AUTOINCREMENT, grid TEXT NOT NULL, label TEXT NOT NULL, period TEXT NOT NULL,
                text TEXT NOT NULL, updated_at TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE (grid, label, period));""")

# ------------------------------ [Initialize All Tables] ------------------------------
# Tables: expense_record, income_record, expense_target, money_log, portfolio_tx, portfolio_price, gift_ticket, cell_comment
def init_all():
    init_db()
    init_targets()
    init_money_log()
    init_portfolio()
    init_gift()
    init_comments()
    if not IS_POSTGRES:
        conn.commit()

# ------------------------------ [Core Logic Functions] ------------------------------
def get_categories_for_month(month):
    with get_cursor() as cur:
        cur.execute(f"SELECT * FROM expense_target WHERE month={SQL_PLACEHOLDER} ORDER BY amount DESC", (month,))
        return cur.fetchall()


def get_monthly_records(month_str, table_name):
    date_clause = "to_char(date, 'YYYY-MM') = %s" if IS_POSTGRES else "strftime('%Y-%m', date) = ?"
    with get_cursor() as cur:
        cur.execute(f"SELECT * FROM {table_name} WHERE {date_clause} ORDER BY date DESC", (month_str,))
        return cur.fetchall()


def get_summary(from_date, to_date):
    month_str = from_date[:7]
    date_clause = "to_char(date, 'YYYY-MM') = %s" if IS_POSTGRES else "strftime('%Y-%m', date) = ?"
    with get_cursor() as cur:
        cur.execute(f"SELECT category, SUM(amount) AS target FROM expense_target WHERE month = {SQL_PLACEHOLDER} GROUP BY category", (month_str,))
        targets = {r["category"]: float(r["target"]) for r in cur.fetchall()}
        cur.execute(f"SELECT category, SUM(forint) AS spent FROM expense_record WHERE {date_clause} GROUP BY category", (month_str,))
        spent = {r["category"]: float(r["spent"]) for r in cur.fetchall() if r["spent"]}
    
    rows = []
    t_t = t_s = t_r = 0.0
    all_categories = sorted(set(targets.keys()) | set(spent.keys()))
    for cat in all_categories:
        target, s = targets.get(cat, 0.0), spent.get(cat, 0.0)
        r = target - s
        rows.append({"category": cat, "target": round(target,2), "spent": round(s,2), "remaining": round(r,2)})
        t_t += target; t_s += s; t_r += r
    return {"rows": rows, "total": {"target": t_t, "spent": t_s, "remaining": t_r}}

def save_money_logs(selected_date, eur_rate, usd_rate, rows):
    formatted_date = selected_date.replace('.', '-')
    try:
        e_rate = float(eur_rate) if eur_rate else 1.0
        u_rate = float(usd_rate) if usd_rate else 1.0
    except (ValueError, TypeError):
        e_rate, u_rate = 1.0, 1.0

    with get_cursor() as cur:
        cur.execute(f"DELETE FROM money_log WHERE date = {SQL_PLACEHOLDER}", (formatted_date,))
        for row in rows:
            try:
                amt = float(row['amount']) if row['amount'] else 0.0
            except (ValueError, TypeError):
                amt = 0.0
                
            curr = row['currency']
            f_val = amt * (e_rate if curr == 'EUR' else u_rate if curr == 'USD' else 1.0)
            
            cur.execute(f"""
                INSERT INTO money_log 
                (date, platform, amount, currency, liquid, eur_rate, usd_rate, forint) 
                VALUES ({SQL_PLACEHOLDER},{SQL_PLACEHOLDER},{SQL_PLACEHOLDER},{SQL_PLACEHOLDER},{SQL_PLACEHOLDER},{SQL_PLACEHOLDER},{SQL_PLACEHOLDER},{SQL_PLACEHOLDER})
            """, (formatted_date, row['platform'], amt, curr, int(row['liquid']), e_rate, u_rate, f_val))
    return True

# ------------------------------ [CRUD Operations] ------------------------------
def month_start(d):
    """income_record is tracked per month only: any date becomes the 1st of its month (YYYY-MM-01)."""
    return str(d)[:7] + "-01"

def add_record(table, data):
    if table == "income":
        sql = f"INSERT INTO income_record (date, description, amount, currency, forint) VALUES ({SQL_PLACEHOLDER},{SQL_PLACEHOLDER},{SQL_PLACEHOLDER},{SQL_PLACEHOLDER},{SQL_PLACEHOLDER})"
        params = (month_start(data['date']), data['description'], data['amount'], data['currency'], data['forint'])
    else:
        sql = f"INSERT INTO expense_record (date, description, amount, currency, category, forint) VALUES ({SQL_PLACEHOLDER},{SQL_PLACEHOLDER},{SQL_PLACEHOLDER},{SQL_PLACEHOLDER},{SQL_PLACEHOLDER},{SQL_PLACEHOLDER})"
        params = (data['date'], data['description'], data['amount'], data['currency'], data['category'], data['forint'])
    with get_cursor() as cur:
        cur.execute(sql, params)

def update_record(table, record_id, data):
    with get_cursor() as cur:
        if table == "income":
            cur.execute(f"UPDATE income_record SET date={SQL_PLACEHOLDER}, description={SQL_PLACEHOLDER}, amount={SQL_PLACEHOLDER}, currency={SQL_PLACEHOLDER}, forint={SQL_PLACEHOLDER} WHERE id={SQL_PLACEHOLDER}", 
                        (month_start(data['date']), data['description'], data['amount'], data['currency'], data['forint'], record_id))
        else:
            cur.execute(f"UPDATE expense_record SET date={SQL_PLACEHOLDER}, description={SQL_PLACEHOLDER}, amount={SQL_PLACEHOLDER}, currency={SQL_PLACEHOLDER}, category={SQL_PLACEHOLDER}, forint={SQL_PLACEHOLDER} WHERE id={SQL_PLACEHOLDER}", 
                        (data['date'], data['description'], data['amount'], data['currency'], data['category'], data['forint'], record_id))

def delete_record(table, record_id):
    with get_cursor() as cur:
        cur.execute(f"DELETE FROM {table}_record WHERE id={SQL_PLACEHOLDER}", (record_id,))

def get_single_record(table, record_id):
    with get_cursor() as cur:
        cur.execute(f"SELECT * FROM {table}_record WHERE id={SQL_PLACEHOLDER}", (record_id,))
        return cur.fetchone()
