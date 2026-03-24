from fastapi import APIRouter
from fastapi.responses import HTMLResponse
import os

router = APIRouter(prefix="/api", tags=["Portal"])

@router.get("/portal", response_class=HTMLResponse)
async def serve_portal():
    """Serve the data management web portal"""
    with open(os.path.join(os.path.dirname(os.path.dirname(__file__)), "static", "portal.html"), "r") as f:
        return HTMLResponse(content=f.read())
