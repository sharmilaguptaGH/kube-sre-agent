import re
from dataclasses import dataclass

from kube_sre_agent.config import Settings


K8S_NAME_RE = re.compile(r"^[a-z0-9]([-a-z0-9.]*[a-z0-9])?$")


@dataclass(frozen=True)
class Approval:
    approved: bool = False
    approved_by: str | None = None
    ticket_or_reason: str | None = None


def validate_k8s_name(value: str, field_name: str) -> None:
    if not value or not K8S_NAME_RE.match(value):
        raise ValueError(f"Invalid Kubernetes {field_name}: {value!r}")


def require_context_allowed(settings: Settings, context_name: str | None) -> None:
    allowed = settings.allowed_context_set

    if not context_name:
        return

    if "*" not in allowed and context_name not in allowed:
        raise PermissionError(
            f"Kubernetes context '{context_name}' is not allowed. "
            f"Allowed contexts: {sorted(allowed)}"
        )


def require_namespace_allowed(settings: Settings, namespace: str) -> None:
    validate_k8s_name(namespace, "namespace")

    allowed = settings.allowed_namespace_set

    if "*" not in allowed and namespace not in allowed:
        raise PermissionError(
            f"Namespace '{namespace}' is not allowed. "
            f"Allowed namespaces: {sorted(allowed)}"
        )


def require_write_approval(
    *,
    settings: Settings,
    action: str,
    approval: Approval | None,
) -> None:
    """
    Enterprise guardrail for future write tools.

    Phase 1 is read-only.
    Any future action such as restart, rollback, scale, delete, patch, or create
    should call this function first.
    """

    if settings.agent_mode != "write-enabled":
        raise PermissionError(
            f"Write action '{action}' blocked because AGENT_MODE is "
            f"'{settings.agent_mode}'."
        )

    if approval is None or not approval.approved:
        raise PermissionError(
            f"Write action '{action}' requires explicit human approval."
        )

    if not approval.approved_by:
        raise PermissionError(
            f"Write action '{action}' requires approved_by for auditability."
        )