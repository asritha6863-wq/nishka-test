"""
Nishka One - Performance Management System
Main application entry point.
All routes are organized in /app/backend/routes/
"""
from fastapi import FastAPI
from starlette.middleware.cors import CORSMiddleware
import logging

from database import client

# Import all route modules
from routes import (
    auth, permissions, audit, users, branches, departments, designations,
    forms, responses, schemes, notifications, settings, sops, tasks,
    tickets, targets, scores, sales, reports, portal
)

# Create the main app
app = FastAPI()

# Include all routers
app.include_router(auth.router)
app.include_router(permissions.router)
app.include_router(audit.router)
app.include_router(users.router)
app.include_router(branches.router)
app.include_router(departments.router)
app.include_router(designations.router)
app.include_router(forms.router)
app.include_router(responses.router)
app.include_router(schemes.router)
app.include_router(notifications.router)
app.include_router(settings.router)
app.include_router(sops.router)
app.include_router(tasks.router)
app.include_router(tickets.router)
app.include_router(targets.router)
app.include_router(scores.router)
app.include_router(sales.router)
app.include_router(reports.router)
app.include_router(portal.router)

# Health check (on main app, not a router)
@app.get("/api/health")
async def health_check():
    """Health check endpoint for deployment readiness"""
    try:
        await client.admin.command('ping')
        return {"status": "healthy", "database": "connected"}
    except Exception as e:
        return {"status": "unhealthy", "database": "disconnected", "error": str(e)}

# CORS Middleware
app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

@app.on_event("startup")
async def startup_db_client():
    """Verify MongoDB connection on startup"""
    try:
        await client.admin.command('ping')
        logger.info("MongoDB connection established successfully")
    except Exception as e:
        logger.error(f"Failed to connect to MongoDB on startup: {e}")

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()
