from fastapi import FastAPI
from app.database import Base, engine
from app.routers import tickets, admin

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Helpdesk RL Environment",
    description="A simulated B2B helpdesk used as an RL/agentic-eval environment.",
    version="0.1.0",
)

app.include_router(tickets.router, tags=["helpdesk"])
app.include_router(admin.router, tags=["admin"])


@app.get("/health")
def health():
    return {"status": "ok"}
