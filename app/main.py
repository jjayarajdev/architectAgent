
"""
FastAPI port of your Node.js Express API

- POST /api/generate -> calls EAGenerator.generate(...)
- GET  /api/health
- CORS + JSON body parsing
- Reads .env from the project root (same dir as this file's parent)
- Uses env vars: OPENAI_API_KEY, OPENAI_MODEL, OPENAI_MAX_TOKENS, OUTPUT_DIR, NODE_ENV, PORT
- Serves static files from web-ui/dist in production (NODE_ENV=production)
- Startup/shutdown logs similar to the Node server

Run:
  uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-3000}

This expects Python implementations in ./src/
"""
from __future__ import annotations

import asyncio
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

# -----------------------------------------------------------------------------
# Paths & env loading
# -----------------------------------------------------------------------------
APP_DIR = Path(__file__).resolve().parent.parent  # project root
ENV_PATH = APP_DIR / ".env"

try:
    from dotenv import load_dotenv  # type: ignore
    load_dotenv(dotenv_path=ENV_PATH, override=False)
except Exception:
    # Minimal manual .env reader (key=value per line)
    if ENV_PATH.exists():
        for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
            if not line or line.strip().startswith("#"):
                continue
            if "=" in line:
                k, v = line.split("=", 1)
                if k and v:
                    os.environ.setdefault(k.strip(), v.strip())

# -----------------------------------------------------------------------------
# Import EAGenerator
# -----------------------------------------------------------------------------
from src.generators.ea_generator import EAGenerator  # noqa: E402

# -----------------------------------------------------------------------------
# Models
# -----------------------------------------------------------------------------
class GenerateRequest(BaseModel):
    repositoryUrl: str = Field(..., description="Git repository URL or local path")
    changeRequest: str = Field(..., description="Plain‑English change request")
    generateImplementationPlan: bool = Field(False)
    generateTestStrategy: bool = Field(False)
    generateERDiagram: bool = Field(True)


class GenerateResponse(BaseModel):
    success: bool
    document: Optional[str] = None
    analysis: Optional[Dict[str, Any]] = None
    outputPath: Optional[str] = None
    error: Optional[str] = None


# -----------------------------------------------------------------------------
# App setup
# -----------------------------------------------------------------------------
# app = FastAPI(title="EA Generator API (FastAPI)")
app = FastAPI(
    title="EA Generator API (FastAPI)",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
)


# ALLOWED_ORIGINS = [
#     "http://localhost:3000",   # React CRA
#     " http://127.0.0.1:8000",   # Vite
#     "http://127.0.0.1:3000",
#     "https://inapposite-pamula-sailorly.ngrok-free.dev",
#     # If your frontend itself is on an ngrok dev server, add it here:
#     # "https://your-frontend.ngrok-free.dev",
# ]


# CORS (open like Express default used in the Node sample)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

logger = logging.getLogger("ea_api")
logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")


# -----------------------------------------------------------------------------
# Lifespan logs (startup/shutdown)
# -----------------------------------------------------------------------------
@app.on_event("startup")
async def on_startup() -> None:
    port = int(os.environ.get("PORT", "3000"))
    logger.info("🌟 EA Generator API Server (FastAPI) starting…")
    logger.info("📡 API base: http://localhost:%s/api", port)
    logger.info("🔑 OpenAI API Key configured: %s", bool(os.environ.get("OPENAI_API_KEY")))
    logger.info("🏥 Health check: http://localhost:%s/api/health", port)
    if os.environ.get("NODE_ENV") != "production":
        logger.info("🎨 Start the web UI with: cd web-ui && npm run dev")


@app.on_event("shutdown")
async def on_shutdown() -> None:
    logger.info("👋 Shutting down gracefully…")


# -----------------------------------------------------------------------------
# Routes
# -----------------------------------------------------------------------------
@app.post("/api/generate", response_model=GenerateResponse)
async def generate_endpoint(payload: GenerateRequest) -> JSONResponse:
    logger.info("📥 Received generate request: %s", payload.dict())

    if not os.environ.get("OPENAI_API_KEY"):
        raise HTTPException(
            status_code=500,
            detail="OpenAI API key not configured. Please set OPENAI_API_KEY environment variable.",
        )

    logger.info("🚀 Starting EA generation…")

    max_tokens_env = os.environ.get("OPENAI_MAX_TOKENS")
    max_tokens = int(max_tokens_env) if (max_tokens_env and max_tokens_env.isdigit()) else None

    generator = EAGenerator(
        verbose=True,
        openai_api_key=os.environ.get("OPENAI_API_KEY"),
        model=os.environ.get("OPENAI_MODEL"),
        max_tokens=max_tokens,
        output_dir=os.environ.get("OUTPUT_DIR"),
    )

    try:
        maybe_coro = generator.generate(
            payload.repositoryUrl,
            payload.changeRequest,
            {
                "generateImplementationPlan": payload.generateImplementationPlan,
                "generateTestStrategy": payload.generateTestStrategy,
                "generateERDiagram": payload.generateERDiagram,
            },
        )
        if asyncio.iscoroutine(maybe_coro):
            result = await maybe_coro  # type: ignore
        else:
            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(None, lambda: maybe_coro)

        logger.info(
            "✅ Generation result: success=%s hasDocument=%s hasAnalysis=%s",
            result.get("success"),
            bool(result.get("document")),
            bool(result.get("analysis")),
        )

        if result.get("success"):
            body = GenerateResponse(
                success=True,
                document=result.get("document"),
                analysis=result.get("analysis"),
                outputPath=result.get("outputPath"),
            )
            return JSONResponse(status_code=200, content=body.dict())
        else:
            raise HTTPException(status_code=500, detail=result.get("error") or "Generation failed")

    except Exception as e:
        logger.exception("❌ API Error: %s", e)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/health")
async def health() -> Dict[str, Any]:
    from datetime import datetime, timezone
    return {
        "status": "healthy",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "openaiConfigured": bool(os.environ.get("OPENAI_API_KEY")),
    }


# -----------------------------------------------------------------------------
# Static file serving in production (NODE_ENV=production)
# -----------------------------------------------------------------------------
if os.environ.get("NODE_ENV") == "production":
    web_ui_path = APP_DIR / "web-ui" / "dist"
    if web_ui_path.exists():
        app.mount(
            "/",
            StaticFiles(directory=str(web_ui_path), html=True),
            name="static",
        )
