from flask import Flask, request, jsonify
from flask_cors import CORS
import sqlite3, csv, io
from datetime import date

app = Flask(__name__)
CORS(app)
DB = "fintrack.db"

def connect():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    return con

def init_db():
    with connect() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS transactions(
            id INTEGER PRIMARY KEY AUTOINCREMENT, date TEXT NOT NULL,
            description TEXT NOT NULL, amount REAL NOT NULL,
            type TEXT NOT NULL CHECK(type IN ('income','expense')),
            category TEXT NOT NULL)""")
        con.execute("""CREATE TABLE IF NOT EXISTS budgets(
            id INTEGER PRIMARY KEY AUTOINCREMENT, category TEXT UNIQUE,
            amount REAL NOT NULL)""")
        if con.execute("SELECT COUNT(*) FROM transactions").fetchone()[0] == 0:
            samples = [
              (date.today().isoformat(),"Monthly salary",42000,"income","Salary"),
              (date.today().isoformat(),"Groceries",2450,"expense","Food"),
              (date.today().isoformat(),"Internet bill",899,"expense","Bills"),
              (date.today().isoformat(),"Freelance work",6500,"income","Freelance"),
              (date.today().isoformat(),"Transport",1200,"expense","Transport"),
              (date.today().isoformat(),"Coffee & dining",780,"expense","Food")]
            con.executemany("INSERT INTO transactions(date,description,amount,type,category) VALUES(?,?,?,?,?)", samples)
        if con.execute("SELECT COUNT(*) FROM budgets").fetchone()[0] == 0:
            con.executemany("INSERT INTO budgets(category,amount) VALUES(?,?)",
                [("Food",6000),("Bills",3000),("Transport",2500),("Shopping",4000),("Health",2000)])

def rowdict(r): return dict(r)

@app.get("/api/health")
def health(): return jsonify(status="success", message="FinTrack AI backend is running")

@app.get("/api/transactions")
def transactions():
    with connect() as con:
        rows = con.execute("SELECT * FROM transactions ORDER BY date DESC,id DESC").fetchall()
    return jsonify([rowdict(r) for r in rows])

@app.post("/api/transactions")
def add_transaction():
    d = request.get_json(force=True)
    try:
        dt, desc, amount = d["date"], d["description"].strip(), float(d["amount"])
        typ, cat = d["type"], d.get("category","Other").strip() or "Other"
        if not desc or amount <= 0 or typ not in ("income","expense"): raise ValueError()
    except Exception:
        return jsonify(error="Enter a valid date, description, positive amount and type."), 400
    with connect() as con:
        cur = con.execute("INSERT INTO transactions(date,description,amount,type,category) VALUES(?,?,?,?,?)",(dt,desc,amount,typ,cat))
        item = con.execute("SELECT * FROM transactions WHERE id=?",(cur.lastrowid,)).fetchone()
    return jsonify(rowdict(item)), 201

@app.delete("/api/transactions/<int:tid>")
def delete_transaction(tid):
    with connect() as con: cur = con.execute("DELETE FROM transactions WHERE id=?",(tid,))
    return (jsonify(deleted=True),200) if cur.rowcount else (jsonify(error="Not found"),404)

@app.get("/api/summary")
def summary():
    month = request.args.get("month", date.today().strftime("%Y-%m"))
    with connect() as con:
        rows = con.execute("SELECT * FROM transactions WHERE substr(date,1,7)=? ORDER BY date",(month,)).fetchall()
    items = [rowdict(r) for r in rows]
    income = sum(x["amount"] for x in items if x["type"]=="income")
    expense = sum(x["amount"] for x in items if x["type"]=="expense")
    cats = {}
    for x in items:
        if x["type"]=="expense": cats[x["category"]] = cats.get(x["category"],0)+x["amount"]
    return jsonify(month=month,income=income,expenses=expense,balance=income-expense,
                   savings_rate=round((income-expense)/income*100,1) if income else 0,
                   categories=[{"name":k,"value":v} for k,v in cats.items()],transactions=items)

@app.get("/api/budgets")
def get_budgets():
    month = request.args.get("month",date.today().strftime("%Y-%m"))
    with connect() as con:
        budgets = con.execute("SELECT * FROM budgets ORDER BY category").fetchall()
        spent = con.execute("SELECT category,SUM(amount) total FROM transactions WHERE type='expense' AND substr(date,1,7)=? GROUP BY category",(month,)).fetchall()
    spent_map = {r["category"]:r["total"] for r in spent}
    return jsonify([{"id":b["id"],"category":b["category"],"amount":b["amount"],"spent":spent_map.get(b["category"],0)} for b in budgets])

@app.post("/api/budgets")
def save_budget():
    d=request.get_json(force=True)
    try: cat=d["category"].strip(); amount=float(d["amount"]); assert cat and amount>0
    except Exception: return jsonify(error="Enter a category and positive budget."),400
    with connect() as con:
        con.execute("INSERT INTO budgets(category,amount) VALUES(?,?) ON CONFLICT(category) DO UPDATE SET amount=excluded.amount",(cat,amount))
    return jsonify(saved=True)

@app.post("/api/import")
def import_csv():
    f=request.files.get("file")
    if not f: return jsonify(error="Choose a CSV file."),400
    try:
        reader=csv.DictReader(io.StringIO(f.stream.read().decode("utf-8-sig")))
        required={"date","description","amount","type"}
        if not required.issubset(set(reader.fieldnames or [])): raise ValueError("CSV needs date,description,amount,type columns.")
        rows=[]
        for r in reader:
            typ=r["type"].strip().lower(); amount=float(r["amount"])
            if typ not in ("income","expense") or amount<=0: continue
            rows.append((r["date"],r["description"],amount,typ,(r.get("category") or "Other").strip() or "Other"))
        with connect() as con: con.executemany("INSERT INTO transactions(date,description,amount,type,category) VALUES(?,?,?,?,?)",rows)
        return jsonify(imported=len(rows))
    except Exception as e: return jsonify(error=str(e)),400

@app.get("/api/insights")
def insights():
    s=summary().json
    notes=[]
    if s["income"] and s["expenses"] > s["income"]*.7: notes.append("Your expenses are above 70% of income. Review flexible spending.")
    if s["balance"] < 0: notes.append("Your spending is higher than income this month. Prioritize essential expenses.")
    if s["categories"]:
        top=max(s["categories"],key=lambda x:x["value"])
        notes.append(f"{top['name']} is your highest spending category at ₹{top['value']:,.0f}.")
    if not notes: notes.append("Your spending looks manageable. Keep recording transactions to build a useful trend.")
    return jsonify(insights=notes,disclaimer="These are simple, rule-based observations, not professional financial advice.")

if __name__=="__main__":
    init_db()
    app.run(debug=True,port=5000)
