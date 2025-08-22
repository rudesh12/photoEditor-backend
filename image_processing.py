from fastapi import UploadFile, HTTPException
from fastapi.responses import Response
import httpx
from PIL import Image, ImageDraw
import numpy as np
from io import BytesIO
import json

# Import configuration
from config import SANDBOX_API_KEY, PHOTOROOM_SANDBOX_ENDPOINT, logger, get_async_client
# Import the cache
from image_cache import ImageCache

# Initialize the cache
image_cache = ImageCache(cache_dir="image_cache", max_size_mb=200, max_age_hours=24)

@image_cache.cache_image_processing
async def process_image_with_photoroom(
    file: UploadFile,
    background_color: str = None,
    background_prompt: str = None,
    padding: str = None,
    shadow_mode: str = None,
    lighting_mode: str = None,
    text_removal_mode: str = None,
    expand_mode: str = None,
    hd_background: str = None,
    remove_background: str = None,
    width: str = None,
    height: str = None,
    # New parameters for lasso selection
    selection_x: str = None,
    selection_y: str = None,
    selection_width: str = None,
    selection_height: str = None,
    use_selection: str = None
):
    """Process an image using the PhotoRoom API with various editing options"""
    try:
        # Accept only JPEG or PNG files
        if file.content_type not in ["image/jpeg", "image/png"]:
            raise HTTPException(status_code=400, detail="Only JPEG and PNG images are supported.")

        file_contents = await file.read()
        has_selection = use_selection == "true" and selection_x and selection_y and selection_width and selection_height
        
        if has_selection:
            # Extract selection coordinates
            try:
                sel_x = int(float(selection_x))
                sel_y = int(float(selection_y))
                sel_width = int(float(selection_width))
                sel_height = int(float(selection_height))
                logger.info(f"Using selection: x={sel_x}, y={sel_y}, width={sel_width}, height={sel_height}")
            except ValueError as e:
                raise HTTPException(status_code=400, detail=f"Invalid selection coordinates: {str(e)}")

        # Prepare file payload
        files_payload = {
            "imageFile": (file.filename, file_contents, file.content_type)
        }

        # Build additional form data payload
        data_payload = {}
        
        # Handle background settings
        if background_color:
            data_payload["background.color"] = background_color
        if background_prompt:
            data_payload["background.prompt"] = background_prompt

        # Handle dimensions
        if width and height:
            try:
                w = int(width)
                h = int(height)
                if w <= 0 or h <= 0:
                    raise ValueError("Width and height must be positive integers.")
                # Format as "WxH" string for outputSize parameter
                data_payload["outputSize"] = f"{w}x{h}"
                logger.info(f"Requested output size: {w}x{h}px")
            except ValueError as e:
                raise HTTPException(status_code=400, detail=str(e))

        # Handle padding
        if padding:
            try:
                padding_value = float(padding)
                if not (0 <= padding_value <= 1):
                    raise ValueError("Padding must be between 0 and 1.")
                data_payload["padding"] = str(padding_value)
            except ValueError as e:
                raise HTTPException(status_code=400, detail=str(e))
                
        # Handle shadow mode - validate options from Next.js component
        if shadow_mode and shadow_mode.lower() != "none":
            valid_shadow_modes = ["ai.soft", "ai.hard", "ai.floating"]
            if shadow_mode not in valid_shadow_modes:
                raise HTTPException(
                    status_code=400, 
                    detail=f"Invalid shadow mode. Must be one of: {', '.join(valid_shadow_modes)}"
                )
            data_payload["shadow.mode"] = shadow_mode

        # Handle lighting mode
        if lighting_mode and lighting_mode.lower() != "none":
            if lighting_mode != "ai.auto":
                raise HTTPException(
                    status_code=400,
                    detail="For AI Relighting, lighting.mode must be set to 'ai.auto'."
                )
            data_payload["lighting.mode"] = "ai.auto"

        # Add referenceBox parameter required for expansion
        data_payload["referenceBox"] = "originalImage"
        
        # Set default - do not remove background unless explicitly requested
        data_payload["removeBackground"] = "false"
            
        # Handle background removal and expansion
        if expand_mode == "ai.auto":
            data_payload["expand.mode"] = "ai.auto"
            # Keep removeBackground=false when using expansion
            logger.info("Expansion enabled - keeping removeBackground=false")
        elif remove_background == "true":
            # Only set removeBackground to true when explicitly requested
            data_payload["removeBackground"] = "true"
            logger.info("Background removal enabled")

        # Handle text removal - validate options from Next.js component
        if text_removal_mode and text_removal_mode.lower() != "none":
            valid_text_modes = ["ai.artificial", "ai.natural", "ai.all"]
            if text_removal_mode not in valid_text_modes:
                raise HTTPException(
                    status_code=400, 
                    detail=f"Invalid text removal mode. Must be one of: {', '.join(valid_text_modes)}"
                )
            data_payload["textRemoval.mode"] = text_removal_mode

        # Build headers – add HD Background Removal header if requested
        headers = {
            "x-api-key": SANDBOX_API_KEY
        }
        if hd_background and hd_background.lower() in ("true", "1"):
            headers["pr-hd-background-removal"] = "auto"

        # If we have a selection, we need to:
        # 1. Process the image with the selected area
        # 2. Blend the result with the original image based on the selection
        if has_selection:
            # Call the PhotoRoom API to process the whole image
            async with await get_async_client() as client:
                try:
                    response = await client.post(
                        PHOTOROOM_SANDBOX_ENDPOINT,
                        headers=headers,
                        files=files_payload,
                        data=data_payload,
                        timeout=15  # Add 15 second timeout
                    )
                except httpx.TimeoutException:
                    logger.error("PhotoRoom API request timed out")
                    return Response(
                        content=json.dumps({"error": "PhotoRoom API request timed out. Please try again."}),
                        media_type="application/json", 
                        status_code=504
                    )
            
            if response.status_code != 200:
                # Return structured error
                error_message = response.text or "Unknown API error"
                return Response(
                    content=json.dumps({"error": error_message}),
                    media_type="application/json", 
                    status_code=response.status_code
                )
            
            # Load the original and processed images
            original_img = Image.open(BytesIO(file_contents))
            processed_img = Image.open(BytesIO(response.content))
            
            # Ensure both images have the same dimensions
            if original_img.size != processed_img.size:
                # Resize the processed image to match the original if needed
                processed_img = processed_img.resize(original_img.size)
            
            # Create a mask based on the selection
            mask = Image.new('L', original_img.size, 0)
            draw = ImageDraw.Draw(mask)
            draw.rectangle(
                [(sel_x, sel_y), (sel_x + sel_width, sel_y + sel_height)], 
                fill=255
            )
            
            # Blend the images using the mask
            result_img = Image.composite(processed_img, original_img, mask)
            
            # Convert the result to bytes
            output_buffer = BytesIO()
            result_img.save(output_buffer, format="PNG")
            output_buffer.seek(0)
            
            return Response(content=output_buffer.getvalue(), media_type="image/png")
        else:
            # Call the PhotoRoom API normally (process the whole image)
            async with await get_async_client() as client:
                try:
                    response = await client.post(
                        PHOTOROOM_SANDBOX_ENDPOINT,
                        headers=headers,
                        files=files_payload,
                        data=data_payload,
                        timeout=15  # Add 15 second timeout
                    )
                except httpx.TimeoutException:
                    logger.error("PhotoRoom API request timed out")
                    return Response(
                        content=json.dumps({"error": "PhotoRoom API request timed out. Please try again."}),
                        media_type="application/json", 
                        status_code=504
                    )
            
            if response.status_code != 200:
                # Return structured error for Next.js frontend
                error_message = response.text or "Unknown API error"
                return Response(
                    content=json.dumps({"error": error_message}),
                    media_type="application/json", 
                    status_code=response.status_code
                )
            
            # Check and log dimensions if different from requested
            if width and height:
                try:
                    requested_w, requested_h = int(width), int(height)
                    img = Image.open(BytesIO(response.content))
                    actual_w, actual_h = img.size
                    if requested_w != actual_w or requested_h != actual_h:
                        logger.info(f"Note: Requested size ({requested_w}x{requested_h}) differs from actual ({actual_w}x{actual_h}) due to proportional expansion")
                except Exception as e:
                    logger.warning(f"Could not compare image dimensions: {str(e)}")

            return Response(content=response.content, media_type="image/png")
    
    except HTTPException:
        # Re-raise HTTP exceptions without modification
        raise
    except Exception as e:
        logger.error(f"Error processing image: {str(e)}")
        # Return structured error for Next.js frontend
        return Response(
            content=json.dumps({"error": f"Internal server error: {str(e)}"}),
            media_type="application/json",
            status_code=500
        )
