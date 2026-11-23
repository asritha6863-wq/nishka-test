import asyncio, os, sys, json, time, subprocess, requests
sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv
load_dotenv("/app/backend/.env")
from motor.motor_asyncio import AsyncIOMotorClient
B = "https://nishka-one-preview-5.preview.emergentagent.com"
T = open("/tmp/tok583").read().strip()
H = {"Authorization": f"Bearer {T}"}


def cat():
    cs = requests.get(f"{B}/api/procurement/categories?include_inactive=true", headers=H, timeout=60).json()
    cs = cs if isinstance(cs, list) else cs["categories"]
    return next(c for c in cs if c["category_id"] == "gold_stock")


async def dbcheck():
    db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    print("flag", await db.proc_flags.find_one({"_id": "pt583_gold_ornaments"}))
    a = await db.proc_audit.find({"action": "category_updated", "entity_id": "gold_stock"}, {"_id": 0}).sort("at", -1).to_list(3) if "proc_audit" in await db.list_collection_names() else []
    print("audit", a)
    names = [n for n in await db.list_collection_names() if "audit" in n]
    print("audit colls", names)
    for n in names:
        x = await db[n].find({"$or": [{"entity_id": "gold_stock"}, {"target_id": "gold_stock"}]}, {"_id": 0}).to_list(5)
        if x:
            print(n, x)

asyncio.run(dbcheck())
g = cat()
orig = {k: g.get(k) for k in ("name", "is_active", "owner_ids", "po_issuer_ids", "po_checked_by_id")}
print("orig", orig)
r = requests.put(f"{B}/api/procurement/categories/gold_stock", headers=H, json={"name": "Gold Ornaments QA583"}, timeout=60)
print("put", r.status_code, r.json().get("name") if r.ok else r.text[:200])
subprocess.run(["sudo", "supervisorctl", "restart", "backend"])
for i in range(40):
    time.sleep(5)
    try:
        if requests.get(f"{B}/api/procurement/categories?include_inactive=true", headers=H, timeout=30).status_code == 200:
            break
    except Exception:
        pass
after = cat()
print("after restart", after["name"], after["is_active"], after["owner_ids"], after["po_issuer_ids"])
r = requests.put(f"{B}/api/procurement/categories/gold_stock", headers=H, json={"name": "Gold Ornaments"}, timeout=60)
print("restore", r.status_code)
g2 = cat()
print("final", {k: g2.get(k) for k in orig}, {k: g2.get(k) for k in orig} == orig)
