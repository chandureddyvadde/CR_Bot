---
title: DevOps Incident Response OpenEnv
emoji: 🚨
colorFrom: red
colorTo: yellow
sdk: docker
app_file: app.py
pinned: false
---

# 🚨 DevOps Incident Response OpenEnv

A production-grade Reinforcement Learning environment simulating real-world DevOps incident response.

Agents diagnose and resolve infrastructure incidents using:
- Multi-step decision making
- Cascading failure dynamics
- SLA-based rewards

---

## ⚙️ Features

- 🔁 Step-based RL environment (`reset`, `step`, `state`)
- 📊 Real-time system metrics (CPU, memory, latency)
- 🚨 Alert-driven incident simulation
- 🧠 Context-aware actions
- 🎯 Reward shaping (not binary)

---

## 🧩 Tasks

| ID | Difficulty | Description |
|----|-----------|------------|
| easy_cpu_spike | Easy | CPU spike on API |
| medium_memory_db | Medium | Memory leak + DB issue |
| hard_cascading_failure | Hard | Deployment → cache → system failure |

---

## ⚡ API Endpoints

| Endpoint | Method | Description |
|----------|--------|------------|
| `/health` | GET | Check server |
| `/reset` | POST | Start new episode |
| `/step` | POST | Perform action |
| `/state` | GET | Current state |
| `/tasks` | GET | Available tasks |

---

## 🚀 Running Locally

```bash
pip install -r requirements.txt
uvicorn main_1:app --host 0.0.0.0 --port 8000