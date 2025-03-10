from fastapi import FastAPI, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware

# Import modules
from image_processing import process_image_with_photoroom
from agent import chat_with_cohere
from config import (
    CORS_ORIGINS,
    CORS_CREDENTIALS,
    CORS_METHODS,
    CORS_HEADERS,
)

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=CORS_CREDENTIALS,
    allow_methods=CORS_METHODS,
    allow_headers=CORS_HEADERS
)

@app.post("/process-image")
async def process_image(
    file: UploadFile = File(...),
    background_color: str = Form(None),
    background_prompt: str = Form(None),
    padding: str = Form(None),
    shadow_mode: str = Form(None),
    lighting_mode: str = Form(None),
    text_removal_mode: str = Form(None),
    expand_mode: str = Form(None),
    hd_background: str = Form(None),
    remove_background: str = Form(None),
    width: str = Form(None),
    height: str = Form(None),
    # New parameters for lasso selection
    selection_x: str = Form(None),
    selection_y: str = Form(None),
    selection_width: str = Form(None),
    selection_height: str = Form(None),
    use_selection: str = Form(None)
):
    """Process an image with various editing options"""
    return await process_image_with_photoroom(
        file=file,
        background_color=background_color,
        background_prompt=background_prompt,
        padding=padding,
        shadow_mode=shadow_mode,
        lighting_mode=lighting_mode,
        text_removal_mode=text_removal_mode,
        expand_mode=expand_mode,
        hd_background=hd_background,
        remove_background=remove_background,
        width=width,
        height=height,
        # New parameters for lasso selection
        selection_x=selection_x,
        selection_y=selection_y,
        selection_width=selection_width,
        selection_height=selection_height,
        use_selection=use_selection
    )

@app.post("/chat-cohere")
async def chat_cohere(query: str = Form(...)):
    """Process user queries using the Cohere agent"""
    return await chat_with_cohere(query)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
