"""
Database Backup & Export routes.
SuperAdmin-only endpoints for exporting MongoDB collections.
"""
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse
from datetime import datetime, timezone
from bson import ObjectId
import json
import io
import zipfile
import logging

from database import db, client

router = APIRouter(prefix="/api/backup", tags=["Backup"])
logger = logging.getLogger(__name__)


def _json_serializer(obj):
    """Custom JSON serializer for MongoDB types."""
    if isinstance(obj, ObjectId):
        return str(obj)
    if isinstance(obj, datetime):
        return obj.isoformat()
    if isinstance(obj, bytes):
        return obj.hex()
    raise TypeError(f"Object of type {type(obj)} is not JSON serializable")


async def _verify_superadmin(employee_id: str):
    """Verify user is superadmin (role=superadmin). Regular admins cannot access backups."""
    user = await db.users.find_one({"employee_id": employee_id})
    if not user or user.get("role") != "superadmin":
        raise HTTPException(status_code=403, detail="SuperAdmin access required. Only the superadmin role can export database backups.")
    return user


@router.get("/collections")
async def list_collections(requested_by: str = Query(...)):
    """List all collections with document counts. SuperAdmin only."""
    await _verify_superadmin(requested_by)

    collection_names = await db.list_collection_names()
    collections = []
    total_docs = 0
    for name in sorted(collection_names):
        count = await db[name].count_documents({})
        total_docs += count
        collections.append({"name": name, "document_count": count})

    return {
        "collections": collections,
        "total_collections": len(collections),
        "total_documents": total_docs
    }


@router.get("/export")
async def export_database(
    requested_by: str = Query(...),
    collections: str = Query(None, description="Comma-separated collection names. Leave empty for all.")
):
    """Export MongoDB collections as a downloadable ZIP containing JSON files. SuperAdmin only."""
    await _verify_superadmin(requested_by)

    all_collections = await db.list_collection_names()

    if collections:
        selected = [c.strip() for c in collections.split(",") if c.strip()]
        invalid = [c for c in selected if c not in all_collections]
        if invalid:
            raise HTTPException(status_code=400, detail=f"Unknown collections: {invalid}")
    else:
        selected = sorted(all_collections)

    zip_buffer = io.BytesIO()
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")

    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        manifest = {
            "export_date": datetime.now(timezone.utc).isoformat(),
            "requested_by": requested_by,
            "collections_exported": [],
            "total_documents": 0
        }

        for col_name in selected:
            docs = []
            async for doc in db[col_name].find({}):
                docs.append(doc)

            json_str = json.dumps(docs, default=_json_serializer, indent=2, ensure_ascii=False)
            zf.writestr(f"{col_name}.json", json_str)

            manifest["collections_exported"].append({
                "name": col_name,
                "document_count": len(docs)
            })
            manifest["total_documents"] += len(docs)

        zf.writestr("_manifest.json", json.dumps(manifest, indent=2))

    zip_buffer.seek(0)
    filename = f"nishka_backup_{timestamp}.zip"

    logger.info(f"Database backup exported by {requested_by}: {len(selected)} collections, {manifest['total_documents']} documents")

    return StreamingResponse(
        zip_buffer,
        media_type="application/zip",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )


@router.get("/export-single/{collection_name}")
async def export_single_collection(
    collection_name: str,
    requested_by: str = Query(...)
):
    """Export a single collection as JSON. SuperAdmin only."""
    await _verify_superadmin(requested_by)

    all_collections = await db.list_collection_names()
    if collection_name not in all_collections:
        raise HTTPException(status_code=404, detail=f"Collection '{collection_name}' not found")

    docs = []
    async for doc in db[collection_name].find({}):
        docs.append(doc)

    json_str = json.dumps(docs, default=_json_serializer, indent=2, ensure_ascii=False)
    buffer = io.BytesIO(json_str.encode("utf-8"))

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    filename = f"{collection_name}_{timestamp}.json"

    return StreamingResponse(
        buffer,
        media_type="application/json",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )
