from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from ..env import get_env
from ..tasks import list_tasks

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/reset")
def reset(request: dict = {}):
    env = get_env()
    return env.reset(task_id=request.get("task_id", "easy_cpu_spike"))

@app.post("/step")
def step(action: dict = {}):
    env = get_env()
    return env.step(action)

@app.get("/state")
def state():
    return get_env().get_state()

@app.get("/tasks")
def tasks():
    return {"tasks": list_tasks()}