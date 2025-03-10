import logging
import cohere
import os

# Get API keys from environment variables with fallback to current values
SANDBOX_API_KEY = os.environ.get("SANDBOX_API_KEY", "REMOVED_SECRET")
PHOTOROOM_SANDBOX_ENDPOINT = "https://image-api.photoroom.com/v2/edit"

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Initialize Cohere client
cohere_client = cohere.Client(os.environ.get("COHERE_API_KEY", "REMOVED_SECRET"))

# CORS settings
CORS_ORIGINS = ["https://photoeditor-frontend.vercel.app"]  # Frontend URL
CORS_CREDENTIALS = True
CORS_METHODS = ["*"]
CORS_HEADERS = ["*"]

