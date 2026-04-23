import asyncio
import os
from app.checker import analyze_availability
from app.models import CheckRequest
from fastapi import FastAPI, HTTPException, Security
from fastapi.security.api_key import APIKeyHeader
import uvicorn

app = FastAPI()

API_KEY = ""
api_key_header = APIKeyHeader(name="X-API-Key")

@app.post("/check-batch")
async def check_batch(request: CheckRequest, api_key: str = Security(api_key_header)):
    if api_key != API_KEY:
        raise HTTPException(status_code=403, detail="Я не попадусь на крючок дважды")
    
    tasks = [analyze_availability(url, timeout=request.timeout) for url in request.urls]
    results = await asyncio.gather(*tasks)
    return [res.dict() for res in results]
