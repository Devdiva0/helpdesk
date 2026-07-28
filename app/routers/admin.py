"""
Environment control-plane endpoints — resetting state between episodes is
a first-class operation in any RL environment, so it gets its own router
rather than being a side effect of something else.
"""
from fastapi import APIRouter
from app.seed import seed_environment

router = APIRouter()


@router.post("/admin/reset")
def reset_environment():
    seed_environment()
    return {"status": "reset"}
