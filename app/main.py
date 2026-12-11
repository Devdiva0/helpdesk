from contextlib import asynccontextmanager
import os
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse

from app.database import Base, SessionLocal, engine
from app.models import Agent, Customer
from app.routers import tickets, admin
from app.seed import seed_environment


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        if db.query(Customer).count() == 0 and db.query(Agent).count() == 0:
            seed_environment()
    finally:
        db.close()
    yield


app = FastAPI(
    title="Helpdesk RL Environment",
    description="A simulated B2B helpdesk used as an RL/agentic-eval environment.",
    version="0.1.0",
    lifespan=lifespan,
)

STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")
if os.path.exists(STATIC_DIR):
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

app.include_router(tickets.router, tags=["helpdesk"])
app.include_router(admin.router, tags=["admin"])


@app.get("/")
def root():
    index_path = os.path.join(STATIC_DIR, "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)
    return JSONResponse({
        "message": "Helpdesk RL Environment API is running successfully!",
        "docs": "/docs",
        "health": "/health",
    })


@app.get("/health")
def health():
    return {"status": "ok"}
