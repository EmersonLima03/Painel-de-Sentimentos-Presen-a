from pathlib import Path
import hashlib

env = Path(r"c:\Users\dulin\OneDrive\Documentos\Teste de monitoramento\Presenca\.env").read_text(
    encoding="utf-8"
)
vals = {}
for line in env.splitlines():
    line = line.strip()
    if not line or line.startswith("#") or "=" not in line:
        continue
    k, v = line.split("=", 1)
    vals[k.strip()] = v.strip().strip('"').strip("'")

tok = vals.get("DEVICE_TOKEN", "")
print("DEVICE_TOKEN_set", bool(tok), "len", len(tok), "prefix", tok[:4] if tok else None)
print("DEVICE_TOKEN_HASH", hashlib.sha256(tok.encode("utf-8")).hexdigest())
print("DEVICE_ID", vals.get("DEVICE_ID"))
print("CLOUD_ORG", vals.get("CLOUD_ORGANIZATION_ID"))
print("CLOUD_SCHOOL", vals.get("CLOUD_SCHOOL_ID"))
print("INGEST_HOST", (vals.get("SUPABASE_INGEST_URL") or "").split("/")[2] if vals.get("SUPABASE_INGEST_URL") else None)
