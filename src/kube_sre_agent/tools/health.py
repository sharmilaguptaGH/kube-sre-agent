from datetime import UTC, datetime
from typing import Any

from kube_sre_agent.config import get_settings
from kube_sre_agent.tools.tool_runner import run_tool


def mcp_health() -> dict[str, Any]:
    def _impl() -> dict[str, Any]:
        settings = get_settings()

        return {
            "service": settings.agent_name,
            "status": "healthy",
            "agent_mode": settings.agent_mode,
            "read_only_first": True,
            "timestamp_utc": datetime.now(UTC).isoformat(),
            "capabilities": [
                "mcp_health",
                "kubernetes_context_inspection",
                "cluster_health_overview",
                "pod_failure_analysis",
                "crashloopbackoff_investigation",
                "pending_pod_diagnosis",
                "events_analysis",
                "pod_log_analysis",
                "deployment_rollout_inspection",
                "node_health_analysis",
                "service_endpoint_validation",
                "hpa_resource_analysis",
                "optional_eks_aws_diagnostics",
            ],
            "guardrails": {
                "structured_logging": True,
                "correlation_ids": True,
                "namespace_allowlist": sorted(settings.allowed_namespace_set),
                "context_allowlist": sorted(settings.allowed_context_set),
                "write_actions": (
                    "blocked unless AGENT_MODE=write-enabled "
                    "and human approval is supplied"
                ),
            },
        }

    return run_tool("mcp_health", _impl)