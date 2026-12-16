from fastapi import APIRouter
from fastapi.responses import HTMLResponse
from starlette.responses import Response
import os
import time

router = APIRouter(prefix="/api", tags=["Portal"])


def render_portal_html() -> Response:
    """Build the Admin Portal HTML response with cache-busting.

    Shared by the canonical /api/portal route AND the backend root (/) route so
    the bare api subdomain (e.g. https://api.nishkaone.nishkajewellery.com) opens
    the Portal directly without needing the /api/portal suffix.
    """
    with open(os.path.join(os.path.dirname(os.path.dirname(__file__)), "static", "portal.html"), "r", encoding="utf-8") as f:
        html = f.read()
    # Add cache-busting timestamp to all portal-assets script tags
    cache_buster = str(int(time.time()))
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


@router.get("/portal", response_class=HTMLResponse)
async def serve_portal():
    """Serve the data management web portal with cache-busting"""
    return render_portal_html()
