from fastapi import APIRouter
from fastapi.responses import HTMLResponse
from starlette.responses import Response
import os
import time

router = APIRouter(prefix="/api", tags=["Portal"])

@router.get("/portal", response_class=HTMLResponse)
async def serve_portal():
    """Serve the data management web portal with cache-busting"""
    with open(os.path.join(os.path.dirname(os.path.dirname(__file__)), "static", "portal.html"), "r") as f:
        html = f.read()
    # Add cache-busting timestamp to all portal-assets script tags
    cache_buster = str(int(time.time()))
    html = html.replace('/api/portal-assets/', f'/api/portal-assets/?v={cache_buster}&f=')
    # Fix: the above creates ?v=...&f=filename.js but we need /api/portal-assets/filename.js?v=...
    # Let's use a simpler approach
    html = html.replace(f'/api/portal-assets/?v={cache_buster}&f=', '/api/portal-assets/')
    html = html.replace('.js"></script>', f'.js?v={cache_buster}"></script>')
    return Response(
        content=html,
        media_type="text/html",
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
            "Expires": "0",
        }
    )
