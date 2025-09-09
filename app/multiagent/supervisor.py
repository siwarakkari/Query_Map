# app/multiagent/supervisor.py
import os
import json
import logging
import re
import asyncio
from typing import List, Dict, Any
from datetime import datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

import httpx
from app.multiagent.agents.commercial_agent import normalize_commercial
from app.multiagent.agents.const_agent import normalize_const

router = APIRouter(prefix="/multiagent", tags=["multiagent"])

# ----------------- Models -----------------
class QueryRequest(BaseModel):
    query: str

class AgentMessage(BaseModel):
    sender: str
    content: str
    timestamp: str = Field(default_factory=lambda: datetime.utcnow().isoformat() + "Z")
    metadata: Dict = Field(default_factory=dict)

# ----------------- Azure OpenAI Config -----------------
AZURE_ENDPOINT = os.getenv("AZURE_OPENAI_ENDPOINT")
AZURE_DEPLOYMENT_NAME = os.getenv("AZURE_OPENAI_DEPLOYMENT_NAME")
AZURE_API_VERSION = os.getenv("AZURE_OPENAI_API_VERSION", "2024-02-15-preview")
AZURE_API_KEY = os.getenv("AZURE_OPENAI_API_KEY")

# ----------------- Call Azure Chat -----------------
async def call_azure_chat(system_prompt: str, user_prompt: str, max_tokens: int = 128) -> str:
    """
    Small async wrapper for Azure OpenAI chat completions.
    Returns assistant text or raises an exception.
    """
    if not (AZURE_ENDPOINT and AZURE_DEPLOYMENT_NAME and AZURE_API_KEY):
        raise RuntimeError("Azure OpenAI config is missing (check AZURE_OPENAI_ENDPOINT, AZURE_OPENAI_DEPLOYMENT_NAME, AZURE_OPENAI_API_KEY).")

    url = f"{AZURE_ENDPOINT.rstrip('/')}/openai/deployments/{AZURE_DEPLOYMENT_NAME}/chat/completions?api-version={AZURE_API_VERSION}"
    headers = {"Content-Type": "application/json", "api-key": AZURE_API_KEY}

    payload = {
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ],
        "max_completion_tokens": max_tokens,
    }

    logging.getLogger(__name__).info(f"Calling Azure OpenAI: {url}")
    logging.getLogger(__name__).debug(f"Payload: {json.dumps(payload, ensure_ascii=False)}")

    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(url, json=payload, headers=headers)
        if resp.status_code != 200:
            logging.getLogger(__name__).error(f"Azure OpenAI returned {resp.status_code}: {resp.text}")
        resp.raise_for_status()
        body = resp.json()
        return body["choices"][0]["message"]["content"].strip()

# ----------------- Load prompts -----------------
PROMPTS_PATH = "app/multiagent/agent_prompts.json"

def load_prompts(path: str = PROMPTS_PATH) -> Dict[str, Dict[str, str]]:
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        logging.getLogger(__name__).exception("Could not load prompts from %s", path)
        return {}

PROMPTS = load_prompts()

# ----------------- Merge helper -----------------
def merge_results(a: List[Dict[str, Any]], b: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seen = set()
    out = []
    for item in (a or []) + (b or []):
        key = (item.get("view"), item.get("field"))
        if key not in seen:
            seen.add(key)
            out.append(item)
    return out

# ----------------- Supervisor Endpoint -----------------
@router.post("/normalize_query")
async def multiagent_normalize(request: QueryRequest) -> Dict[str, Any]:

    query_text = request.query.strip()
    conversation: List[AgentMessage] = [AgentMessage(sender="user", content=query_text)]

    sup_prompt = PROMPTS.get("supervisor", {
        "system": "You are a supervisor who must decide which DB table is relevant for a user request.",
        "instructions": "Reply with exactly one word: 'commercial' (for commercial_license), 'construction' (for const_license_mv), or 'both' if ambiguous. Query: {goal}"
    })
    system_text = sup_prompt["system"]
    user_text = sup_prompt["instructions"].format(goal=query_text)

    try:
        supervisor_answer = await call_azure_chat(system_text, user_text,  max_tokens=80)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Supervisor error: {str(e)}")

    conversation.append(AgentMessage(sender="supervisor", content=supervisor_answer))
    normalized_answer = supervisor_answer.lower().strip()

    if "commercial" in normalized_answer or re.search(r"تج|تجارية|محل", normalized_answer):
        chosen = "commercial"
    elif "construction" in normalized_answer or re.search(r"بناء|مقاول|تصريح|إنشاء", normalized_answer):
        chosen = "construction"
    elif "both" in normalized_answer:
        chosen = "both"
    else:
        if re.search(r"بناء|تصريح|مقاول", query_text):
            chosen = "construction"
        elif re.search(r"تج|محل|تجارية|رخص", query_text):
            chosen = "commercial"
        else:
            chosen = "commercial"

    try:
        if chosen == "commercial":
            agent_res = await normalize_commercial(query_text)    
            final_table = "commercial_license"
            corrected = agent_res
        elif chosen == "construction":
            agent_res = await normalize_const(query_text)
            final_table = "const_license_mv"
            corrected = agent_res
        else:  # both
            comm_task = normalize_commercial(query_text)
            const_task = normalize_const(query_text)
            comm_res, const_res = await asyncio.gather(comm_task, const_task)
            corrected = merge_results(comm_res, const_res)
            final_table = "both"
    except Exception as e:
        logging.getLogger(__name__).exception("Agent processing error")
        raise HTTPException(status_code=500, detail=f"Agent error: {str(e)}")

    return {
        "table_used": final_table,
        "corrected_value": corrected,
        "conversation": [m.dict() for m in conversation]
    }
