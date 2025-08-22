import logging
import cohere
import os
from typing import Dict, Any

# Configure logging first so we can log any configuration errors
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Get API keys from environment variables only (no fallback values)
try:
    SANDBOX_API_KEY = os.environ["SANDBOX_API_KEY"]
    PHOTOROOM_SANDBOX_ENDPOINT = "https://image-api.photoroom.com/v2/edit"
except KeyError as e:
    logger.error(f"Missing required environment variable: {e}")
    raise

# Initialize Cohere client
try:
    cohere_client = cohere.Client(os.environ["COHERE_API_KEY"])
except KeyError as e:
    logger.error(f"Missing required environment variable: {e}")
    raise

# CORS settings
CORS_ORIGINS = ["https://photoeditor-frontend.vercel.app"]  # Frontend URL
CORS_CREDENTIALS = True
CORS_METHODS = ["*"]
CORS_HEADERS = ["*"]

