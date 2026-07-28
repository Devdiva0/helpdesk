import os
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from app.database import Base, engine
from app.routers import tickets, admin

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Helpdesk RL Environment",
    description="A simulated B2B helpdesk used as an RL/agentic-eval environment.",
    version="0.1.0",
)

STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")
if os.path.exists(STATIC_DIR):
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

app.include_router(tickets.router, tags=["helpdesk"])
app.include_router(admin.router, tags=["admin"])


@app.get("/", response_class=FileResponse)
def root():
    index_path = os.path.join(STATIC_DIR, "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)
    return {
        "message": "Helpdesk RL Environment API is running successfully!",
        "docs": "/docs",
        "health": "/health"
    }


@app.get("/health")
def health():
    return {"status": "ok"}
