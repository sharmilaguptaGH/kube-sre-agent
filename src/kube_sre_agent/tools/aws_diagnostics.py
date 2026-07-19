from typing import Any

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from kube_sre_agent.config import get_settings
from kube_sre_agent.tools.tool_runner import run_tool


def eks_aws_diagnostics(cluster_name: str | None = None) -> dict[str, Any]:
    """
    Optional read-only AWS/EKS diagnostics.

    Disabled by default.
    Enable with:

    ENABLE_AWS_DIAGNOSTICS=true
    """

    def _impl() -> dict[str, Any]:
        settings = get_settings()

        if not settings.enable_aws_diagnostics:
            return {
                "enabled": False,
                "message": (
                    "AWS diagnostics are disabled. "
                    "Set ENABLE_AWS_DIAGNOSTICS=true to enable read-only checks."
                ),
            }

        session = boto3.Session(region_name=settings.aws_region)

        sts = session.client("sts")
        identity = sts.get_caller_identity()

        result: dict[str, Any] = {
            "enabled": True,
            "region": settings.aws_region,
            "caller_identity": {
                "account": identity.get("Account"),
                "arn": identity.get("Arn"),
                "user_id": identity.get("UserId"),
            },
        }

        if cluster_name:
            eks = session.client("eks")

            cluster = eks.describe_cluster(name=cluster_name)["cluster"]

            result["cluster"] = {
                "name": cluster.get("name"),
                "status": cluster.get("status"),
                "version": cluster.get("version"),
                "endpoint": cluster.get("endpoint"),
                "role_arn": cluster.get("roleArn"),
                "created_at": str(cluster.get("createdAt")),
                "platform_version": cluster.get("platformVersion"),
                "vpc_config": {
                    "subnet_ids": cluster.get("resourcesVpcConfig", {}).get(
                        "subnetIds",
                        [],
                    ),
                    "security_group_ids": cluster.get("resourcesVpcConfig", {}).get(
                        "securityGroupIds",
                        [],
                    ),
                    "endpoint_public_access": cluster.get(
                        "resourcesVpcConfig",
                        {},
                    ).get("endpointPublicAccess"),
                    "endpoint_private_access": cluster.get(
                        "resourcesVpcConfig",
                        {},
                    ).get("endpointPrivateAccess"),
                },
            }

            nodegroups = eks.list_nodegroups(clusterName=cluster_name).get(
                "nodegroups",
                [],
            )

            result["nodegroups"] = []

            for nodegroup_name in nodegroups:
                nodegroup = eks.describe_nodegroup(
                    clusterName=cluster_name,
                    nodegroupName=nodegroup_name,
                )["nodegroup"]

                result["nodegroups"].append(
                    {
                        "nodegroup_name": nodegroup.get("nodegroupName"),
                        "status": nodegroup.get("status"),
                        "instance_types": nodegroup.get("instanceTypes"),
                        "capacity_type": nodegroup.get("capacityType"),
                        "scaling_config": nodegroup.get("scalingConfig"),
                        "ami_type": nodegroup.get("amiType"),
                        "version": nodegroup.get("version"),
                    }
                )

        return result

    try:
        return run_tool("eks_aws_diagnostics", _impl)

    except (BotoCoreError, ClientError) as exc:
        return {
            "ok": False,
            "tool": "eks_aws_diagnostics",
            "error_type": type(exc).__name__,
            "error": str(exc),
        }