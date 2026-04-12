"""
Deterministic grader for DevOps Incident Response environment.
Rewards are shaped signals in [0.0, 1.0] — never binary.
"""
from typing import Any, Dict, List, Tuple
import math


# ─────────────────────────────────────────────────────────────────────────────
# Action effectiveness table — maps (action_type, context) → delta modifiers
# ─────────────────────────────────────────────────────────────────────────────
ACTION_EFFECTS: Dict[str, Dict[str, Any]] = {
    "scale_up": {
        "cpu_delta": -20.0,         # scaling reduces per-replica CPU
        "latency_delta": -150.0,
        "error_rate_delta": -0.04,
        "replicas_delta": 2,
        "memory_delta": 5.0,        # slight memory increase
        "description": "Add replicas to distribute load",
    },
    "scale_down": {
        "cpu_delta": 15.0,
        "latency_delta": 80.0,
        "error_rate_delta": 0.02,
        "replicas_delta": -1,
        "memory_delta": -5.0,
        "description": "Remove replicas",
    },
    "restart_service": {
        "cpu_delta": -30.0,
        "memory_delta": -40.0,      # clears memory leak
        "error_rate_delta": -0.10,
        "latency_delta": -200.0,
        "replicas_delta": 0,
        "description": "Restart clears memory/state but causes brief downtime",
        "transient_error_spike": 0.15,  # brief error spike on restart
    },
    "rollback_deployment": {
        "cpu_delta": -50.0,
        "memory_delta": -50.0,
        "error_rate_delta": -0.60,
        "latency_delta": -5000.0,
        "replicas_delta": 0,
        "description": "Rollback bad deployment — most effective for deployment-caused incidents",
        "only_effective_for_alert": "deployment_rollout",
    },
    "increase_timeout": {
        "latency_delta": 200.0,     # masks problem, doesn't fix it
        "error_rate_delta": -0.05,
        "cpu_delta": 2.0,
        "memory_delta": 0.0,
        "replicas_delta": 0,
        "description": "Increases timeout — reduces errors but hides root cause",
    },
    "clear_cache": {
        "memory_delta": -45.0,
        "cpu_delta": -15.0,
        "latency_delta": 50.0,      # brief latency spike while cache warms
        "error_rate_delta": -0.20,
        "replicas_delta": 0,
        "description": "Clear cache — essential for cache corruption issues",
        "only_effective_for_alert": "memory_leak",
    },
    "notify_team": {
        "cpu_delta": 0.0,
        "memory_delta": 0.0,
        "error_rate_delta": 0.0,
        "latency_delta": 0.0,
        "replicas_delta": 0,
        "description": "Notify on-call team — no technical effect but good practice",
        "process_reward": 0.05,
    },
    "run_diagnostic": {
        "cpu_delta": 2.0,           # slight CPU from diagnostic tooling
        "memory_delta": 0.0,
        "error_rate_delta": 0.0,
        "latency_delta": 0.0,
        "replicas_delta": 0,
        "description": "Gather diagnostic data — reveals hidden metrics",
        "reveals_info": True,
        "process_reward": 0.03,
    },
    "reroute_traffic": {
        "cpu_delta": -25.0,
        "latency_delta": -100.0,
        "error_rate_delta": -0.08,
        "memory_delta": 0.0,
        "replicas_delta": 0,
        "description": "Reroute traffic away from degraded service",
    },
    "throttle_requests": {
        "cpu_delta": -30.0,
        "latency_delta": -200.0,
        "error_rate_delta": 0.05,   # throttling causes some client errors
        "memory_delta": -5.0,
        "replicas_delta": 0,
        "description": "Throttle incoming requests — reduces load but degrades UX",
    },
    "kill_process": {
        "cpu_delta": -60.0,
        "memory_delta": -60.0,
        "error_rate_delta": -0.15,
        "latency_delta": -300.0,
        "replicas_delta": 0,
        "transient_error_spike": 0.30,
        "description": "Kill runaway process — aggressive but effective for CPU leaks",
    },
    "patch_config": {
        "cpu_delta": -10.0,
        "memory_delta": -10.0,
        "error_rate_delta": -0.08,
        "latency_delta": -100.0,
        "replicas_delta": 0,
        "description": "Apply config patch — targeted fix for misconfiguration",
    },
}


def compute_service_health_score(service: Dict[str, Any], criteria: Dict[str, str]) -> float:
    """Return 0.0–1.0 health score for a single service based on success criteria."""
    name = service["name"]
    score_components = []

    cpu_key = f"{name}_cpu_below"
    if cpu_key in criteria:
        target = criteria[cpu_key]
        actual = service["cpu_percent"]
        if actual <= target:
            score_components.append(1.0)
        else:
            # Partial: linear decay from target to target+40
            score_components.append(max(0.0, 1.0 - (actual - target) / 40.0))

    mem_key = f"{name}_memory_below"
    if mem_key in criteria:
        target = criteria[mem_key]
        actual = service["memory_percent"]
        if actual <= target:
            score_components.append(1.0)
        else:
            score_components.append(max(0.0, 1.0 - (actual - target) / 30.0))

    err_key = f"{name}_error_rate_below"
    if err_key in criteria:
        target = criteria[err_key]
        actual = service["error_rate"]
        if actual <= target:
            score_components.append(1.0)
        else:
            score_components.append(max(0.0, 1.0 - (actual - target) / 0.5))

    lat_key = f"{name}_latency_below"
    if lat_key in criteria:
        target = criteria[lat_key]
        actual = service["latency_ms"]
        if actual <= target:
            score_components.append(1.0)
        else:
            score_components.append(max(0.0, 1.0 - (actual - target) / 2000.0))

    return sum(score_components) / len(score_components) if score_components else 1.0


def compute_step_reward(
    prev_services: List[Dict[str, Any]],
    curr_services: List[Dict[str, Any]],
    action: Dict[str, Any],
    task: Dict[str, Any],
    step: int,
    done: bool,
    success: bool,
    bad_action_penalty: float = 0.0,
) -> Tuple[float, Dict[str, Any]]:
    """
    Compute shaped reward for a single step.

    Reward components:
      - progress_reward  : improvement in success criteria metrics (0–0.5)
      - process_reward   : good practice actions like notify, diagnostic (0–0.05)
      - time_penalty     : small penalty per step to encourage efficiency (−0.02/step)
      - bad_action_penalty: penalty for harmful actions (−0.1 to −0.3)
      - completion_bonus : large bonus for full resolution (0.3)
      - sla_penalty      : penalty proportional to SLA breach risk

    Final reward clamped to [0.0, 1.0]
    """
    criteria = task["success_criteria"]

    # Build service lookup
    prev_map = {s["name"]: s for s in prev_services}
    curr_map = {s["name"]: s for s in curr_services}

    # Progress score: average improvement across criteria
    prev_scores = []
    curr_scores = []
    for svc in curr_services:
        prev_svc = prev_map.get(svc["name"], svc)
        prev_scores.append(compute_service_health_score(prev_svc, criteria))
        curr_scores.append(compute_service_health_score(svc, criteria))

    prev_avg = sum(prev_scores) / len(prev_scores) if prev_scores else 0
    curr_avg = sum(curr_scores) / len(curr_scores) if curr_scores else 0

    progress_delta = curr_avg - prev_avg
    progress_reward = max(0.0, progress_delta) * 0.5  # improvement up to 0.5

    # Absolute progress shaping: partial credit for current state
    absolute_progress = curr_avg * 0.15  # always some signal

    # Process rewards for good practices
    action_def = ACTION_EFFECTS.get(action.get("action_type", ""), {})
    process_reward = action_def.get("process_reward", 0.0)

    # Time penalty (encourages efficiency)
    max_steps = task["max_steps"]
    time_penalty = -0.015 * (step / max_steps)

    # Bad action penalty
    penalty = -bad_action_penalty

    # Completion bonus
    completion_bonus = 0.30 if (done and success) else 0.0

    # Partial completion bonus (near success)
    partial_bonus = 0.0
    if curr_avg >= 0.8 and not success:
        partial_bonus = 0.05
    elif curr_avg >= 0.95 and not success:
        partial_bonus = 0.10

    # SLA breach penalty
    sla_risk = _estimate_sla_risk(curr_services, task)
    sla_penalty = -0.05 * sla_risk if sla_risk > 0.7 else 0.0

    raw_reward = (
        progress_reward
        + absolute_progress
        + process_reward
        + time_penalty
        + penalty
        + completion_bonus
        + partial_bonus
        + sla_penalty
    )

    # Clamp to [0.0, 1.0]
    final_reward = max(0.0, min(1.0, raw_reward))

    breakdown = {
        "progress_reward": round(progress_reward, 4),
        "absolute_progress": round(absolute_progress, 4),
        "process_reward": round(process_reward, 4),
        "time_penalty": round(time_penalty, 4),
        "bad_action_penalty": round(penalty, 4),
        "completion_bonus": round(completion_bonus, 4),
        "partial_bonus": round(partial_bonus, 4),
        "sla_penalty": round(sla_penalty, 4),
        "raw_reward": round(raw_reward, 4),
        "final_reward": round(final_reward, 4),
        "prev_health": round(prev_avg, 4),
        "curr_health": round(curr_avg, 4),
    }
    return final_reward, breakdown


def check_success(services: List[Dict[str, Any]], task: Dict[str, Any]) -> bool:
    """All success criteria must be met for episode success."""
    criteria = task["success_criteria"]
    svc_map = {s["name"]: s for s in services}

    for key, threshold in criteria.items():
        parts = key.rsplit("_", 2)
        if len(parts) < 3:
            continue
        # key format: {service_name}_{metric}_{direction}
        # e.g. "api-gateway_cpu_below"
        direction = parts[-1]   # "below"
        metric = parts[-2]      # "cpu", "latency", "error", "memory"
        svc_name = key[:-(len(metric) + len(direction) + 2)]

        svc = svc_map.get(svc_name)
        if svc is None:
            return False

        metric_map = {
            "cpu": "cpu_percent",
            "memory": "memory_percent",
            "error": "error_rate",
            "latency": "latency_ms",
        }
        field = metric_map.get(metric)
        if field is None:
            continue

        actual = svc.get(field, 999)
        if direction == "below" and actual > threshold:
            return False

    return True


def detect_bad_action(action: Dict[str, Any], task: Dict[str, Any]) -> float:
    """Return penalty amount (0.0–0.3) if action is harmful in this task context."""
    bad_actions = task.get("bad_actions", {})
    action_type = action.get("action_type", "")
    target = action.get("target_service", "")

    bad_targets = bad_actions.get(action_type, [])
    if target in bad_targets:
        return 0.25  # significant penalty

    return 0.0


def _estimate_sla_risk(services: List[Dict[str, Any]], task: Dict[str, Any]) -> float:
    """Heuristic SLA breach risk based on error rates and latency."""
    if not services:
        return 0.0
    max_error = max(s["error_rate"] for s in services)
    max_latency_norm = min(1.0, max(s["latency_ms"] for s in services) / 5000.0)
    return (max_error * 0.6 + max_latency_norm * 0.4)
