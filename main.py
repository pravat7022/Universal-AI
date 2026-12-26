import os
import logging
import json
import urllib.request
import urllib.error

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from google import genai
from google.genai import types

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="AOS Studio AI Game Backend")
TRIPO_API_URL = "https://openapi.tripo3d.ai/v3"
TRIPO_ENABLED = False
TRIPO_API_KEY = os.getenv("TRIPO_API_KEY")
TRIPO_MODEL = "P1-20260311"
TRIPO_FACE_LIMIT = 3000
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=100000)


class Generate3DRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=5000)


def get_tripo_headers():
    if not TRIPO_API_KEY:
        raise HTTPException(
            status_code=503,
            detail="Tripo API key is not configured."
        )

    return {
        "Authorization": f"Bearer {TRIPO_API_KEY}",
        "Content-Type": "application/json"
    }


def build_tripo_payload(prompt: str):
    prompt = prompt.strip()

    if not prompt:
        raise HTTPException(
            status_code=400,
            detail="3D model prompt cannot be empty."
        )

    if len(prompt) > 1024:
        raise HTTPException(
            status_code=400,
            detail="3D model prompt must be 1024 characters or less."
        )

    return {
        "prompt": prompt,
        "model": TRIPO_MODEL,
        "face_limit": TRIPO_FACE_LIMIT,
        "texture": True,
        "pbr": True
    }

def create_tripo_task(prompt: str):
    if not TRIPO_ENABLED:
        raise HTTPException(
            status_code=503,
            detail="Tripo generation is disabled."
        )

    clean_prompt = prompt.strip()

    if not clean_prompt:
        raise HTTPException(
            status_code=400,
            detail="3D model prompt cannot be empty."
        )

    return {
        "status": "disabled",
        "task_id": None,
        "message": "External 3D generation requires approval."
    }

def build_tripo_status(
    task_id: str,
    status: str,
    model_url: str | None = None
):
    normalized_status = status.lower()

    return {
        "task_id": task_id,
        "status": normalized_status,
        "format": "glb",
        "model_url": model_url,
        "message": (
            "3D model is ready."
            if model_url
            else "3D model generation is in progress."
            if normalized_status in ["queued", "running", "processing"]
            else "3D model task status received."
        )
    }

def build_tripo_model_response(
    model_url: str | None = None,
    task_id: str | None = None
):
    return {
        "status": "success" if model_url else "pending",
        "task_id": task_id,
        "format": "glb",
        "model_url": model_url,
        "message": (
            "3D model is ready."
            if model_url
            else "3D model generation is pending."
        )
    }

@app.get("/")
def home():
    return {
        "status": "AOS Studio AI backend is running",
        "service": "Game Generation API"
    }

@app.post("/chat")
def chat(request: ChatRequest):

    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        raise HTTPException(
            status_code=500,
            detail="GEMINI_API_KEY is not configured."
        )

    if not request.message.strip():
        raise HTTPException(
            status_code=400,
            detail="Message cannot be empty."
        )

    model_name = os.getenv(
        "GEMINI_MODEL",
        "gemini-3.8-flash"
    )

    try:
        client = genai.Client(api_key=api_key)

        response = client.models.generate_content(
            model=model_name,
            contents=request.message,
            config=types.GenerateContentConfig(
                system_instruction="""
You are the AI Game Developer for AOS Studio.

Create complete, functional game code according
to the user's instructions.

Preserve existing game features when modifying code.
For 3D games, use Three.js.
For 2D games, use suitable HTML Canvas technology.
Make controls responsive for mobile and desktop.
Do not invent unavailable external assets.
Handle missing assets safely.
Return complete HTML when requested.
Follow the user's requested output format.
""",
                temperature=0.4,
                max_output_tokens=32768
            )
        )

        reply = response.text

        finish_reason = None

        if response.candidates:
            finish_reason = response.candidates[0].finish_reason

        if finish_reason and "MAX_TOKENS" in str(finish_reason).upper():
            raise HTTPException(
                status_code=502,
                detail="AI output reached its token limit. Generate in smaller parts."
            )

        if not reply or not reply.strip():
            raise ValueError("Gemini returned an empty response.")

        return {
            "reply": reply,
            "model": model_name
        }

    except HTTPException:
        raise

    except Exception:
        logger.exception("AOS Gemini generation failed")

        raise HTTPException(
            status_code=502,
            detail="AI generation failed. Check Render server logs."
        )
        
@app.post("/generate-3d")
def generate_3d(request: Generate3DRequest):

    if not TRIPO_ENABLED:
        raise HTTPException(
            status_code=503,
            detail="3D generation is temporarily disabled."
        )

    prompt = request.prompt.strip()
    if not prompt:
        raise HTTPException(
            status_code=400,
            detail="3D model description cannot be empty."
        )

        return create_tripo_task(prompt)
