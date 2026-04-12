from typing import Dict, Any
from models import Severity, ServiceStatus


TASKS: Dict[str, Dict[str, Any]] = {

    # ─────────────────────────────────────────────────────────────
    # EASY: Single service CPU spike - straightforward scale-up
    # ─────────────────────────────────────────────────────────────
    "easy_cpu_spike": {
        "id": "easy_cpu_spike",
        "difficulty": "easy",
        "description": (
            "The 'api-gateway' service is experiencing a CPU spike at 94%. "
            "Latency has increased to 850ms (SLA limit: 500ms). "
            "Your goal: restore normal operation by scaling up the service "
            "and reducing CPU usage below 70% within 10 steps."
        ),
        "max_steps": 10,
        "severity": Severity.HIGH,
        "initial_state": {
            "services": [
                {
                    "name": "api-gateway",
                    "status": ServiceStatus.DEGRADED,
                    "cpu_percent": 94.0,
                    "memory_percent": 55.0,
                    "error_rate": 0.12,
                    "latency_ms": 850.0,
                    "replicas": 2,
                    "requests_per_second": 1800.0,
                },
                {
                    "name": "auth-service",
                    "status": ServiceStatus.HEALTHY,
                    "cpu_percent": 30.0,
                    "memory_percent": 40.0,
                    "error_rate": 0.01,
                    "latency_ms": 80.0,
                    "replicas": 2,
                    "requests_per_second": 900.0,
                },
            ],
            "alerts": [
                {"type": "cpu_spike", "service": "api-gateway", "value": 94.0, "threshold": 85.0},
                {"type": "latency_high", "service": "api-gateway", "value": 850.0, "threshold": 500.0},
            ],
        },
        "success_criteria": {
            "api-gateway_cpu_below": 70.0,
            "api-gateway_latency_below": 500.0,
            "api-gateway_error_rate_below": 0.05,
        },
        "sla_breach_threshold": 0.7,
    },

    # ─────────────────────────────────────────────────────────────
    # MEDIUM: Memory leak + DB connection pool exhaustion
    # ─────────────────────────────────────────────────────────────
    "medium_memory_db": {
        "id": "medium_memory_db",
        "difficulty": "medium",
        "description": (
            "Two correlated incidents are unfolding: "
            "(1) 'order-service' has a memory leak — memory usage at 89% and climbing. "
            "(2) 'postgres-primary' DB connection pool is 97% exhausted, causing "
            "timeouts in 'order-service' and 'payment-service'. "
            "You must address both root causes within 15 steps before SLA breach. "
            "Simply restarting without clearing the leak will cause recurrence."
        ),
        "max_steps": 15,
        "severity": Severity.CRITICAL,
        "initial_state": {
            "services": [
                {
                    "name": "order-service",
                    "status": ServiceStatus.DEGRADED,
                    "cpu_percent": 45.0,
                    "memory_percent": 89.0,
                    "error_rate": 0.18,
                    "latency_ms": 1200.0,
                    "replicas": 3,
                    "requests_per_second": 600.0,
                },
                {
                    "name": "payment-service",
                    "status": ServiceStatus.DEGRADED,
                    "cpu_percent": 50.0,
                    "memory_percent": 60.0,
                    "error_rate": 0.22,
                    "latency_ms": 1800.0,
                    "replicas": 2,
                    "requests_per_second": 300.0,
                },
                {
                    "name": "postgres-primary",
                    "status": ServiceStatus.DEGRADED,
                    "cpu_percent": 78.0,
                    "memory_percent": 70.0,
                    "error_rate": 0.05,
                    "latency_ms": 400.0,
                    "replicas": 1,
                    "requests_per_second": 900.0,
                },
                {
                    "name": "api-gateway",
                    "status": ServiceStatus.HEALTHY,
                    "cpu_percent": 35.0,
                    "memory_percent": 42.0,
                    "error_rate": 0.03,
                    "latency_ms": 95.0,
                    "replicas": 3,
                    "requests_per_second": 2000.0,
                },
            ],
            "alerts": [
                {"type": "memory_leak", "service": "order-service", "value": 89.0, "threshold": 80.0},
                {"type": "db_connection_pool", "service": "postgres-primary", "value": 97.0, "threshold": 90.0},
                {"type": "error_rate_high", "service": "payment-service", "value": 0.22, "threshold": 0.10},
                {"type": "latency_high", "service": "order-service", "value": 1200.0, "threshold": 500.0},
            ],
        },
        "success_criteria": {
            "order-service_memory_below": 70.0,
            "order-service_error_rate_below": 0.05,
            "payment-service_error_rate_below": 0.05,
            "postgres-primary_cpu_below": 60.0,
        },
        "sla_breach_threshold": 0.5,
    },

    # ─────────────────────────────────────────────────────────────
    # HARD: Cascading failure after bad deployment
    # ─────────────────────────────────────────────────────────────
    "hard_cascading_failure": {
        "id": "hard_cascading_failure",
        "difficulty": "hard",
        "description": (
            "A deployment of 'recommendation-engine' v2.4.1 introduced a bug causing "
            "cascading failures: it is hammering 'cache-cluster' with malformed requests, "
            "filling the cache with garbage data, causing 'user-service' and 'product-service' "
            "to fall back to 'postgres-replica' which is now overloaded. "
            "The 'api-gateway' is starting to shed load. You must: "
            "(1) stop the bleeding (rollback or isolate the bad deployment), "
            "(2) clear the corrupted cache, "
            "(3) restore downstream services, "
            "(4) verify system health — all within 20 steps. "
            "Wrong actions (e.g. scaling bad pods) will worsen the incident."
        ),
        "max_steps": 20,
        "severity": Severity.CRITICAL,
        "initial_state": {
            "services": [
                {
                    "name": "recommendation-engine",
                    "status": ServiceStatus.DOWN,
                    "cpu_percent": 99.0,
                    "memory_percent": 95.0,
                    "error_rate": 0.85,
                    "latency_ms": 9999.0,
                    "replicas": 4,
                    "requests_per_second": 200.0,
                },
                {
                    "name": "cache-cluster",
                    "status": ServiceStatus.DEGRADED,
                    "cpu_percent": 88.0,
                    "memory_percent": 97.0,
                    "error_rate": 0.45,
                    "latency_ms": 2200.0,
                    "replicas": 3,
                    "requests_per_second": 5000.0,
                },
                {
                    "name": "user-service",
                    "status": ServiceStatus.DEGRADED,
                    "cpu_percent": 72.0,
                    "memory_percent": 68.0,
                    "error_rate": 0.30,
                    "latency_ms": 1500.0,
                    "replicas": 3,
                    "requests_per_second": 800.0,
                },
                {
                    "name": "product-service",
                    "status": ServiceStatus.DEGRADED,
                    "cpu_percent": 69.0,
                    "memory_percent": 65.0,
                    "error_rate": 0.28,
                    "latency_ms": 1400.0,
                    "replicas": 3,
                    "requests_per_second": 700.0,
                },
                {
                    "name": "postgres-replica",
                    "status": ServiceStatus.DEGRADED,
                    "cpu_percent": 91.0,
                    "memory_percent": 75.0,
                    "error_rate": 0.15,
                    "latency_ms": 600.0,
                    "replicas": 1,
                    "requests_per_second": 1500.0,
                },
                {
                    "name": "api-gateway",
                    "status": ServiceStatus.DEGRADED,
                    "cpu_percent": 78.0,
                    "memory_percent": 60.0,
                    "error_rate": 0.20,
                    "latency_ms": 700.0,
                    "replicas": 4,
                    "requests_per_second": 3000.0,
                },
            ],
            "alerts": [
                {"type": "cascading_failure", "service": "recommendation-engine", "value": 0.85, "threshold": 0.20},
                {"type": "memory_leak", "service": "cache-cluster", "value": 97.0, "threshold": 85.0},
                {"type": "error_rate_high", "service": "user-service", "value": 0.30, "threshold": 0.10},
                {"type": "error_rate_high", "service": "product-service", "value": 0.28, "threshold": 0.10},
                {"type": "cpu_spike", "service": "postgres-replica", "value": 91.0, "threshold": 80.0},
                {"type": "deployment_rollout", "service": "recommendation-engine", "value": "v2.4.1", "threshold": None},
            ],
        },
        "success_criteria": {
            "recommendation-engine_error_rate_below": 0.05,
            "cache-cluster_memory_below": 70.0,
            "user-service_error_rate_below": 0.05,
            "product-service_error_rate_below": 0.05,
            "postgres-replica_cpu_below": 60.0,
            "api-gateway_error_rate_below": 0.05,
        },
        "sla_breach_threshold": 0.3,
        "bad_actions": {
            "scale_up": ["recommendation-engine"],  # scaling bad pods worsens incident
        },
    },
}


def get_task(task_id: str) -> Dict[str, Any]:
    if task_id not in TASKS:
        raise ValueError(f"Unknown task_id '{task_id}'. Available: {list(TASKS.keys())}")
    return TASKS[task_id]


def list_tasks():
    return [
        {"id": t["id"], "difficulty": t["difficulty"], "description": t["description"][:120] + "..."}
        for t in TASKS.values()
    ]
