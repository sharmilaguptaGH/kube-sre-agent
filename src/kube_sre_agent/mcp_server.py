from typing import Any

from mcp.server.fastmcp import FastMCP

from kube_sre_agent.logging_config import configure_logging
from kube_sre_agent.tools.aws_diagnostics import (
    eks_aws_diagnostics as eks_aws_diagnostics_tool,
)
from kube_sre_agent.tools.health import mcp_health as mcp_health_tool
from kube_sre_agent.tools.kubernetes_diagnostics import (
    analyze_hpa_resources as analyze_hpa_resources_tool,
)
from kube_sre_agent.tools.kubernetes_diagnostics import (
    analyze_kubernetes_events as analyze_kubernetes_events_tool,
)
from kube_sre_agent.tools.kubernetes_diagnostics import (
    analyze_node_health as analyze_node_health_tool,
)
from kube_sre_agent.tools.kubernetes_diagnostics import (
    analyze_pod_failures as analyze_pod_failures_tool,
)
from kube_sre_agent.tools.kubernetes_diagnostics import (
    analyze_pod_logs as analyze_pod_logs_tool,
)
from kube_sre_agent.tools.kubernetes_diagnostics import (
    diagnose_pending_pod as diagnose_pending_pod_tool,
)
from kube_sre_agent.tools.kubernetes_diagnostics import (
    get_cluster_health_overview as get_cluster_health_overview_tool,
)
from kube_sre_agent.tools.kubernetes_diagnostics import (
    get_kubernetes_context as get_kubernetes_context_tool,
)
from kube_sre_agent.tools.kubernetes_diagnostics import (
    inspect_deployment_rollout as inspect_deployment_rollout_tool,
)
from kube_sre_agent.tools.kubernetes_diagnostics import (
    investigate_crashloopbackoff as investigate_crashloopbackoff_tool,
)
from kube_sre_agent.tools.kubernetes_diagnostics import (
    validate_service_endpoints as validate_service_endpoints_tool,
)


configure_logging()


mcp = FastMCP(
    name="Kube-SRE-Agent",
    instructions=(
        "Enterprise read-only-first Kubernetes SRE agent. "
        "Use these tools to inspect cluster health, troubleshoot pods, deployments, "
        "nodes, services, endpoints, HPA, events, logs, and optional EKS diagnostics. "
        "Do not assume cluster state. Always use tool evidence. "
        "Write operations are not implemented in Phase 1."
    ),
)


@mcp.tool()
def mcp_health() -> dict[str, Any]:
    """
    Check whether the Kube-SRE-Agent MCP server is healthy.
    """

    return mcp_health_tool()


@mcp.tool()
def get_kubernetes_context() -> dict[str, Any]:
    """
    Inspect current Kubernetes context and allowlist guardrails.
    """

    return get_kubernetes_context_tool()


@mcp.tool()
def get_cluster_health_overview(
    include_pod_details: bool = False,
) -> dict[str, Any]:
    """
    Provide read-only cluster health overview across allowed namespaces.
    """

    return get_cluster_health_overview_tool(
        include_pod_details=include_pod_details,
    )


@mcp.tool()
def analyze_pod_failures(namespace: str) -> dict[str, Any]:
    """
    Analyze non-healthy pods in a namespace.
    """

    return analyze_pod_failures_tool(namespace=namespace)


@mcp.tool()
def investigate_crashloopbackoff(
    namespace: str,
    pod_name: str,
    container: str | None = None,
) -> dict[str, Any]:
    """
    Investigate a pod suspected to be in CrashLoopBackOff.
    """

    return investigate_crashloopbackoff_tool(
        namespace=namespace,
        pod_name=pod_name,
        container=container,
    )


@mcp.tool()
def diagnose_pending_pod(
    namespace: str,
    pod_name: str,
) -> dict[str, Any]:
    """
    Diagnose why a pod is Pending.
    """

    return diagnose_pending_pod_tool(
        namespace=namespace,
        pod_name=pod_name,
    )


@mcp.tool()
def analyze_kubernetes_events(
    namespace: str,
    limit: int = 50,
) -> dict[str, Any]:
    """
    Analyze recent Kubernetes events in an allowed namespace.
    """

    return analyze_kubernetes_events_tool(
        namespace=namespace,
        limit=limit,
    )


@mcp.tool()
def analyze_pod_logs(
    namespace: str,
    pod_name: str,
    container: str | None = None,
    tail_lines: int | None = None,
) -> dict[str, Any]:
    """
    Read and lightly analyze recent pod logs.

    Logs are redacted and limited.
    """

    return analyze_pod_logs_tool(
        namespace=namespace,
        pod_name=pod_name,
        container=container,
        tail_lines=tail_lines,
    )


@mcp.tool()
def inspect_deployment_rollout(
    namespace: str,
    deployment_name: str,
) -> dict[str, Any]:
    """
    Inspect deployment rollout health.
    """

    return inspect_deployment_rollout_tool(
        namespace=namespace,
        deployment_name=deployment_name,
    )


@mcp.tool()
def analyze_node_health() -> dict[str, Any]:
    """
    Analyze node readiness, pressure, taints, capacity, and kubelet version.
    """

    return analyze_node_health_tool()


@mcp.tool()
def validate_service_endpoints(
    namespace: str,
    service_name: str,
) -> dict[str, Any]:
    """
    Validate that a Kubernetes Service has matching pods and ready endpoints.
    """

    return validate_service_endpoints_tool(
        namespace=namespace,
        service_name=service_name,
    )


@mcp.tool()
def analyze_hpa_resources(namespace: str) -> dict[str, Any]:
    """
    Analyze HorizontalPodAutoscalers in a namespace.
    """

    return analyze_hpa_resources_tool(namespace=namespace)


@mcp.tool()
def eks_aws_diagnostics(
    cluster_name: str | None = None,
) -> dict[str, Any]:
    """
    Optional read-only AWS/EKS diagnostics.
    """

    return eks_aws_diagnostics_tool(cluster_name=cluster_name)


if __name__ == "__main__":
    mcp.run(transport="stdio")