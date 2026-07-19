from collections.abc import Callable
from typing import Any

from kubernetes.client import ApiException

from kube_sre_agent.k8s_client import api_error_to_dict
from kube_sre_agent.logging_config import logger, new_correlation_id


def run_tool(tool_name: str, fn: Callable[[], dict[str, Any]]) -> dict[str, Any]:
    """
    Standard wrapper for every MCP tool.

    Provides:
    - correlation ID
    - structured logging
    - consistent response format
    - Kubernetes API exception handling
    """

    correlation_id = new_correlation_id()

    logger.info("tool_started", tool_name=tool_name)

    try:
        data = fn()

        logger.info("tool_completed", tool_name=tool_name, ok=True)

        return {
            "ok": True,
            "tool": tool_name,
            "correlation_id": correlation_id,
            "data": data,
        }

    except ApiException as exc:
        logger.warning(
            "tool_kubernetes_api_error",
            tool_name=tool_name,
            status=exc.status,
            reason=exc.reason,
        )

        return {
            "ok": False,
            "tool": tool_name,
            "correlation_id": correlation_id,
            "error_type": "KubernetesApiException",
            "error": api_error_to_dict(exc),
        }

    except Exception as exc:
        logger.exception(
            "tool_failed",
            tool_name=tool_name,
            error=str(exc),
        )

        return {
            "ok": False,
            "tool": tool_name,
            "correlation_id": correlation_id,
            "error_type": type(exc).__name__,
            "error": str(exc),
        }