"""pt.282 — Region check: where does the backend run vs the MongoDB cluster, and how much
does the distance cost? Read-only diagnostics for SuperAdmin/Admin (System Settings card).
"""
import asyncio
import os
import socket
import statistics
import time
from datetime import datetime, timezone

import bson
import httpx
from fastapi import APIRouter, HTTPException, Request, Query

from database import db
from helpers.session_auth import current_actor, actor_rank

router = APIRouter(prefix="/api/admin", tags=["admin"])

_CACHE = {"at": 0.0, "data": None}
_CACHE_TTL = 300

# Atlas `hello` region tag → (city label, cloud region id)
ATLAS_REGIONS = {
    "AP_SOUTH_1": ("Mumbai, India", "AWS ap-south-1"), "AP_SOUTHEAST_1": ("Singapore", "AWS ap-southeast-1"),
    "AP_SOUTHEAST_2": ("Sydney, Australia", "AWS ap-southeast-2"), "AP_NORTHEAST_1": ("Tokyo, Japan", "AWS ap-northeast-1"),
    "EU_CENTRAL_1": ("Frankfurt, Germany", "AWS eu-central-1"), "EU_WEST_1": ("Dublin, Ireland", "AWS eu-west-1"),
    "EU_WEST_2": ("London, UK", "AWS eu-west-2"), "EU_WEST_3": ("Paris, France", "AWS eu-west-3"),
    "EU_NORTH_1": ("Stockholm, Sweden", "AWS eu-north-1"), "ME_SOUTH_1": ("Bahrain", "AWS me-south-1"),
    "ME_CENTRAL_1": ("UAE", "AWS me-central-1"), "US_EAST_1": ("N. Virginia, USA", "AWS us-east-1"),
    "US_EAST_2": ("Ohio, USA", "AWS us-east-2"), "US_WEST_2": ("Oregon, USA", "AWS us-west-2"),
    "US_WEST_1": ("N. California, USA", "AWS us-west-1"), "CA_CENTRAL_1": ("Montréal, Canada", "AWS ca-central-1"),
    "SA_EAST_1": ("São Paulo, Brazil", "AWS sa-east-1"),
}
# Render region → Atlas region in the same city/data-centre family
RENDER_TO_ATLAS = {"frankfurt": "EU_CENTRAL_1", "singapore": "AP_SOUTHEAST_1", "oregon": "US_WEST_2",
                   "ohio": "US_EAST_2", "virginia": "US_EAST_1"}


def _guess_render_region(geo: dict) -> str:
    country = (geo.get("country") or "").upper()
    region = (geo.get("region") or "").lower()
    if country == "DE":
        return "frankfurt"
    if country == "SG":
        return "singapore"
    if country == "US":
        if "oregon" in region or "washington" in region:
            return "oregon"
        if "ohio" in region:
            return "ohio"
        if "virginia" in region:
            return "virginia"
        return "us (unknown state)"
    return "not a Render region" if country else "unknown"


def _nearest_atlas(geo: dict) -> str:
    country = (geo.get("country") or "").upper()
    render = _guess_render_region(geo)
    if render in RENDER_TO_ATLAS:
        return RENDER_TO_ATLAS[render]
    return {"NL": "EU_CENTRAL_1", "BE": "EU_CENTRAL_1", "FR": "EU_WEST_3", "CH": "EU_CENTRAL_1", "AT": "EU_CENTRAL_1",
            "PL": "EU_CENTRAL_1", "GB": "EU_WEST_2", "IE": "EU_WEST_1", "SE": "EU_NORTH_1", "IN": "AP_SOUTH_1",
            "AE": "ME_CENTRAL_1", "BH": "ME_SOUTH_1", "SA": "ME_SOUTH_1", "QA": "ME_CENTRAL_1", "OM": "ME_CENTRAL_1",
            "KW": "ME_CENTRAL_1", "MY": "AP_SOUTHEAST_1", "ID": "AP_SOUTHEAST_1", "TH": "AP_SOUTHEAST_1",
            "JP": "AP_NORTHEAST_1", "AU": "AP_SOUTHEAST_2", "CA": "CA_CENTRAL_1", "BR": "SA_EAST_1"}.get(country, "")


async def _backend_geo() -> dict:
    """Public egress IP + city/country of THIS backend process (ipinfo → ip-api fallback)."""
    async with httpx.AsyncClient(timeout=4.0) as client:
        try:
            r = await client.get("https://ipinfo.io/json")
            if r.status_code == 200:
                j = r.json()
                return {"ip": j.get("ip"), "city": j.get("city"), "region": j.get("region"), "country": j.get("country"),
                        "org": j.get("org"), "source": "ipinfo.io"}
        except Exception:
            pass
        try:
            r = await client.get("http://ip-api.com/json/?fields=status,country,countryCode,regionName,city,query,org")
            if r.status_code == 200 and r.json().get("status") == "success":
                j = r.json()
                return {"ip": j.get("query"), "city": j.get("city"), "region": j.get("regionName"), "country": j.get("countryCode"),
                        "org": j.get("org"), "source": "ip-api.com"}
        except Exception:
            pass
    return {"ip": None, "city": None, "region": None, "country": None, "org": None, "source": None}


async def _mongo_probe() -> dict:
    client = db.client
    hello = await client.admin.command("hello")
    tags = hello.get("tags") or {}
    rtts = []
    for _ in range(5):
        t0 = time.perf_counter()
        await client.admin.command("ping")
        rtts.append((time.perf_counter() - t0) * 1000)
    rtt = statistics.median(rtts)

    coll = db["sales_invoices"]
    t0 = time.perf_counter()
    docs = await coll.find({}).limit(300).to_list(300)
    single_s = time.perf_counter() - t0
    single_bytes = sum(len(bson.BSON.encode(d)) for d in docs)

    async def _chunk(skip):
        return await coll.find({}).skip(skip).limit(150).to_list(150)
    t0 = time.perf_counter()
    parts = await asyncio.gather(*[_chunk(300 + i * 150) for i in range(4)])
    par_s = time.perf_counter() - t0
    par_bytes = sum(len(bson.BSON.encode(d)) for p in parts for d in p)

    t0 = time.perf_counter()
    await coll.aggregate([{"$group": {"_id": "$branch", "n": {"$sum": 1}}}]).to_list(50)
    agg_s = time.perf_counter() - t0
    try:
        st = await db.command("collStats", "sales_invoices")
        count, size = st.get("count", 0), st.get("size", 0)
    except Exception:
        count, size = await coll.estimated_document_count(), 0

    kbps_single = (single_bytes / 1024) / single_s if single_s else 0
    kbps_par = (par_bytes / 1024) / par_s if par_s else 0
    region_tag = str(tags.get("region") or "").upper()
    city, cloud = ATLAS_REGIONS.get(region_tag, (region_tag or "unknown", (tags.get("provider") or "") + " " + region_tag))
    return {
        "host": hello.get("me"), "cluster_hosts": hello.get("hosts"), "provider": tags.get("provider"),
        "region_tag": region_tag, "region_city": city, "region_cloud": cloud, "availability_zone": tags.get("availabilityZone"),
        "rtt_ms": round(rtt, 1), "rtt_samples_ms": [round(x, 1) for x in rtts],
        "single_conn_kbps": round(kbps_single), "single_conn_docs": len(docs), "single_conn_seconds": round(single_s, 2),
        "parallel4_kbps": round(kbps_par), "parallel4_seconds": round(par_s, 2),
        "server_side_aggregate_seconds": round(agg_s, 2),
        "sales_invoices_count": count, "sales_invoices_mb": round(size / 1e6, 1),
        "full_stream_estimate_seconds": round((size / 1024) / kbps_single) if kbps_single else None,
    }


def _verdict(mongo: dict, geo: dict) -> dict:
    rtt = mongo["rtt_ms"]
    backend_place = ", ".join(x for x in (geo.get("city"), geo.get("country")) if x) or "unknown location"
    render_region = _guess_render_region(geo)
    same = rtt < 5
    near = rtt < 40
    status = "same_region" if same else ("near" if near else "far")
    target = _nearest_atlas(geo)
    target_label = ATLAS_REGIONS.get(target, (target, target))[1] if target else "the cloud region nearest the backend"
    if same:
        headline = f"Backend and database are in the same region (RTT {rtt:.0f} ms) — no move needed."
        action = "Nothing to do. If uploads still feel slow, the cause is not the database distance."
    elif near:
        headline = f"Backend ({backend_place}) and database ({mongo['region_city']}) are close (RTT {rtt:.0f} ms)."
        action = "Acceptable. Moving the database into the exact backend region would still cut every round-trip to ~1 ms."
    else:
        headline = (f"Backend ({backend_place}) and database ({mongo['region_city']}) are far apart — every round-trip "
                    f"costs {rtt:.0f} ms and one connection streams only ~{mongo['single_conn_kbps']} KB/s.")
        action = (f"Create a new Atlas cluster in {target_label} and migrate (docs/REGION_MIGRATION.md → "
                  f"scripts/migrate_atlas_region.py). Render has no Mumbai/UAE region, so the database must move to the backend's region.")
    speedup = None
    if not same and mongo["single_conn_kbps"]:
        speedup = f"~{max(2, round(rtt / 2))}× faster document streaming after the move (RTT {rtt:.0f} ms → ~1-2 ms)"
    return {"status": status, "headline": headline, "action": action, "render_region_guess": render_region,
            "suggested_atlas_region": target_label if not same else None, "expected_gain": speedup,
            "db_is_fast": mongo["server_side_aggregate_seconds"] < 1.0}


@router.get("/region-check")
async def region_check(request: Request, fresh: int = Query(0)):
    actor = current_actor(request)
    if actor_rank(actor) < 1000:
        raise HTTPException(status_code=403, detail="SuperAdmin/Admin only")
    if not fresh and _CACHE["data"] and time.time() - _CACHE["at"] < _CACHE_TTL:
        return {**_CACHE["data"], "cached": True}
    geo, mongo = await asyncio.gather(_backend_geo(), _mongo_probe())
    data = {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "environment": "preview (SAFETY_MODE)" if os.environ.get("SAFETY_MODE", "").lower() == "true" else "production",
        "backend": {
            "hostname": socket.gethostname(),
            "render_service": os.environ.get("RENDER_SERVICE_NAME"),
            "render_external_url": os.environ.get("RENDER_EXTERNAL_URL"),
            "render_region_env": os.environ.get("RENDER_REGION"),
            **geo,
        },
        "mongo": mongo,
        "verdict": _verdict(mongo, geo),
        "cached": False,
    }
    _CACHE.update({"at": time.time(), "data": data})
    return data
