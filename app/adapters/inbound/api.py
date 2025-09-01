from fastapi import APIRouter
from pydantic import BaseModel
from app.config.bootstrap import Services

router = APIRouter()

class NormalizeRequest(BaseModel):
    query: str

def get_router(services: Services):
    @router.post("/normalize")
    async def normalize(req: NormalizeRequest):
        corrected = await services["normalize_use_case"].run(req.query)
        return {"corrected_value": [cv.__dict__ for cv in corrected]}
    return router
