from __future__ import annotations

import threading
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from kubernetes import client, config
from kubernetes.client import ApiException

from kube_sre_agent.config import Settings, get_settings
from kube_sre_agent.logging_config import logger
from kube_sre_agent.security import require_context_allowed


def dt(value: Any) -> str | None:
    if value is None:
        return None

    if isinstance(value, datetime):
        return value.isoformat()

    return str(value)


@dataclass
class LoadedKubeConfig:
    mode: str
    current_context: str | None


class KubernetesApi:
    """
    Safe wrapper around the official Kubernetes Python client.

    Supports:
    - local kubeconfig mode
    - in-cluster service account mode
    """

    _lock = threading.Lock()
    _loaded: LoadedKubeConfig | None = None

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()

    def ensure_loaded(self) -> LoadedKubeConfig:
        with self._lock:
            if self._loaded is not None:
                return self._loaded

            if self.settings.kube_in_cluster:
                config.load_incluster_config()
                loaded = LoadedKubeConfig(
                    mode="in_cluster",
                    current_context="in-cluster",
                )
            else:
                current_context = None

                try:
                    _contexts, current = config.list_kube_config_contexts(
                        config_file=self.settings.kube_config or None
                    )
                    current_context = current.get("name") if current else None
                except Exception as exc:
                    logger.warning("kube_context_list_failed", error=str(exc))

                requested_context = self.settings.kube_context or current_context

                require_context_allowed(self.settings, requested_context)

                config.load_kube_config(
                    config_file=self.settings.kube_config or None,
                    context=self.settings.kube_context or None,
                )

                loaded = LoadedKubeConfig(
                    mode="kubeconfig",
                    current_context=requested_context,
                )

            self.__class__._loaded = loaded

            logger.info(
                "kube_config_loaded",
                mode=loaded.mode,
                current_context=loaded.current_context,
            )

            return loaded

    def core_v1(self) -> client.CoreV1Api:
        self.ensure_loaded()
        return client.CoreV1Api()

    def apps_v1(self) -> client.AppsV1Api:
        self.ensure_loaded()
        return client.AppsV1Api()

    def autoscaling_v1(self) -> client.AutoscalingV1Api:
        self.ensure_loaded()
        return client.AutoscalingV1Api()

    def kube_context_info(self) -> dict[str, Any]:
        if self.settings.kube_in_cluster:
            return {
                "mode": "in_cluster",
                "current_context": "in-cluster",
                "available_contexts": ["in-cluster"],
                "allowed_contexts": sorted(self.settings.allowed_context_set),
            }

        contexts, current = config.list_kube_config_contexts(
            config_file=self.settings.kube_config or None
        )

        available = [ctx.get("name") for ctx in contexts or []]
        current_name = current.get("name") if current else None
        requested = self.settings.kube_context or current_name

        require_context_allowed(self.settings, requested)

        return {
            "mode": "kubeconfig",
            "current_context": current_name,
            "requested_context": requested,
            "available_contexts": available,
            "allowed_contexts": sorted(self.settings.allowed_context_set),
            "kube_config": self.settings.kube_config or "default",
        }


def api_error_to_dict(exc: ApiException) -> dict[str, Any]:
    return {
        "status": exc.status,
        "reason": exc.reason,
        "body": exc.body,
    }


def obj_ref(obj: Any) -> dict[str, Any]:
    metadata = getattr(obj, "metadata", None)

    return {
        "name": getattr(metadata, "name", None),
        "namespace": getattr(metadata, "namespace", None),
        "uid": getattr(metadata, "uid", None),
        "creation_timestamp": dt(getattr(metadata, "creation_timestamp", None)),
    }


def container_state(status: Any) -> dict[str, Any]:
    state = getattr(status, "state", None)
    last_state = getattr(status, "last_state", None)

    result: dict[str, Any] = {
        "name": getattr(status, "name", None),
        "ready": getattr(status, "ready", None),
        "restart_count": getattr(status, "restart_count", 0),
        "image": getattr(status, "image", None),
        "image_id": getattr(status, "image_id", None),
    }

    if state and state.waiting:
        result["state"] = "waiting"
        result["reason"] = state.waiting.reason
        result["message"] = state.waiting.message

    elif state and state.terminated:
        result["state"] = "terminated"
        result["reason"] = state.terminated.reason
        result["exit_code"] = state.terminated.exit_code
        result["message"] = state.terminated.message
        result["finished_at"] = dt(state.terminated.finished_at)

    elif state and state.running:
        result["state"] = "running"
        result["started_at"] = dt(state.running.started_at)

    else:
        result["state"] = "unknown"

    if last_state and last_state.terminated:
        result["last_terminated"] = {
            "reason": last_state.terminated.reason,
            "exit_code": last_state.terminated.exit_code,
            "message": last_state.terminated.message,
            "finished_at": dt(last_state.terminated.finished_at),
        }

    return result