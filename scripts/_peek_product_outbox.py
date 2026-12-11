import sqlite3, json
from pathlib import Path
DB = Path(r"c:\Users\dulin\OneDrive\Documentos\Teste de monitoramento\_facial_enroll_prod\data\dulino_edge.db")
con = sqlite3.connect(DB)
print("product status", con.execute(
    "select status, event_type, count(*) from events where event_type in "
    "('class_session_upsert','session_event_upsert','session_report_snapshot','device_heartbeat') "
    "group by status, event_type order by 1,2"
).fetchall())
rows = con.execute(
    "select event_id, event_type, status, payload_json from events "
    "where status='pending' and event_type in ('session_event_upsert','session_report_snapshot') "
    "order by id desc limit 3"
).fetchall()
for eid, et, st, pj in rows:
    p = json.loads(pj)
    school = None
    if et == "session_event_upsert":
        school = (p.get("session_event") or {}).get("school_id")
    elif et == "session_report_snapshot":
        school = (p.get("snapshot") or {}).get("school_id")
    print(et, st, eid[:50], "school", school)
