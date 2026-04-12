"""
DevOps Incident Response RL Environment — core simulation engine.
Manages state transitions, applies action effects, and coordinates grading.
"""
import copy
import random
from typing import Any, Dict, List, Optional, Tuple

from models import (
    Action, ResetResult, StepResult, ServiceStatus, Severity
)
from tasks import get_task
from grader import (
    ACTION_EFFECTS, check_success, compute_step_reward,
    detect_bad_action, _estimate_sla_risk
)


# Deterministic noise seed per step for reproducibility during eval
_NOISE_SEED = 42


class IncidentEnv:
    """
    Stateful DevOps Incident Response environment.
    One instance per session (managed by FastAPI lifespan).
    """

    def __init__(self):
        self._state: Optional[Dict[str, Any]] = None
        self._task: Optional[Dict[str, Any]] = None
        self._step_count: int = 0
        self._done: bool = False
        self._cumulative_reward: float = 0.0
        self._actions_taken: List[str] = []
        self._rng = random.Random(_NOISE_SEED)

    # ─────────────────────────────────────────────────────────────
    # Public API
    # ─────────────────────────────────────────────────────────────

    def reset(self, task_id: str = "easy_cpu_spike") -> ResetResult:
        self._task = get_task(task_id)
        self._state = copy.deepcopy(self._task["initial_state"])
        self._step_count = 0
        self._done = False
        self._cumulative_reward = 0.0
        self._actions_taken = []
        self._rng = random.Random(_NOISE_SEED)

        return ResetResult(
            observation=self._build_observation(),
            task_id=task_id,
            task_description=self._task["description"],
            max_steps=self._task["max_steps"],
            action_space=list(ACTION_EFFECTS.keys()),
        )

    def step(self, action: Action) -> StepResult:
        if self._state is None or self._task is None:
            raise RuntimeError("Environment not initialized. Call /reset first.")
        if self._done:
            raise RuntimeError("Episode is done. Call /reset to start a new episode.")

        prev_services = copy.deepcopy(self._state["services"])

        # Apply action effects to state
        bad_penalty = detect_bad_action(action.dict(), self._task)
        self._apply_action(action, bad_penalty)

        # Natural degradation: untreated issues worsen over time
        self._apply_natural_degradation()

        self._step_count += 1
        self._actions_taken.append(f"{action.action_type}:{action.target_service}")

        # Check terminal conditions
        success = check_success(self._state["services"], self._task)
        timeout = self._step_count >= self._task["max_steps"]
        self._done = success or timeout

        # Compute reward
        reward, breakdown = compute_step_reward(
            prev_services=prev_services,
            curr_services=self._state["services"],
            action=action.dict(),
            task=self._task,
            step=self._step_count,
            done=self._done,
            success=success,
            bad_action_penalty=bad_penalty,
        )

        self._cumulative_reward += reward

        # Update alerts
        self._refresh_alerts()

        obs = self._build_observation()
        obs["reward_breakdown"] = breakdown
        obs["success"] = success
        obs["timeout"] = timeout and not success

        return StepResult(
            observation=obs,
            reward=round(reward, 6),
            done=self._done,
            info={
                "step": self._step_count,
                "cumulative_reward": round(self._cumulative_reward, 6),
                "success": success,
                "actions_taken": self._actions_taken,
                "bad_action_penalty": bad_penalty,
                "reward_breakdown": breakdown,
            }
        )

    def get_state(self) -> Dict[str, Any]:
        if self._state is None:
            return {"status": "not_initialized"}
        obs = self._build_observation()
        obs["task_id"] = self._task["id"] if self._task else None
        obs["cumulative_reward"] = round(self._cumulative_reward, 6)
        obs["done"] = self._done
        return obs

    # ─────────────────────────────────────────────────────────────
    # Internal helpers
    # ─────────────────────────────────────────────────────────────

    def _apply_action(self, action: Action, bad_penalty: float) -> None:
        """Apply action deltas to target service, with context-awareness."""
        effects = ACTION_EFFECTS.get(action.action_type)
        if effects is None:
            return  # unknown action → no effect, implicit penalty via no progress

        target_name = action.target_service
        services = self._state["services"]
        svc = next((s for s in services if s["name"] == target_name), None)
        if svc is None:
            return  # target not found → no effect

        # Check context-specific effectiveness
        alerts = self._state.get("alerts", [])
        alert_types_for_target = {a["type"] for a in alerts if a.get("service") == target_name}

        only_for = effects.get("only_effective_for_alert")
        effectiveness = 1.0
        if only_for and only_for not in alert_types_for_target:
            effectiveness = 0.2  # action exists but isn't appropriate — minimal effect

        # Scale effects by effectiveness
        def delta(key: str, floor: float = 0.0, ceiling: float = 100.0) -> None:
            d = effects.get(key, 0.0) * effectiveness
            svc[key.replace("_delta", "")] = max(
                floor, min(ceiling, svc.get(key.replace("_delta", ""), 0.0) + d)
            )

        svc["cpu_percent"] = max(0.0, min(100.0,
            svc["cpu_percent"] + effects.get("cpu_delta", 0.0) * effectiveness))
        svc["memory_percent"] = max(0.0, min(100.0,
            svc["memory_percent"] + effects.get("memory_delta", 0.0) * effectiveness))
        svc["error_rate"] = max(0.0, min(1.0,
            svc["error_rate"] + effects.get("error_rate_delta", 0.0) * effectiveness))
        svc["latency_ms"] = max(10.0,
            svc["latency_ms"] + effects.get("latency_delta", 0.0) * effectiveness)
        svc["replicas"] = max(1, min(20,
            svc["replicas"] + effects.get("replicas_delta", 0)))

        # Transient error spike on disruptive actions (restart, kill)
        spike = effects.get("transient_error_spike", 0.0)
        if spike > 0:
            svc["error_rate"] = min(1.0, svc["error_rate"] + spike * (1.0 - effectiveness * 0.5))

        # Update service status based on metrics
        svc["status"] = self._classify_status(svc)

        # Bad action can worsen the service
        if bad_penalty > 0.0:
            svc["cpu_percent"] = min(100.0, svc["cpu_percent"] + 15.0 * bad_penalty)
            svc["error_rate"] = min(1.0, svc["error_rate"] + 0.10 * bad_penalty)

    def _apply_natural_degradation(self) -> None:
        """
        Untreated degraded services worsen each step.
        Adds realism and pressures agent to act efficiently.
        """
        for svc in self._state["services"]:
            if svc["status"] in (ServiceStatus.DEGRADED, ServiceStatus.DOWN):
                # Small random degradation (seeded for reproducibility)
                noise = self._rng.uniform(0.0, 1.0)
                if noise > 0.6:
                    svc["cpu_percent"] = min(100.0, svc["cpu_percent"] + self._rng.uniform(0.5, 2.0))
                    svc["error_rate"] = min(1.0, svc["error_rate"] + self._rng.uniform(0.001, 0.005))

                # Cascade: downstream services of down service degrade
                if svc["status"] == ServiceStatus.DOWN:
                    for other in self._state["services"]:
                        if other["name"] != svc["name"] and other["status"] == ServiceStatus.HEALTHY:
                            other["error_rate"] = min(1.0, other["error_rate"] + 0.005)

            svc["status"] = self._classify_status(svc)

    def _classify_status(self, svc: Dict[str, Any]) -> ServiceStatus:
        """Classify service status from its metrics."""
        if svc["error_rate"] > 0.5 or svc["cpu_percent"] > 98.0:
            return ServiceStatus.DOWN
        elif svc["error_rate"] > 0.10 or svc["cpu_percent"] > 80.0 or svc["latency_ms"] > 800.0:
            return ServiceStatus.DEGRADED
        elif svc["error_rate"] > 0.03 or svc["latency_ms"] > 400.0:
            return ServiceStatus.RECOVERING
        return ServiceStatus.HEALTHY

    def _refresh_alerts(self) -> None:
        """Recompute active alerts based on current service state."""
        alerts = []
        for svc in self._state["services"]:
            if svc["cpu_percent"] > 85.0:
                alerts.append({"type": "cpu_spike", "service": svc["name"],
                                "value": svc["cpu_percent"], "threshold": 85.0})
            if svc["memory_percent"] > 80.0:
                alerts.append({"type": "memory_leak", "service": svc["name"],
                                "value": svc["memory_percent"], "threshold": 80.0})
            if svc["error_rate"] > 0.10:
                alerts.append({"type": "error_rate_high", "service": svc["name"],
                                "value": svc["error_rate"], "threshold": 0.10})
            if svc["latency_ms"] > 800.0:
                alerts.append({"type": "latency_high", "service": svc["name"],
                                "value": svc["latency_ms"], "threshold": 800.0})
        self._state["alerts"] = alerts

    def _build_observation(self) -> Dict[str, Any]:
        """Build the observation dict returned to the agent."""
        services = self._state["services"]
        alerts = self._state.get("alerts", [])
        sla_risk = _estimate_sla_risk(services, self._task) if self._task else 0.0

        return {
            "step": self._step_count,
            "max_steps": self._task["max_steps"] if self._task else 0,
            "severity": self._task["severity"] if self._task else Severity.LOW,
            "services": services,
            "alerts": alerts,
            "active_alert_count": len(alerts),
            "sla_breach_risk": round(sla_risk, 4),
            "sla_breach_threshold": self._task.get("sla_breach_threshold", 0.5) if self._task else 0.5,
            "steps_remaining": (self._task["max_steps"] - self._step_count) if self._task else 0,
            "done": self._done,
            "cumulative_reward": round(self._cumulative_reward, 6),
            "actions_taken_count": len(self._actions_taken),
            "last_action": self._actions_taken[-1] if self._actions_taken else None,
        }


# Singleton instance — one environment per server process
_env_instance = IncidentEnv()


def get_env() -> IncidentEnv:
    return _env_instance
