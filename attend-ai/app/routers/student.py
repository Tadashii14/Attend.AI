from fastapi import APIRouter


router = APIRouter(prefix="/student", tags=["student"])

# Manual join removed: attendance must be via face verification or admin auto-identify


