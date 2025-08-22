import os
import hashlib
import json
import time
import logging
from functools import wraps
from fastapi import UploadFile
from io import BytesIO

logger = logging.getLogger(__name__)

class ImageCache:
    def __init__(self, cache_dir="image_cache", max_size_mb=200, max_age_hours=24):
        """Initialize the image cache with configurable limits"""
        self.cache_dir = cache_dir
        self.max_cache_size_mb = max_size_mb
        self.max_cache_age_hours = max_age_hours
        
        # Ensure cache directory exists
        os.makedirs(self.cache_dir, exist_ok=True)
        logger.info(f"Image cache initialized at {self.cache_dir}")
    
    def clean_old_cache_files(self):
        """Remove cache files that exceed age or when directory gets too large"""
        try:
            now = time.time()
            cache_files = [os.path.join(self.cache_dir, f) for f in os.listdir(self.cache_dir)]
            
            # Remove old files first
            for file_path in cache_files:
                if os.path.isfile(file_path):
                    file_age_hours = (now - os.path.getmtime(file_path)) / 3600
                    if file_age_hours > self.max_cache_age_hours:
                        os.remove(file_path)
                        logger.debug(f"Removed old cache file: {file_path}")
            
            # Check total size and remove oldest files if needed
            cache_files = sorted(
                [(f, os.path.getmtime(f)) for f in cache_files if os.path.isfile(f)],
                key=lambda x: x[1]  # Sort by modification time
            )
            
            total_size_mb = sum(os.path.getsize(f[0]) for f in cache_files) / (1024 * 1024)
            while total_size_mb > self.max_cache_size_mb and cache_files:
                os.remove(cache_files[0][0])  # Remove oldest file
                logger.debug(f"Removed oldest cache file: {cache_files[0][0]}")
                cache_files.pop(0)
                total_size_mb = sum(os.path.getsize(f[0]) for f in cache_files) / (1024 * 1024)
                
            logger.debug(f"Cache cleanup complete. Size: {total_size_mb:.2f}MB")
        except Exception as e:
            logger.error(f"Error during cache cleanup: {e}")
    
    def cache_image_processing(self, func):
        """Decorator to cache image processing results based on file and parameters"""
        @wraps(func)
        async def wrapper(file: UploadFile, *args, **kwargs):
            # Periodically clean cache
            self.clean_old_cache_files()
            
            # Read file contents
            file_position = file.file.tell()
            file_contents = await file.read()
            await file.seek(0)  # Reset file position for subsequent reads
            
            # Create unique hash based on image data and processing parameters
            # Filter out parameters that shouldn't affect caching
            cache_kwargs = {k: v for k, v in kwargs.items() if v is not None}
            params_str = json.dumps(cache_kwargs, sort_keys=True)
            
            # Create hash from file contents and parameters
            hash_input = file_contents + params_str.encode('utf-8')
            cache_key = hashlib.md5(hash_input).hexdigest()
            cache_path = os.path.join(self.cache_dir, f"{cache_key}.png")
            
            # Check if cached result exists
            if os.path.exists(cache_path):
                logger.info(f"Cache hit: {cache_key}")
                with open(cache_path, 'rb') as f:
                    cached_data = f.read()
                    from fastapi.responses import Response
                    return Response(content=cached_data, media_type="image/png")
            
            # Process image if not cached
            logger.info(f"Cache miss: {cache_key}")
            result = await func(file, *args, **kwargs)
            
            # Cache the result if it's a valid image response
            try:
                # Extract content from Response object
                if hasattr(result, 'body'):
                    content = result.body
                    
                    # Only cache successful responses with image content
                    if (hasattr(result, 'status_code') and result.status_code == 200 and
                            hasattr(result, 'media_type') and 'image' in result.media_type):
                        with open(cache_path, 'wb') as f:
                            f.write(content)
                            logger.debug(f"Cached result to {cache_path}")
            except Exception as e:
                logger.error(f"Error caching result: {e}")
                
            return result
        
        return wrapper
