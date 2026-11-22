"""pt.573 — copy the whole Nishka One database from one Atlas cluster to another (Mumbai → Frankfurt), fast and checked.
Read-only on the source. Copies every collection with its options + indexes, recreates views (e.g. `branches` on `masters`),
splits big collections into _id ranges copied in parallel, then compares document counts + index names collection by collection.

  python3 scripts/migrate_atlas_region.py --source "$OLD_URI" --target "$NEW_URI" --db nishka_production --dry-run   # plan only
  python3 scripts/migrate_atlas_region.py --source "$OLD_URI" --target "$NEW_URI" --db nishka_production --yes       # copy + verify
  python3 scripts/migrate_atlas_region.py --source "$OLD_URI" --target "$NEW_URI" --db nishka_production --verify    # verify only
Refuses to write into a target database that already has data unless --drop-target is given."""
import argparse
import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from pymongo import MongoClient
from pymongo.errors import BulkWriteError

BIG_MB = 4          # collections above this are split into ranges
RANGE_MB = 3        # roughly this much per range
BATCH = 1000
_lock = threading.Lock()
_done = {"docs": 0, "bytes": 0}


def log(*a):
    with _lock:
        print(time.strftime("%H:%M:%S"), *a, flush=True)


def pmap(fn, items, workers=16):
    with ThreadPoolExecutor(max_workers=workers) as ex:
        return list(ex.map(fn, items))


def plan(src_db):
    infos = list(src_db.list_collections())
    colls = [i for i in infos if i.get("type", "collection") == "collection" and not i["name"].startswith("system.")]
    views = [i for i in infos if i.get("type") == "view"]

    def one(c):
        try:
            s = src_db.command("collStats", c["name"])
            return c["name"], (s.get("count", 0), s.get("size", 0))
        except Exception:
            return c["name"], (src_db[c["name"]].estimated_document_count(), 0)
    return colls, views, dict(pmap(one, colls))


def ranges(coll, count, size):
    """_id boundaries for a big collection — only when every _id has the same type (range queries are type-bracketed)."""
    if size < BIG_MB * 1e6 or count < 2000:
        return [None]
    first = coll.find_one({}, {"_id": 1}, sort=[("_id", 1)])
    t = type(first["_id"]).__name__
    type_code = {"ObjectId": "objectId", "str": "string", "int": "int", "Int64": "long"}.get(t)
    if not type_code or coll.count_documents({"_id": {"$type": type_code}}) != count:
        return [None]
    parts = max(2, min(32, int(size / (RANGE_MB * 1e6)) + 1))
    step = count // parts
    bounds = []
    for k in range(1, parts):
        d = coll.find({}, {"_id": 1}).sort("_id", 1).skip(k * step).limit(1)
        d = next(iter(d), None)
        if d:
            bounds.append(d["_id"])
    edges = [None] + bounds + [None]
    out = []
    for lo, hi in zip(edges, edges[1:]):
        q = {}
        if lo is not None:
            q["$gte"] = lo
        if hi is not None:
            q["$lt"] = hi
        out.append({"_id": q} if q else {})
    return out


def copy_range(src, dst, name, flt):
    n = 0
    buf = []
    cur = src[name].find(flt or {}, batch_size=BATCH, no_cursor_timeout=False)
    for d in cur:
        buf.append(d)
        if len(buf) >= BATCH:
            n += _insert(dst[name], buf)
            buf = []
    if buf:
        n += _insert(dst[name], buf)
    with _lock:
        _done["docs"] += n
    return name, n


def _insert(coll, docs):
    try:
        coll.insert_many(docs, ordered=False, bypass_document_validation=True)
    except BulkWriteError as e:
        dup = [w for w in e.details.get("writeErrors", []) if w.get("code") != 11000]
        if dup:
            raise
    return len(docs)


def prepare(dst, c, src_db):
    opts = {k: v for k, v in (c.get("options") or {}).items() if k not in ("uuid",)}
    if c["name"] not in dst.list_collection_names():
        dst.create_collection(c["name"], **opts)
    for ix in src_db[c["name"]].list_indexes():
        if ix["name"] == "_id_":
            continue
        keys = list(ix["key"].items())
        kw = {k: v for k, v in ix.items() if k not in ("v", "key", "ns")}
        for attempt in range(3):
            try:
                dst[c["name"]].create_index(keys, **kw)
                break
            except Exception as e:  # noqa: BLE001
                if attempt == 2:
                    log("  index", c["name"], ix["name"], "failed:", str(e)[:160])
                time.sleep(1 + attempt)


def verify(src_db, dst_db, colls, views):
    def one(c):
        n = c["name"]
        a, b = src_db[n].count_documents({}), dst_db[n].count_documents({})
        ia = sorted(x["name"] for x in src_db[n].list_indexes())
        ib = sorted(x["name"] for x in dst_db[n].list_indexes())
        return None if a == b and ia == ib else {"collection": n, "source_docs": a, "target_docs": b, "missing_indexes": sorted(set(ia) - set(ib))}
    bad = [r for r in pmap(one, colls) if r]
    tv = {i["name"] for i in dst_db.list_collections() if i.get("type") == "view"}
    for v in views:
        if v["name"] not in tv:
            bad.append({"view": v["name"], "missing": True})
    return bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True)
    ap.add_argument("--target", required=True)
    ap.add_argument("--db", required=True)
    ap.add_argument("--workers", type=int, default=16)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--yes", action="store_true")
    ap.add_argument("--drop-target", action="store_true")
    a = ap.parse_args()
    host = lambda u: u.split("@")[-1].split("/")[0].split("?")[0].lower()  # noqa: E731
    if host(a.source) == host(a.target):
        sys.exit("STOP: source and target are the same cluster — nothing is written")
    src = MongoClient(a.source, maxPoolSize=a.workers + 4, serverSelectionTimeoutMS=20000)
    dst = MongoClient(a.target, maxPoolSize=a.workers + 4, serverSelectionTimeoutMS=20000)
    sdb, ddb = src[a.db], dst[a.db]
    t0 = time.time()
    for name, cl in (("source", src), ("target", dst)):
        t = time.time()
        cl.admin.command("ping")
        h = cl.admin.command("hello")
        log(f"{name}: ping {round((time.time() - t) * 1000)} ms · {(h.get('tags') or {}).get('region', '?')}")
    colls, views, stats = plan(sdb)
    total_mb = sum(s[1] for s in stats.values()) / 1e6
    log(f"plan: {len(colls)} collections, {len(views)} views ({', '.join(v['name'] for v in views)}), {sum(s[0] for s in stats.values())} documents, {total_mb:.1f} MB")
    if a.verify:
        bad = verify(sdb, ddb, colls, views)
        log("VERIFY", "OK — every collection, index and view matches" if not bad else json.dumps(bad, default=str)[:3000])
        sys.exit(1 if bad else 0)
    existing = [n for n in ddb.list_collection_names() if not n.startswith("system.")]
    if existing and not a.drop_target:
        log(f"STOP: the target already has {len(existing)} collections — use --drop-target to replace them")
        sys.exit(2)
    if a.dry_run:
        big = sorted(stats.items(), key=lambda kv: -kv[1][1])[:8]
        log("biggest:", ", ".join(f"{k} {v[1] / 1e6:.1f} MB" for k, v in big))
        log("dry run — nothing written")
        return
    if not a.yes:
        log("add --yes to copy")
        sys.exit(3)
    if a.drop_target:
        for n in existing:
            ddb.drop_collection(n)
    pmap(lambda c: prepare(ddb, c, sdb), colls)
    log(f"collections + indexes ready ({time.time() - t0:.0f}s)")
    tasks = []
    for c in colls:
        cnt, size = stats[c["name"]]
        for flt in ranges(sdb[c["name"]], cnt, size):
            tasks.append((size if flt is None else size / 4, c["name"], flt))
    tasks.sort(key=lambda t: -t[0])
    log(f"{len(tasks)} copy tasks on {a.workers} workers")
    per = {}
    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        futs = [ex.submit(copy_range, src[a.db], dst[a.db], name, flt) for _, name, flt in tasks]
        for i, f in enumerate(as_completed(futs), 1):
            name, n = f.result()
            per[name] = per.get(name, 0) + n
            if i % 25 == 0 or i == len(futs):
                log(f"  {i}/{len(futs)} tasks · {_done['docs']} documents · {time.time() - t0:.0f}s")
    for v in views:
        o = v.get("options") or {}
        if v["name"] not in ddb.list_collection_names():
            ddb.command({"create": v["name"], "viewOn": o["viewOn"], "pipeline": o.get("pipeline", [])})
    log(f"copied {_done['docs']} documents + {len(views)} views in {time.time() - t0:.0f}s — verifying")
    bad = verify(sdb, ddb, colls, views)
    log("VERIFY", "OK — every collection, index and view matches" if not bad else json.dumps(bad, default=str)[:3000])
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
