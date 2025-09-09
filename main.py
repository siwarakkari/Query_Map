from fastapi import FastAPI
from pydantic import BaseModel
from app.adapters.outbound.vectordb_adapter import VectorDBAdapter
from app.config.bootstrap import build_app_services
from app.multiagent.supervisor import router as multiagent_router

import utils.transport
import utils.session
app = FastAPI(title="Hexagonal NL2SQL Normalizer", version="1.0.0")

app.include_router(multiagent_router)

class QueryRequest(BaseModel):
    field: str
    text:str
    n_results: int = 3

class NormalizeRequest(BaseModel):
    query: str

adapter = VectorDBAdapter()


services = build_app_services()
@app.get("/create_vector_db")
def create_vector_db():
    results = adapter.build()
    return results

@app.get("/get_vector_db_content")
def get_vector_db_content():
    results = adapter.get_db_content()
    return results

@app.post("/search")
async def search(req: QueryRequest):
    results = await adapter.find_closest(req.field, req.text,req.n_results)
    return results

@app.post("/normalize_SQL")
async def normalize(req: NormalizeRequest):
    columns_names=adapter.get_columns()
    corrected = await services["normalize_use_case"].run(req.query,columns_names=columns_names)
    return {"corrected_value": [cv.__dict__ for cv in corrected]}

@app.get("/")
def root():
    return {"status": "ok", "message": "Chroma Vector API running 🚀"}