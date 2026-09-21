#!/usr/bin/env python3
"""pt.282 — Copy the Nishka One database from one MongoDB Atlas cluster to another.

Why: the backend (Render) and the cluster (AWS Mumbai) sit in different regions. Each
connection streams only ~65-95 KB/s across that distance, so the whole app waits on the
network. Atlas clusters cannot be moved between regions on the shared tiers, so we create
a new cluster in the backend's region and copy everything across.

Usage
-----
  # 1. see what would be copied (no writes)
  python scripts/migrate_atlas_region.py --source "$OLD_URI" --target "$NEW_URI" --db nishka_production --dry-run

  # 2. copy everything (collections + indexes), verify counts
  python scripts/migrate_atlas_region.py --source "$OLD_URI" --target "$NEW_URI" --db nishka_production

  # 3. re-run after a freeze to pick up rows written since step 2 (upsert by _id, idempotent)
  python scripts/migrate_atlas_region.py --source "$OLD_URI" --target "$NEW_URI" --db nishka_production

Options: --collections a,b,c  (subset) · --drop (drop each target collection first) ·
         --workers N (parallel collections, default 6 — parallel connections multiply the
         per-connection throughput ceiling) · --batch N (docs per insert, default 1000)

Needs: pip install pymongo  (already in backend/requirements.txt)
"""
import argparse
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from pymongo import MongoClient, ReplaceOne
from pymongo.errors import BulkWriteError


def copy_collection(src_uri, dst_uri, db_name, name, batch, drop):
    src = MongoClient(src_uri)[db_name][name]
    dst = MongoClient(dst_uri)[db_name][name]
    t0 = time.time()
    if drop:
        dst.drop()
    copied = 0
    ops = []
    for doc in src.find({}, batch_size=batch):
        ops.append(ReplaceOne({"_id": doc["_id"]}, doc, upsert=True))
        if len(ops) >= batch:
            _flush(dst, ops)
            copied += len(ops)
            ops = []
    if ops:
        _flush(dst, ops)
        copied += len(ops)
    # indexes (skip the automatic _id index)
    idx_created = 0
    for iname, spec in src.index_information().items():
        if iname == "_id_":
            continue
        keys = spec["key"]
        opts = {k: v for k, v in spec.items() if k not in ("key", "v", "ns")}
        try:
            dst.create_index(keys, name=iname, **opts)
            idx_created += 1
        except Exception as e:  # noqa: BLE001
            print(f"  ! index {name}.{iname}: {e}", file=sys.stderr)
    src_n, dst_n = src.estimated_document_count(), dst.estimated_document_count()
    return {"name": name, "copied": copied, "indexes": idx_created, "src": src_n, "dst": dst_n,
            "ok": src_n == dst_n, "seconds": round(time.time() - t0, 1)}


def _flush(dst, ops):
    try:
        dst.bulk_write(ops, ordered=False)
    except BulkWriteError as e:
        # duplicate-key noise on re-runs is fine (ReplaceOne+upsert is idempotent)
        real = [w for w in e.details.get("writeErrors", []) if w.get("code") != 11000]
        if real:
            raise


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", required=True, help="current cluster connection string")
    ap.add_argument("--target", required=True, help="new cluster connection string (same region as the backend)")
    ap.add_argument("--db", default="nishka_production")
    ap.add_argument("--collections", default="", help="comma-separated subset")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--drop", action="store_true", help="drop each target collection before copying")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--batch", type=int, default=1000)
    a = ap.parse_args()

    if a.source == a.target:
        sys.exit("source and target are the same cluster")
    src_db = MongoClient(a.source)[a.db]
    dst_client = MongoClient(a.target)
    dst_client.admin.command("ping")
    print(f"target reachable: {dst_client.address}")
    names = sorted(n for n in src_db.list_collection_names() if not n.startswith("system."))
    if a.collections:
        wanted = {c.strip() for c in a.collections.split(",") if c.strip()}
        names = [n for n in names if n in wanted]
    stats = src_db.command("dbStats")
    print(f"source {a.db}: {len(names)} collections · {stats.get('objects', 0):,} docs · {stats.get('dataSize', 0) / 1e6:.1f} MB data")

    if a.dry_run:
        for n in names:
            print(f"  {n:45s} {src_db[n].estimated_document_count():>8,} docs")
        print("dry run — nothing written")
        return

    t0 = time.time()
    results = []
    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        futs = {ex.submit(copy_collection, a.source, a.target, a.db, n, a.batch, a.drop): n for n in names}
        for f in as_completed(futs):
            r = f.result()
            results.append(r)
            flag = "OK " if r["ok"] else "!! "
            print(f"  {flag}{r['name']:45s} {r['copied']:>8,} copied  src={r['src']:,} dst={r['dst']:,}  idx={r['indexes']}  {r['seconds']}s")
    bad = [r for r in results if not r["ok"]]
    print(f"\ndone in {time.time() - t0:.0f}s · {len(results)} collections · {sum(r['copied'] for r in results):,} docs")
    if bad:
        print(f"COUNT MISMATCH in {len(bad)} collection(s): {', '.join(r['name'] for r in bad)} — re-run the script (idempotent) or check for writes during the copy.")
        sys.exit(1)
    print("all counts match — point MONGO_URL at the new cluster and redeploy.")


if __name__ == "__main__":
    main()
