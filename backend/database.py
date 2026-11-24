"""
Database connection module.
Provides MongoDB client and database instances for all route modules.
"""
from motor.motor_asyncio import AsyncIOMotorClient
from dotenv import load_dotenv
from pathlib import Path
import os
import logging

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

mongo_url = os.environ.get('MONGO_URL')
db_name = os.environ.get('DB_NAME')

try:
    client = AsyncIOMotorClient(mongo_url, serverSelectionTimeoutMS=5000)
    db = client[db_name]
except Exception as e:
    logging.error(f"Failed to connect to MongoDB: {e}")
    raise


EMERGENT_LLM_KEY = os.environ.get('EMERGENT_LLM_KEY')

# Optional: emergentintegrations only available in Emergent environment
try:
    from emergentintegrations.llm.chat import LlmChat, UserMessage, FileContentWithMimeType
    EMERGENT_AVAILABLE = True
except ImportError:
    EMERGENT_AVAILABLE = False
    LlmChat = None
    UserMessage = None
    FileContentWithMimeType = None

from helpers.db_guard import install as _install_db_guard  # noqa: E402 — pt.586: no mass deletes · test tickets out of reports
_install_db_guard()
