from pydantic import BaseModel, Field
from typing import Any, Dict, List, Optional
from enum import Enum


class Severity(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ServiceStatus(str, Enum):
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    DOWN = "down"
    RECOVERING = "recovering"


class AlertType(str, Enum):
    CPU_SPIKE = "cpu_spike"
    MEMORY_LEAK = "memory_leak"
    DISK_FULL = "disk_full"
    LATENCY_HIGH = "latency_high"
    ERROR_RATE_HIGH = "error_rate_high"
    DB_CONNECTION_POOL = "db_connection_pool"
    CASCADING_FAILURE = "cascading_failure"
    DEPLOYMENT_ROLLOUT = "deployment_rollout"


class Action(BaseModel):
    action_type: str = Field(..., description=(
        "One of: scale_up, scale_down, restart_service, rollback_deployment, "
        "increase_timeout, clear_cache, notify_team, run_diagnostic, "
        "reroute_traffic, throttle_requests, kill_process, patch_config"
    ))
    target_service: str = Field(..., description="Target service name")
    parameters: Optional[Dict[str, Any]] = Field(default_factory=dict)


class StepResult(BaseModel):
    observation: Dict[str, Any]
    reward: float = Field(..., ge=0.0, le=1.0)
    done: bool
    info: Dict[str, Any] = Field(default_factory=dict)


class ResetRequest(BaseModel):
    task_id: str = Field(default="easy_cpu_spike")


class ResetResult(BaseModel):
    observation: Dict[str, Any]
    task_id: str
    task_description: str
    max_steps: int
    action_space: List[str]


class ServiceState(BaseModel):
    name: str
    status: ServiceStatus
    cpu_percent: float
    memory_percent: float
    error_rate: float
    latency_ms: float
    replicas: int
    requests_per_second: float


class IncidentState(BaseModel):
    step: int
    max_steps: int
    incident_active: bool
    severity: Severity
    affected_services: List[ServiceState]
    alerts: List[Dict[str, Any]]
    sla_breach_risk: float
    time_to_resolution_estimate: Optional[float]
    actions_taken: List[str]
    cumulative_reward: float
    task_id: str
