import sqlite3,json,uuid
from pathlib import Path
DB=Path("data/technical_seo_audits.sqlite3")
def conn():
    DB.parent.mkdir(parents=True,exist_ok=True)
    c=sqlite3.connect(DB)
    c.execute("CREATE TABLE IF NOT EXISTS audits (audit_id TEXT PRIMARY KEY,site TEXT,created_at TEXT,status TEXT,pages INTEGER,payload TEXT)")
    return c
def save_audit(site,payload):
    aid=str(uuid.uuid4())[:8]
    with conn() as c:
        c.execute("INSERT INTO audits VALUES (?,?,?,?,?,?)",(aid,site,payload["crawl"]["crawled_at"],payload["summary"]["overall_status"],len(payload["crawl"]["pages"]),json.dumps(payload,default=str)))
    return aid
def load_history():
    with conn() as c: rows=c.execute("SELECT audit_id,site,created_at,status,pages FROM audits ORDER BY created_at DESC").fetchall()
    return [dict(zip(["audit_id","site","created_at","status","pages"],r)) for r in rows]
def load_audit(aid):
    with conn() as c: row=c.execute("SELECT payload FROM audits WHERE audit_id=?",(aid,)).fetchone()
    return json.loads(row[0]) if row else None
