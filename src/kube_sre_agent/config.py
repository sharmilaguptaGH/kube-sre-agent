from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def parse_csv(value: str | None) -> set[str]:
    if value is None:
        return set()

    return {item.strip() for item in value.split(",") if item.strip()}


class Settings(BaseSettings):
    """
    Runtime settings for Kube-SRE-Agent.

    Loaded from:
    1. Environment variables
    2. .env file
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    agent_name: str = Field(default="Kube-SRE-Agent", validation_alias="AGENT_NAME")

    agent_mode: Literal["readonly", "write-enabled"] = Field(
        default="readonly",
        validation_alias="AGENT_MODE",
    )

    kube_in_cluster: bool = Field(default=False, validation_alias="KUBE_IN_CLUSTER")
    kube_config: str | None = Field(default=None, validation_alias="KUBE_CONFIG")
    kube_context: str | None = Field(default=None, validation_alias="KUBE_CONTEXT")

    allowed_contexts: str = Field(default="*", validation_alias="ALLOWED_CONTEXTS")
    allowed_namespaces: str = Field(
        default="default,kube-system",
        validation_alias="ALLOWED_NAMESPACES",
    )

    max_log_lines: int = Field(default=200, validation_alias="MAX_LOG_LINES")
    max_events: int = Field(default=100, validation_alias="MAX_EVENTS")

    max_namespaces_for_cluster_scan: int = Field(
        default=25,
        validation_alias="MAX_NAMESPACES_FOR_CLUSTER_SCAN",
    )

    enable_aws_diagnostics: bool = Field(
        default=False,
        validation_alias="ENABLE_AWS_DIAGNOSTICS",
    )

    aws_region: str = Field(default="us-east-2", validation_alias="AWS_REGION")

    @property
    def allowed_context_set(self) -> set[str]:
        return parse_csv(self.allowed_contexts)

    @property
    def allowed_namespace_set(self) -> set[str]:
        return parse_csv(self.allowed_namespaces)


@lru_cache
def get_settings() -> Settings:
    return Settings()