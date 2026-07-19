from __future__ import annotations

from collections import Counter
from typing import Any

from kubernetes.client import ApiException

from kube_sre_agent.config import get_settings
from kube_sre_agent.k8s_client import KubernetesApi, container_state, dt, obj_ref
from kube_sre_agent.redaction import redact_text, truncate_lines
from kube_sre_agent.security import require_namespace_allowed, validate_k8s_name
from kube_sre_agent.tools.tool_runner import run_tool


def _pod_conditions(pod: Any) -> list[dict[str, Any]]:
    return [
        {
            "type": condition.type,
            "status": condition.status,
            "reason": condition.reason,
            "message": condition.message,
            "last_transition_time": dt(condition.last_transition_time),
        }
        for condition in (pod.status.conditions or [])
    ]


def _pod_summary(pod: Any) -> dict[str, Any]:
    container_statuses = pod.status.container_statuses or []
    init_container_statuses = pod.status.init_container_statuses or []

    return {
        **obj_ref(pod),
        "phase": pod.status.phase,
        "node_name": pod.spec.node_name,
        "pod_ip": pod.status.pod_ip,
        "host_ip": pod.status.host_ip,
        "qos_class": pod.status.qos_class,
        "conditions": _pod_conditions(pod),
        "containers": [container_state(status) for status in container_statuses],
        "init_containers": [
            container_state(status) for status in init_container_statuses
        ],
        "total_restarts": sum(
            getattr(status, "restart_count", 0) for status in container_statuses
        ),
    }


def _event_time(event: Any) -> str | None:
    return dt(
        getattr(event, "event_time", None)
        or getattr(event, "last_timestamp", None)
        or getattr(event, "first_timestamp", None)
    )


def _event_summary(event: Any) -> dict[str, Any]:
    involved = getattr(event, "involved_object", None)

    return {
        "type": event.type,
        "reason": event.reason,
        "message": redact_text(event.message),
        "count": event.count,
        "time": _event_time(event),
        "involved_object": {
            "kind": getattr(involved, "kind", None),
            "name": getattr(involved, "name", None),
            "namespace": getattr(involved, "namespace", None),
        },
        "source": getattr(getattr(event, "source", None), "component", None),
    }


def _list_namespace_names(api: KubernetesApi) -> list[str]:
    settings = get_settings()
    allowed_namespaces = settings.allowed_namespace_set

    if "*" not in allowed_namespaces:
        return sorted(allowed_namespaces)

    core = api.core_v1()
    namespaces = core.list_namespace().items

    names = [namespace.metadata.name for namespace in namespaces]

    return names[: settings.max_namespaces_for_cluster_scan]


def get_kubernetes_context() -> dict[str, Any]:
    def _impl() -> dict[str, Any]:
        return KubernetesApi().kube_context_info()

    return run_tool("get_kubernetes_context", _impl)


def get_cluster_health_overview(include_pod_details: bool = False) -> dict[str, Any]:
    def _impl() -> dict[str, Any]:
        api = KubernetesApi()
        core = api.core_v1()

        namespaces = _list_namespace_names(api)

        nodes = core.list_node().items

        node_summaries = []
        unhealthy_nodes = []

        for node in nodes:
            conditions = [
                {
                    "type": condition.type,
                    "status": condition.status,
                    "reason": condition.reason,
                    "message": condition.message,
                    "last_transition_time": dt(condition.last_transition_time),
                }
                for condition in (node.status.conditions or [])
            ]

            ready = next(
                (condition for condition in conditions if condition["type"] == "Ready"),
                None,
            )

            summary = {
                "name": node.metadata.name,
                "ready": ready["status"] if ready else "Unknown",
                "conditions": conditions,
                "taints": [
                    {
                        "key": taint.key,
                        "value": taint.value,
                        "effect": taint.effect,
                    }
                    for taint in (node.spec.taints or [])
                ],
            }

            node_summaries.append(summary)

            if ready and ready["status"] != "True":
                unhealthy_nodes.append(summary["name"])

        pod_phase_counts: Counter[str] = Counter()
        problem_pods = []

        for namespace in namespaces:
            try:
                pods = core.list_namespaced_pod(namespace).items
            except ApiException as exc:
                problem_pods.append(
                    {
                        "namespace": namespace,
                        "error": f"Could not list pods: {exc.status} {exc.reason}",
                    }
                )
                continue

            for pod in pods:
                pod_phase_counts[pod.status.phase or "Unknown"] += 1

                summary = _pod_summary(pod)

                has_problem = (
                    summary["phase"] not in {"Running", "Succeeded"}
                    or summary["total_restarts"] > 0
                    or any(
                        container.get("state") == "waiting"
                        and container.get("reason")
                        in {
                            "CrashLoopBackOff",
                            "ImagePullBackOff",
                            "ErrImagePull",
                            "CreateContainerConfigError",
                            "CreateContainerError",
                        }
                        for container in summary["containers"]
                        + summary["init_containers"]
                    )
                )

                if has_problem:
                    if include_pod_details:
                        problem_pods.append(summary)
                    else:
                        problem_pods.append(
                            {
                                **obj_ref(pod),
                                "phase": pod.status.phase,
                                "total_restarts": summary["total_restarts"],
                            }
                        )

        return {
            "namespaces_scanned": namespaces,
            "node_count": len(nodes),
            "unhealthy_nodes": unhealthy_nodes,
            "nodes": node_summaries,
            "pod_phase_counts": dict(pod_phase_counts),
            "problem_pod_count": len(problem_pods),
            "problem_pods": problem_pods[:100],
            "notes": [
                "This tool is read-only.",
                (
                    "If ALLOWED_NAMESPACES='*', scan size is limited by "
                    "MAX_NAMESPACES_FOR_CLUSTER_SCAN."
                ),
            ],
        }

    return run_tool("get_cluster_health_overview", _impl)


def analyze_pod_failures(namespace: str) -> dict[str, Any]:
    def _impl() -> dict[str, Any]:
        settings = get_settings()

        require_namespace_allowed(settings, namespace)

        api = KubernetesApi()
        pods = api.core_v1().list_namespaced_pod(namespace).items

        findings = []
        reason_counts: Counter[str] = Counter()

        for pod in pods:
            summary = _pod_summary(pod)
            reasons = []

            if summary["phase"] not in {"Running", "Succeeded"}:
                reasons.append(f"phase={summary['phase']}")

            for container in summary["containers"] + summary["init_containers"]:
                if container.get("state") == "waiting" and container.get("reason"):
                    reasons.append(container["reason"])

                if container.get("last_terminated", {}).get("reason"):
                    reasons.append(
                        "last_terminated:"
                        + container["last_terminated"]["reason"]
                    )

                if container.get("restart_count", 0) > 0:
                    reasons.append("restarts")

            if reasons:
                for reason in reasons:
                    reason_counts[reason] += 1

                findings.append(
                    {
                        "pod": summary["name"],
                        "namespace": namespace,
                        "phase": summary["phase"],
                        "node": summary["node_name"],
                        "total_restarts": summary["total_restarts"],
                        "reasons": sorted(set(reasons)),
                        "containers": summary["containers"],
                        "conditions": summary["conditions"],
                    }
                )

        return {
            "namespace": namespace,
            "pod_count": len(pods),
            "problem_pod_count": len(findings),
            "reason_counts": dict(reason_counts),
            "findings": findings,
            "recommended_next_tools": [
                "investigate_crashloopbackoff",
                "diagnose_pending_pod",
                "analyze_kubernetes_events",
                "analyze_pod_logs",
            ],
        }

    return run_tool("analyze_pod_failures", _impl)


def analyze_kubernetes_events(namespace: str, limit: int = 50) -> dict[str, Any]:
    def _impl() -> dict[str, Any]:
        settings = get_settings()

        require_namespace_allowed(settings, namespace)

        limit_safe = min(max(limit, 1), settings.max_events)

        events = KubernetesApi().core_v1().list_namespaced_event(namespace).items

        summaries = [_event_summary(event) for event in events]

        summaries.sort(key=lambda event: event.get("time") or "", reverse=True)

        reason_counts = Counter(event.get("reason") or "Unknown" for event in summaries)

        warning_events = [event for event in summaries if event.get("type") == "Warning"]

        return {
            "namespace": namespace,
            "returned": min(limit_safe, len(summaries)),
            "total_events": len(summaries),
            "reason_counts": dict(reason_counts),
            "warning_count": len(warning_events),
            "warnings": warning_events[:limit_safe],
            "recent_events": summaries[:limit_safe],
        }

    return run_tool("analyze_kubernetes_events", _impl)


def analyze_pod_logs(
    namespace: str,
    pod_name: str,
    container: str | None = None,
    tail_lines: int | None = None,
) -> dict[str, Any]:
    def _impl() -> dict[str, Any]:
        settings = get_settings()

        require_namespace_allowed(settings, namespace)
        validate_k8s_name(pod_name, "pod_name")

        if container:
            validate_k8s_name(container, "container")

        safe_tail = min(
            max(tail_lines or settings.max_log_lines, 1),
            settings.max_log_lines,
        )

        raw_logs = KubernetesApi().core_v1().read_namespaced_pod_log(
            name=pod_name,
            namespace=namespace,
            container=container,
            tail_lines=safe_tail,
            timestamps=True,
        )

        redacted_logs = redact_text(truncate_lines(raw_logs, safe_tail)) or ""

        lower_logs = redacted_logs.lower()

        detected_patterns = []

        checks = {
            "exception_or_stacktrace": ["exception", "traceback", "stack trace"],
            "oom_or_memory": ["outofmemory", "oomkilled", "cannot allocate memory"],
            "db_connectivity": ["connection refused", "timeout", "sql", "database"],
            "auth_or_permission": ["unauthorized", "forbidden", "permission denied"],
            "dns_or_network": [
                "no such host",
                "dns",
                "name resolution",
                "network unreachable",
            ],
            "config_or_secret": [
                "missing configuration",
                "secret",
                "configmap",
                "environment variable",
            ],
        }

        for pattern_name, terms in checks.items():
            if any(term in lower_logs for term in terms):
                detected_patterns.append(pattern_name)

        return {
            "namespace": namespace,
            "pod": pod_name,
            "container": container,
            "tail_lines": safe_tail,
            "detected_patterns": detected_patterns,
            "logs_redacted": True,
            "logs": redacted_logs,
        }

    return run_tool("analyze_pod_logs", _impl)


def investigate_crashloopbackoff(
    namespace: str,
    pod_name: str,
    container: str | None = None,
) -> dict[str, Any]:
    def _impl() -> dict[str, Any]:
        settings = get_settings()

        require_namespace_allowed(settings, namespace)
        validate_k8s_name(pod_name, "pod_name")

        if container:
            validate_k8s_name(container, "container")

        core = KubernetesApi().core_v1()

        pod = core.read_namespaced_pod(
            name=pod_name,
            namespace=namespace,
        )

        pod_summary = _pod_summary(pod)

        field_selector = (
            f"involvedObject.name={pod_name},"
            f"involvedObject.namespace={namespace},"
            "involvedObject.kind=Pod"
        )

        events = core.list_namespaced_event(
            namespace=namespace,
            field_selector=field_selector,
        ).items

        logs = ""
        log_error = None

        try:
            raw_logs = core.read_namespaced_pod_log(
                name=pod_name,
                namespace=namespace,
                container=container,
                tail_lines=settings.max_log_lines,
                previous=True,
                timestamps=True,
            )

            logs = redact_text(
                truncate_lines(raw_logs, settings.max_log_lines)
            ) or ""

        except ApiException as exc:
            log_error = f"Previous logs unavailable: {exc.status} {exc.reason}"

            try:
                raw_logs = core.read_namespaced_pod_log(
                    name=pod_name,
                    namespace=namespace,
                    container=container,
                    tail_lines=settings.max_log_lines,
                    timestamps=True,
                )

                logs = redact_text(
                    truncate_lines(raw_logs, settings.max_log_lines)
                ) or ""

            except ApiException as inner:
                log_error += (
                    f"; current logs unavailable: {inner.status} {inner.reason}"
                )

        likely_causes = []

        for container_status in (
            pod_summary["containers"] + pod_summary["init_containers"]
        ):
            reason = container_status.get("reason")
            last_reason = container_status.get("last_terminated", {}).get("reason")
            exit_code = container_status.get("last_terminated", {}).get("exit_code")

            if reason == "CrashLoopBackOff":
                likely_causes.append(
                    "Container is repeatedly crashing and Kubernetes is backing off restarts."
                )

            if last_reason == "OOMKilled":
                likely_causes.append(
                    "Container was OOMKilled. Check memory limits and application memory usage."
                )

            if exit_code not in (None, 0):
                likely_causes.append(
                    f"Container previously exited with non-zero code {exit_code}."
                )

            if container_status.get("restart_count", 0) > 3:
                likely_causes.append(
                    f"High restart count observed for container "
                    f"{container_status.get('name')}."
                )

        return {
            "namespace": namespace,
            "pod": pod_name,
            "container": container,
            "pod_summary": pod_summary,
            "events": [_event_summary(event) for event in events],
            "likely_causes": sorted(set(likely_causes)),
            "previous_or_current_logs": logs,
            "log_error": log_error,
            "recommended_checks": [
                "Review last_terminated reason and exit code.",
                "Check application startup configuration.",
                "Check missing ConfigMap/Secret references without exposing secret values.",
                "Check readiness/liveness probes.",
                "Check memory limit if OOMKilled appears.",
            ],
        }

    return run_tool("investigate_crashloopbackoff", _impl)


def diagnose_pending_pod(namespace: str, pod_name: str) -> dict[str, Any]:
    def _impl() -> dict[str, Any]:
        settings = get_settings()

        require_namespace_allowed(settings, namespace)
        validate_k8s_name(pod_name, "pod_name")

        core = KubernetesApi().core_v1()

        pod = core.read_namespaced_pod(
            name=pod_name,
            namespace=namespace,
        )

        field_selector = (
            f"involvedObject.name={pod_name},"
            f"involvedObject.namespace={namespace},"
            "involvedObject.kind=Pod"
        )

        events = core.list_namespaced_event(
            namespace=namespace,
            field_selector=field_selector,
        ).items

        event_summaries = [_event_summary(event) for event in events]

        messages = " ".join(
            event.get("message") or "" for event in event_summaries
        ).lower()

        likely_causes = []

        if "insufficient cpu" in messages:
            likely_causes.append("Insufficient CPU available on schedulable nodes.")

        if "insufficient memory" in messages:
            likely_causes.append("Insufficient memory available on schedulable nodes.")

        if "taint" in messages or "toleration" in messages:
            likely_causes.append("Pod may not tolerate node taints.")

        if (
            "node(s) didn't match pod's node affinity" in messages
            or "node affinity" in messages
        ):
            likely_causes.append(
                "Node selector or node affinity does not match available nodes."
            )

        if (
            "persistentvolumeclaim" in messages
            or "unbound immediate persistentvolumeclaims" in messages
        ):
            likely_causes.append("PVC may be unbound or storage provisioning is blocked.")

        if "pod has unbound immediate persistentvolumeclaims" in messages:
            likely_causes.append(
                "Pod is waiting for a PersistentVolume claim to bind."
            )

        return {
            "namespace": namespace,
            "pod": pod_name,
            "pod_summary": _pod_summary(pod),
            "events": event_summaries,
            "likely_causes": sorted(set(likely_causes)),
            "recommended_checks": [
                "Check scheduler warning events.",
                "Check requested CPU/memory versus node allocatable capacity.",
                "Check nodeSelector, affinity, taints, and tolerations.",
                "Check PVC binding status if volumes are attached.",
                "Check quota and limit ranges in the namespace.",
            ],
        }

    return run_tool("diagnose_pending_pod", _impl)


def inspect_deployment_rollout(
    namespace: str,
    deployment_name: str,
) -> dict[str, Any]:
    def _impl() -> dict[str, Any]:
        settings = get_settings()

        require_namespace_allowed(settings, namespace)
        validate_k8s_name(deployment_name, "deployment_name")

        api = KubernetesApi()
        apps = api.apps_v1()

        deployment = apps.read_namespaced_deployment(
            name=deployment_name,
            namespace=namespace,
        )

        selector = deployment.spec.selector.match_labels or {}

        label_selector = ",".join(f"{key}={value}" for key, value in selector.items())

        replica_sets = apps.list_namespaced_replica_set(
            namespace=namespace,
            label_selector=label_selector or None,
        ).items

        conditions = [
            {
                "type": condition.type,
                "status": condition.status,
                "reason": condition.reason,
                "message": condition.message,
                "last_update_time": dt(condition.last_update_time),
                "last_transition_time": dt(condition.last_transition_time),
            }
            for condition in (deployment.status.conditions or [])
        ]

        unavailable = deployment.status.unavailable_replicas or 0
        desired = deployment.spec.replicas or 0
        ready = deployment.status.ready_replicas or 0
        updated = deployment.status.updated_replicas or 0

        rollout_health = "healthy"

        if unavailable > 0 or ready < desired or updated < desired:
            rollout_health = "degraded"

        return {
            "namespace": namespace,
            "deployment": deployment_name,
            "rollout_health": rollout_health,
            "desired_replicas": desired,
            "ready_replicas": ready,
            "available_replicas": deployment.status.available_replicas or 0,
            "updated_replicas": updated,
            "unavailable_replicas": unavailable,
            "observed_generation": deployment.status.observed_generation,
            "metadata_generation": deployment.metadata.generation,
            "strategy": deployment.spec.strategy.type
            if deployment.spec.strategy
            else None,
            "selector": selector,
            "conditions": conditions,
            "replica_sets": [
                {
                    "name": replica_set.metadata.name,
                    "replicas": replica_set.status.replicas or 0,
                    "ready_replicas": replica_set.status.ready_replicas or 0,
                    "available_replicas": replica_set.status.available_replicas or 0,
                    "creation_timestamp": dt(replica_set.metadata.creation_timestamp),
                    "revision": (
                        replica_set.metadata.annotations or {}
                    ).get("deployment.kubernetes.io/revision"),
                }
                for replica_set in sorted(
                    replica_sets,
                    key=lambda item: item.metadata.creation_timestamp or "",
                    reverse=True,
                )
            ],
            "recommended_next_tools": [
                "analyze_pod_failures",
                "analyze_kubernetes_events",
                "analyze_pod_logs",
            ],
        }

    return run_tool("inspect_deployment_rollout", _impl)


def analyze_node_health() -> dict[str, Any]:
    def _impl() -> dict[str, Any]:
        nodes = KubernetesApi().core_v1().list_node().items

        node_summaries = []

        for node in nodes:
            conditions = [
                {
                    "type": condition.type,
                    "status": condition.status,
                    "reason": condition.reason,
                    "message": condition.message,
                    "last_transition_time": dt(condition.last_transition_time),
                }
                for condition in (node.status.conditions or [])
            ]

            ready = next(
                (condition for condition in conditions if condition["type"] == "Ready"),
                None,
            )

            pressure = [
                condition
                for condition in conditions
                if condition["type"]
                in {
                    "MemoryPressure",
                    "DiskPressure",
                    "PIDPressure",
                    "NetworkUnavailable",
                }
                and condition["status"] == "True"
            ]

            node_summaries.append(
                {
                    "name": node.metadata.name,
                    "ready": ready["status"] if ready else "Unknown",
                    "pressure_conditions": pressure,
                    "capacity": dict(node.status.capacity or {}),
                    "allocatable": dict(node.status.allocatable or {}),
                    "taints": [
                        {
                            "key": taint.key,
                            "value": taint.value,
                            "effect": taint.effect,
                        }
                        for taint in (node.spec.taints or [])
                    ],
                    "kubelet_version": node.status.node_info.kubelet_version
                    if node.status.node_info
                    else None,
                    "os_image": node.status.node_info.os_image
                    if node.status.node_info
                    else None,
                }
            )

        return {
            "node_count": len(nodes),
            "unhealthy_nodes": [
                node
                for node in node_summaries
                if node["ready"] != "True" or node["pressure_conditions"]
            ],
            "nodes": node_summaries,
        }

    return run_tool("analyze_node_health", _impl)


def validate_service_endpoints(namespace: str, service_name: str) -> dict[str, Any]:
    def _impl() -> dict[str, Any]:
        settings = get_settings()

        require_namespace_allowed(settings, namespace)
        validate_k8s_name(service_name, "service_name")

        core = KubernetesApi().core_v1()

        service = core.read_namespaced_service(
            name=service_name,
            namespace=namespace,
        )

        endpoints = None
        endpoint_error = None

        try:
            endpoints = core.read_namespaced_endpoints(
                name=service_name,
                namespace=namespace,
            )
        except ApiException as exc:
            endpoint_error = f"{exc.status} {exc.reason}"

        endpoint_addresses = []
        not_ready_addresses = []

        if endpoints:
            for subset in endpoints.subsets or []:
                for address in subset.addresses or []:
                    endpoint_addresses.append(address.ip)

                for address in subset.not_ready_addresses or []:
                    not_ready_addresses.append(address.ip)

        selector = service.spec.selector or {}

        matched_pods = []

        if selector:
            label_selector = ",".join(
                f"{key}={value}" for key, value in selector.items()
            )

            pods = core.list_namespaced_pod(
                namespace=namespace,
                label_selector=label_selector,
            ).items

            matched_pods = [_pod_summary(pod) for pod in pods]

        health = "healthy"

        if service.spec.type != "ExternalName" and not endpoint_addresses:
            health = "degraded"

        return {
            "namespace": namespace,
            "service": service_name,
            "health": health,
            "service_type": service.spec.type,
            "cluster_ip": service.spec.cluster_ip,
            "ports": [
                {
                    "name": port.name,
                    "port": port.port,
                    "target_port": str(port.target_port),
                    "protocol": port.protocol,
                }
                for port in service.spec.ports or []
            ],
            "selector": selector,
            "endpoint_count": len(endpoint_addresses),
            "endpoints": endpoint_addresses,
            "not_ready_endpoint_count": len(not_ready_addresses),
            "not_ready_endpoints": not_ready_addresses,
            "endpoint_error": endpoint_error,
            "matched_pods": matched_pods,
            "recommended_checks": [
                "If endpoint_count is 0, check whether service selector matches pod labels.",
                "Check pod readiness if not_ready_endpoints are present.",
                "Check targetPort versus containerPort.",
            ],
        }

    return run_tool("validate_service_endpoints", _impl)


def analyze_hpa_resources(namespace: str) -> dict[str, Any]:
    def _impl() -> dict[str, Any]:
        settings = get_settings()

        require_namespace_allowed(settings, namespace)

        hpas = (
            KubernetesApi()
            .autoscaling_v1()
            .list_namespaced_horizontal_pod_autoscaler(namespace)
            .items
        )

        return {
            "namespace": namespace,
            "hpa_count": len(hpas),
            "hpas": [
                {
                    "name": hpa.metadata.name,
                    "target_kind": hpa.spec.scale_target_ref.kind,
                    "target_name": hpa.spec.scale_target_ref.name,
                    "min_replicas": hpa.spec.min_replicas,
                    "max_replicas": hpa.spec.max_replicas,
                    "current_replicas": hpa.status.current_replicas,
                    "desired_replicas": hpa.status.desired_replicas,
                    "current_cpu_utilization_percentage": (
                        hpa.status.current_cpu_utilization_percentage
                    ),
                    "target_cpu_utilization_percentage": (
                        hpa.spec.target_cpu_utilization_percentage
                    ),
                    "conditions": [
                        {
                            "type": condition.type,
                            "status": condition.status,
                            "reason": condition.reason,
                            "message": condition.message,
                            "last_transition_time": dt(
                                condition.last_transition_time
                            ),
                        }
                        for condition in (hpa.status.conditions or [])
                    ],
                }
                for hpa in hpas
            ],
            "recommended_checks": [
                "If metrics are missing, check metrics-server or external metrics provider.",
                "If desired replicas are not increasing, check resource requests on containers.",
                "If max replicas reached, check capacity and performance bottlenecks.",
            ],
        }
    
    def analyze_hpa_resources(namespace: str) -> dict[str, Any]:
    
     """
    Analyze HorizontalPodAutoscalers in a namespace.

    This is read-only and useful for:
    - HPA not scaling
    - missing metrics
    - max replica saturation
    - target CPU utilization checks
    """
    def _impl() -> dict[str, Any]:
        settings = get_settings()

        require_namespace_allowed(settings, namespace)

        hpas = (
            KubernetesApi()
            .autoscaling_v1()
            .list_namespaced_horizontal_pod_autoscaler(namespace)
            .items
        )

        return {
            "namespace": namespace,
            "hpa_count": len(hpas),
            "hpas": [
                {
                    "name": hpa.metadata.name,
                    "target_kind": hpa.spec.scale_target_ref.kind,
                    "target_name": hpa.spec.scale_target_ref.name,
                    "min_replicas": hpa.spec.min_replicas,
                    "max_replicas": hpa.spec.max_replicas,
                    "current_replicas": hpa.status.current_replicas,
                    "desired_replicas": hpa.status.desired_replicas,
                    "current_cpu_utilization_percentage": (
                        hpa.status.current_cpu_utilization_percentage
                    ),
                    "target_cpu_utilization_percentage": (
                        hpa.spec.target_cpu_utilization_percentage
                    ),
                    "conditions": [
                        {
                            "type": condition.type,
                            "status": condition.status,
                            "reason": condition.reason,
                            "message": condition.message,
                            "last_transition_time": dt(
                                condition.last_transition_time
                            ),
                        }
                        for condition in (hpa.status.conditions or [])
                    ],
                }
                for hpa in hpas
            ],
            "recommended_checks": [
                "If metrics are missing, check metrics-server or external metrics provider.",
                "If desired replicas are not increasing, check resource requests on containers.",
                "If max replicas reached, check capacity and performance bottlenecks.",
                "Check whether the deployment has CPU/memory requests defined.",
            ],
        }

    return run_tool("analyze_hpa_resources", _impl)