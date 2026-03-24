"""Audit logging helper functions."""
from datetime import datetime
from typing import Optional
import httpx

from database import db


async def resolve_ip_location(ip_address: str) -> dict:
    """Resolve IP address to city/country using free IP geolocation"""
    if not ip_address or ip_address in ("127.0.0.1", "localhost", ""):
        return {"city": "Local", "country": "Local", "region": "", "lat": None, "lon": None}
    try:
        async with httpx.AsyncClient(timeout=3.0) as http_client:
            res = await http_client.get(f"http://ip-api.com/json/{ip_address}?fields=status,city,regionName,country,lat,lon")
            data = res.json()
            if data.get("status") == "success":
                return {
                    "city": data.get("city", ""),
                    "country": data.get("country", ""),
                    "region": data.get("regionName", ""),
                    "lat": data.get("lat"),
                    "lon": data.get("lon"),
                }
    except Exception:
        pass
    return {"city": "Unknown", "country": "Unknown", "region": "", "lat": None, "lon": None}


async def log_audit(employee_id: str, action: str, details: str = "", latitude: Optional[float] = None, longitude: Optional[float] = None, ip_address: str = ""):
    """Log all user actions with IP-based location resolution"""
    location = await resolve_ip_location(ip_address)
    await db.audit_log.insert_one({
        "employee_id": employee_id,
        "action": action,
        "details": details,
        "ip_address": ip_address,
        "city": location.get("city", ""),
        "country": location.get("country", ""),
        "region": location.get("region", ""),
        "latitude": location.get("lat") or latitude,
        "longitude": location.get("lon") or longitude,
        "timestamp": datetime.utcnow(),
    })
