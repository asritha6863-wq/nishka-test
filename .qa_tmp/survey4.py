import asyncio, sys, json
sys.path.insert(0, '/app/backend')
from dotenv import load_dotenv; load_dotenv('/app/backend/.env')
from database import db


async def main():
    async for s in db.proc_quote_scans.find({"$or": [{"ref_no": {"$regex": "19089"}}, {"supplier.name": {"$regex": "ultra", "$options": "i"}}]}, {"_id": 0, "scan_id": 1, "status": 1, "created_at": 1, "created_by": 1, "file.name": 1, "via": 1, "total": 1, "pr_number": 1}):
        print("SCAN", s)
    async for f in db.proc_files.find({"name": {"$regex": "error|ultra|S19089|quotation", "$options": "i"}, "at": {"$gte": "2026-11-22"}}, {"_id": 0, "file_id": 1, "name": 1, "at": 1, "uploaded_by": 1, "pr_id": 1, "deleted": 1}).sort("at", -1).limit(15):
        print("FILE", f)
    async for f in db.proc_files.find({}, {"_id": 0, "file_id": 1, "name": 1, "at": 1, "uploaded_by": 1, "pr_id": 1}).sort("at", -1).limit(12):
        sc = await db.proc_quote_scans.find_one({"file_id": f["file_id"]}, {"_id": 0, "status": 1})
        print("RECENT", f.get("at"), f.get("name"), (f.get("uploaded_by") or {}).get("employee_id"), f.get("pr_id"), "scan:", sc)
    cols = await db.list_collection_names()
    print([c for c in cols if "err" in c or "log" in c][:30])
asyncio.run(main())
