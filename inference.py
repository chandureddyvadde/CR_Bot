"""
Baseline inference script for DevOps Incident Response OpenEnv.
Uses an LLM agent (via OpenAI-compatible API) to solve incidents.

Required environment variables:
    API_BASE_URL   - Base URL of the OpenAI-compatible API
    MODEL_NAME     - Model identifier (e.g., gpt-4o, meta-llama/Llama-3-70b-instruct)
    HF_TOKEN       - HuggingFace token (used as API key for HF Inference Endpoints)

Log format (strict):
    [START]
    [STEP] step=X reward=Y done=Z
    [END]
"""
import os
import sys
import json
import time
import requests
from typing import Any, Dict, List, Optional
from openai import OpenAI

# ─────────────────────────────────────────────────────────────────────────────
# Configuration from environment variables
# ─────────────────────────────────────────────────────────────────────────────
API_BASE_URL: str = os.environ.get("API_BASE_URL", "http://localhost:8000")
MODEL_NAME: str = os.environ.get("MODEL_NAME", "gpt-4o")
HF_TOKEN: str = os.environ.get("HF_TOKEN", "")

# LLM inference endpoint (OpenAI-compatible)
LLM_BASE_URL: str = os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1")
OPENAI_API_KEY: str = os.environ.get("OPENAI_API_KEY", HF_TOKEN or "dummy-key")

# Task to run (can be overridden via env)
TASK_ID: str = os.environ.get("TASK_ID", "easy_cpu_spike")
MAX_RETRIES: int = 3

# ─────────────────────────────────────────────────────────────────────────────
# Environment client
# ─────────────────────────────────────────────────────────────────────────────

def env_reset(task_id: str = TASK_ID) -> Dict[str, Any]:
    resp = requests.post(f"{API_BASE_URL}/reset", json={"task_id": task_id}, timeout=30)
    resp.raise_for_status()
    return resp.json()


def env_step(action_type: str, target_service: str, parameters: Optional[Dict] = None) -> Dict[str, Any]:
    payload = {
        "action_type": action_type,
        "target_service": target_service,
        "parameters": parameters or {},
    }
    resp = requests.post(f"{API_BASE_URL}/step", json=payload, timeout=30)
    resp.raise_for_status()
    return resp.json()


def env_state() -> Dict[str, Any]:
    resp = requests.get(f"{API_BASE_URL}/state", timeout=30)
    resp.raise_for_status()
    return resp.json()

# ─────────────────────────────────────────────────────────────────────────────
# LLM agent
# ─────────────────────────────────────────────────────────────────────────────

SYSTEM_PROMPT = """You are an expert Site Reliability Engineer (SRE) responding to production incidents.
You will receive the current state of a production environment and must choose one action to take.

Available actions:
- scale_up: Add replicas to distribute load (reduces CPU, latency)
- scale_down: Remove replicas
- restart_service: Restart a service (clears memory/state, brief downtime)
- rollback_deployment: Rollback to previous version (essential for deployment-caused incidents)
- increase_timeout: Increase request timeout (reduces errors, masks root cause)
- clear_cache: Clear cache data (essential for cache corruption/memory issues)
- notify_team: Notify on-call team (good practice, no technical effect)
- run_diagnostic: Gather diagnostic information
- reroute_traffic: Redirect traffic from degraded service
- throttle_requests: Reduce incoming request rate
- kill_process: Kill runaway process (aggressive, use for CPU/memory spikes)
- patch_config: Apply configuration patch

Respond ONLY with valid JSON in this exact format:
{
  "action_type": "<action>",
  "target_service": "<service_name>",
  "reasoning": "<brief explanation>"
}

Think step by step:
1. What is the root cause?
2. Which service needs attention most urgently?
3. What action will most effectively reduce the incident?
4. Will this action have side effects?
"""


def build_user_prompt(observation: Dict[str, Any], task_description: str, history: List[str]) -> str:
    services_summary = []
    for svc in observation.get("services", []):
        services_summary.append(
            f"  - {svc['name']}: status={svc['status']}, "
            f"cpu={svc['cpu_percent']:.1f}%, mem={svc['memory_percent']:.1f}%, "
            f"error_rate={svc['error_rate']:.3f}, latency={svc['latency_ms']:.0f}ms, "
            f"replicas={svc['replicas']}"
        )

    alerts_summary = [
        f"  - [{a['type'].upper()}] {a['service']}: {a['value']}"
        for a in observation.get("alerts", [])
    ]

    history_str = "\n".join(history[-5:]) if history else "  None yet"

    prompt = f"""## Incident Task
{task_description}

## Current State (Step {observation.get('step', 0)}/{observation.get('max_steps', 0)})
SLA Breach Risk: {observation.get('sla_breach_risk', 0):.2%}
Steps Remaining: {observation.get('steps_remaining', 0)}

## Services
{chr(10).join(services_summary)}

## Active Alerts ({observation.get('active_alert_count', 0)})
{chr(10).join(alerts_summary) if alerts_summary else '  None'}

## Recent Actions
{history_str}

## Instruction
Choose the single most impactful action right now. Respond ONLY with JSON."""

    return prompt


def query_llm(client: OpenAI, messages: List[Dict]) -> str:
    """Query LLM with retry logic."""
    for attempt in range(MAX_RETRIES):
        try:
            response = client.chat.completions.create(
                model=MODEL_NAME,
                messages=messages,
                max_tokens=256,
                temperature=0.2,
            )
            return response.choices[0].message.content.strip()
        except Exception as e:
            if attempt == MAX_RETRIES - 1:
                raise
            time.sleep(2 ** attempt)
    return ""


def parse_action(llm_output: str) -> Dict[str, Any]:
    """Parse LLM JSON output with fallback."""
    try:
        # Strip markdown code fences if present
        clean = llm_output.strip()
        if clean.startswith("```"):
            clean = clean.split("```")[1]
            if clean.startswith("json"):
                clean = clean[4:]
        return json.loads(clean.strip())
    except (json.JSONDecodeError, IndexError):
        # Fallback: safe default action
        return {
            "action_type": "run_diagnostic",
            "target_service": "api-gateway",
            "reasoning": "JSON parse failed, running diagnostic as safe default",
        }


def rule_based_action(observation: Dict[str, Any], task_id: str) -> Dict[str, Any]:
    """Simple rule-based agent for demo without API keys."""
    services = observation.get("services", [])
    alerts = observation.get("alerts", [])

    if task_id == "easy_cpu_spike":
        # Rule: If api-gateway CPU > 85, scale_up
        for svc in services:
            if svc["name"] == "api-gateway" and svc["cpu_percent"] > 85:
                return {
                    "action_type": "scale_up",
                    "target_service": "api-gateway",
                    "reasoning": "CPU spike detected, scaling up api-gateway",
                }
        # If no high CPU, run diagnostic
        return {
            "action_type": "run_diagnostic",
            "target_service": "api-gateway",
            "reasoning": "No immediate issues, running diagnostic",
        }

    # Default for other tasks
    return {
        "action_type": "run_diagnostic",
        "target_service": "api-gateway",
        "reasoning": "Rule-based fallback for demo",
    }


# ─────────────────────────────────────────────────────────────────────────────
# Main inference loop
# ─────────────────────────────────────────────────────────────────────────────

def run_inference(task_id: str = TASK_ID) -> None:
    # Initialize LLM client
    client = OpenAI(
        api_key=OPENAI_API_KEY,
        base_url=LLM_BASE_URL,
    )

    # Reset environment
    reset_result = env_reset(task_id=task_id)
    task_description = reset_result["task_description"]
    observation = reset_result["observation"]

    history: List[str] = []
    step_num = 0
    done = False

    print("[START]")

    while not done:
        step_num += 1

        # Build prompt and query LLM
        user_msg = build_user_prompt(observation, task_description, history)
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_msg},
        ]

        try:
            llm_output = query_llm(client, messages)
            parsed = parse_action(llm_output)
        except Exception as e:
            # Rule-based fallback for demo (no API keys needed)
            parsed = rule_based_action(observation, task_id)

        action_type = parsed.get("action_type", "run_diagnostic")
        target_service = parsed.get("target_service", "api-gateway")
        reasoning = parsed.get("reasoning", "")

        # Execute action
        try:
            step_result = env_step(
                action_type=action_type,
                target_service=target_service,
            )
        except Exception as e:
            # If action fails, skip and continue
            step_result = {
                "reward": 0.0,
                "done": False,
                "observation": observation,
                "info": {},
            }

        reward = step_result["reward"]
        done = step_result["done"]
        observation = step_result["observation"]

        # Track history
        history.append(f"Step {step_num}: {action_type}({target_service}) → reward={reward:.4f}")

        # EXACT required log format
        print(f"[STEP] step={step_num} reward={reward} done={done}")

        if done:
            break

    print("[END]")

    # Summary (outside required log format)
    final_state = env_state()
    print(f"\n--- Episode Summary ---")
    print(f"Task: {task_id}")
    print(f"Steps: {step_num}")
    print(f"Cumulative Reward: {final_state.get('cumulative_reward', 0.0):.4f}")
    print(f"Success: {observation.get('success', False)}")


if __name__ == "__main__":
    task = sys.argv[1] if len(sys.argv) > 1 else TASK_ID
    run_inference(task_id=task)
