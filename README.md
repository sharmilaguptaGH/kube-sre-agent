# Kube-SRE-Agent

**Kube-SRE-Agent** is an enterprise-style, read-only-first Kubernetes Site Reliability Engineering assistant built with **Python**, **Model Context Protocol (MCP)**, **Kubernetes**, and optional **AWS/EKS diagnostics**.

The project exposes safe, bounded Kubernetes diagnostic tools through an MCP server so an AI client such as **Claude Code**, MCP Inspector, or a future local agent can inspect cluster health, troubleshoot workloads, analyze events/logs, and generate safe remediation recommendations without giving the model unrestricted shell access.

> Current phase: **Read-only Kubernetes MCP diagnostics**

---

## Table of Contents

- [Overview](#overview)
- [Why This Project](#why-this-project)
- [Architecture](#architecture)
- [Current Capabilities](#current-capabilities)
- [Technology Stack](#technology-stack)
- [Project Structure](#project-structure)
- [Security Model](#security-model)
- [Prerequisites](#prerequisites)
- [Installation](#installation)
- [Environment Configuration](#environment-configuration)
- [MCP Server Configuration](#mcp-server-configuration)
- [Register with Claude Code](#register-with-claude-code)
- [Local Tool Testing Without Claude Code](#local-tool-testing-without-claude-code)
- [Kubernetes Configuration](#kubernetes-configuration)
- [Optional AWS/EKS Setup](#optional-awseks-setup)
- [Running Tests and Quality Gates](#running-tests-and-quality-gates)
- [GitHub Commit Safety Checklist](#github-commit-safety-checklist)
- [Example Prompts](#example-prompts)
- [Troubleshooting](#troubleshooting)
- [Roadmap](#roadmap)
- [Demo Flow](#demo-flow)
- [Author](#author)
- [License](#license)

---

## Overview

Kube-SRE-Agent provides a controlled agentic interface for Kubernetes troubleshooting.

Instead of exposing unrestricted shell access or allowing an AI model to run arbitrary `kubectl` commands, the project provides carefully designed MCP tools. Each tool performs a specific, bounded, read-only diagnostic operation.

The current server can inspect:

- MCP server health
- Kubernetes context and kubeconfig metadata
- Cluster health overview
- Pod failures
- CrashLoopBackOff symptoms
- Pending pod scheduling issues
- Kubernetes warning events
- Pod logs with redaction
- Deployment rollout health
- Node readiness and pressure conditions
- Service selectors and endpoints
- HPA status and scaling signals
- Optional AWS/EKS metadata

The project separates **reasoning** from **execution**:

```text
Engineer / SRE
    |
    v
AI Client / Claude Code / MCP Inspector / Future Local Agent
    |
    | Model Context Protocol
    v
Kube-SRE-Agent MCP Server
    |
    +--> Validates tool request
    +--> Enforces context and namespace allowlists
    +--> Executes only approved read-only operations
    +--> Redacts sensitive output
    +--> Adds correlation IDs and structured logging
    |
    v
Kubernetes API / AWS EKS APIs
```

---

## Why This Project

Kubernetes incident response often requires engineers to correlate information from many places:

```text
kubectl
Kubernetes API
events
logs
deployments
ReplicaSets
services
endpoints
HPA
nodes
AWS/EKS
CloudWatch
Datadog
Prometheus
Grafana
GitHub
Argo CD
```

During an incident, engineers need to inspect:

- Pod phase and container state
- Restart counts
- Last terminated reason and exit code
- Deployment rollout status
- Replica availability
- Node pressure
- Kubernetes events
- Application logs
- CPU and memory limits
- Horizontal Pod Autoscaler behavior
- Service selectors and endpoints
- AWS/EKS infrastructure metadata
- Recent deployment changes
- Monitoring alerts

Kube-SRE-Agent aims to reduce operational burden by providing:

1. A conversational troubleshooting interface
2. Consistent diagnostic workflows
3. Structured evidence collection
4. Safer automation through MCP boundaries
5. Read-only default behavior
6. Human approval before high-risk future actions
7. Auditable incident and remediation records

---

## Architecture

### Local Development Architecture

```text
+------------------+
| Engineer         |
+------------------+
        |
        v
+---------------------------+
| Claude Code / MCP Client  |
+---------------------------+
        |
        | stdio MCP transport
        v
+----------------------------------+
| Kube-SRE-Agent MCP Server        |
| Python / FastMCP                 |
+----------------------------------+
        |
        +--------------------------+
        |                          |
        v                          v
+---------------------+    +---------------------+
| Kubernetes API      |    | AWS / EKS APIs      |
+---------------------+    +---------------------+
        |
        v
+------------------------------------------------+
| Pods, Nodes, Events, Logs, Deployments, HPA    |
| Services, Endpoints, ReplicaSets               |
+------------------------------------------------+
```

### Enterprise Target Architecture

```text
+------------------+
| Engineer / SRE   |
+------------------+
        |
        v
+-----------------------------+
| Authenticated AI Client     |
| Claude Code / Internal UI   |
+-----------------------------+
        |
        | Authenticated MCP
        v
+--------------------------------------+
| Remote Kube-SRE-Agent MCP Service    |
| EKS / ECS / Approved Runtime         |
+--------------------------------------+
        |
        +-------------------------------+
        |                               |
        v                               v
+-----------------------+       +-----------------------+
| Kubernetes Clusters   |       | AWS / Observability   |
+-----------------------+       +-----------------------+
        |
        v
+-------------------------------------------------------+
| Policy, RBAC, Approval, Audit, Metrics, Traces, Logs  |
+-------------------------------------------------------+
```

For enterprise deployment, local `stdio` transport can later be replaced with authenticated remote MCP transport.

---

## Current Capabilities

The current implementation provides an enterprise-style, read-only-first MCP server with the following tools.

| Tool | Purpose |
|---|---|
| `mcp_health` | Confirms the MCP server is running and returns guardrail/capability metadata |
| `get_kubernetes_context` | Reads the active Kubernetes context and available kubeconfig contexts |
| `get_cluster_health_overview` | Summarizes nodes, pod phases, unhealthy pods, and allowed namespaces |
| `analyze_pod_failures` | Detects failed pods, restarts, waiting states, and common failure reasons |
| `investigate_crashloopbackoff` | Reviews pod state, previous logs, events, exit codes, and likely crash causes |
| `diagnose_pending_pod` | Diagnoses scheduler-related Pending pod causes |
| `analyze_kubernetes_events` | Summarizes warning events and event reason counts |
| `analyze_pod_logs` | Reads limited pod logs with redaction and basic pattern detection |
| `inspect_deployment_rollout` | Reviews rollout status, replica availability, and ReplicaSet revisions |
| `analyze_node_health` | Checks node readiness, pressure conditions, taints, capacity, and kubelet version |
| `validate_service_endpoints` | Validates service selectors, endpoints, and pod readiness |
| `analyze_hpa_resources` | Reviews HPA target, replicas, CPU utilization, and conditions |
| `eks_aws_diagnostics` | Optional read-only AWS/EKS metadata inspection |

---

## Tool Details

### `mcp_health`

Confirms the MCP server is healthy and returns:

- service name
- status
- agent mode
- read-only-first flag
- timestamp
- enabled capabilities
- active guardrails
- correlation ID

---

### `get_kubernetes_context`

Inspects local Kubernetes configuration and returns:

- kubeconfig mode
- current context
- requested context
- available contexts
- allowed context list
- kubeconfig source

This tool is read-only and does not switch contexts.

---

### `get_cluster_health_overview`

Provides a cluster-level health view across allowed namespaces.

Checks:

- node count
- node readiness
- unhealthy nodes
- pod phase counts
- problem pods
- restart counts
- namespace scan limits

---

### `analyze_pod_failures`

Analyzes pods in a namespace and detects:

- non-running pods
- failed pods
- waiting containers
- terminated containers
- container restart counts
- `CrashLoopBackOff`
- `ImagePullBackOff`
- `ErrImagePull`
- `CreateContainerConfigError`
- `CreateContainerError`
- failed init containers

---

### `investigate_crashloopbackoff`

Investigates a specific pod suspected to be in `CrashLoopBackOff`.

Collects:

- pod phase
- container status
- restart count
- last terminated reason
- exit code
- pod warning events
- previous logs when available
- current logs as fallback
- likely causes
- recommended next checks

Logs are redacted and limited by `MAX_LOG_LINES`.

---

### `diagnose_pending_pod`

Diagnoses a pod stuck in `Pending`.

Looks for:

- insufficient CPU
- insufficient memory
- node taints
- missing tolerations
- node affinity mismatch
- node selector issues
- PVC binding problems
- scheduler warning events

---

### `analyze_kubernetes_events`

Analyzes recent Kubernetes events in a namespace.

Returns:

- total events
- warning event count
- event reason counts
- recent events
- involved object metadata
- redacted event messages

---

### `analyze_pod_logs`

Reads and lightly analyzes recent pod logs.

Features:

- tail-limited log retrieval
- timestamped log output
- common secret/token/password redaction
- pattern detection

Detected patterns include:

```text
exception_or_stacktrace
oom_or_memory
db_connectivity
auth_or_permission
dns_or_network
config_or_secret
```

---

### `inspect_deployment_rollout`

Inspects deployment rollout status.

Checks:

- desired replicas
- ready replicas
- available replicas
- updated replicas
- unavailable replicas
- observed generation
- deployment generation
- rollout strategy
- deployment conditions
- ReplicaSet revisions

---

### `analyze_node_health`

Analyzes Kubernetes node health.

Checks:

- node readiness
- memory pressure
- disk pressure
- PID pressure
- network unavailable condition
- capacity
- allocatable resources
- taints
- kubelet version
- OS image

---

### `validate_service_endpoints`

Validates whether a Kubernetes Service has matching pods and ready endpoints.

Useful for troubleshooting:

- HTTP 503 errors
- empty endpoints
- service selector mismatch
- pod readiness issues
- `targetPort` versus `containerPort` issues

---

### `analyze_hpa_resources`

Analyzes HorizontalPodAutoscalers in a namespace.

Checks:

- target workload
- minimum replicas
- maximum replicas
- current replicas
- desired replicas
- current CPU utilization
- target CPU utilization
- HPA conditions

---

### `eks_aws_diagnostics`

Optional read-only AWS/EKS diagnostic tool.

Disabled by default.

When enabled, it can inspect:

- AWS caller identity
- EKS cluster status
- EKS Kubernetes version
- EKS endpoint configuration
- VPC/subnet/security group metadata
- managed node groups
- nodegroup scaling configuration
- nodegroup instance types
- nodegroup AMI type
- nodegroup version

This tool does not create, update, or delete AWS resources.

---

## Technology Stack

| Category | Technology |
|---|---|
| Protocol | Model Context Protocol |
| MCP Framework | Python FastMCP |
| Language | Python 3.12 |
| Kubernetes Access | Kubernetes Python client |
| Cloud SDK | boto3 |
| Configuration | pydantic-settings, python-dotenv |
| Logging | structlog |
| Retry Handling | tenacity |
| Manifest Parsing | PyYAML |
| Cloud Platform | AWS / Amazon EKS |
| Optional AI Client | Claude Code |
| Optional Local Model Runtime | Ollama |
| Source Control | GitHub |
| CI/CD | GitHub Actions |
| Security Scanning | Bandit, pip-audit |
| Testing | pytest |
| Linting | ruff |

---

## Project Structure

```text
kube-sre-agent/
|
+-- .github/
|   +-- workflows/
|       +-- ci.yml
|
+-- k8s/
|   +-- rbac-readonly.yaml
|
+-- scripts/
|   +-- register-mcp.ps1
|   +-- test_tools.py
|
+-- src/
|   +-- mcp_server.py
|   |
|   +-- kube_sre_agent/
|       +-- __init__.py
|       +-- config.py
|       +-- k8s_client.py
|       +-- logging_config.py
|       +-- redaction.py
|       +-- security.py
|       +-- mcp_server.py
|       |
|       +-- tools/
|           +-- __init__.py
|           +-- tool_runner.py
|           +-- health.py
|           +-- kubernetes_diagnostics.py
|           +-- aws_diagnostics.py
|
+-- tests/
|   +-- test_redaction.py
|   +-- test_security.py
|
+-- .env.example
+-- .gitignore
+-- .mcp.json.example
+-- pyproject.toml
+-- requirements.txt
+-- requirements-dev.txt
+-- README.md
```

The file `src/mcp_server.py` is a wrapper entrypoint.

The main MCP server lives here:

```text
src/kube_sre_agent/mcp_server.py
```

---

## Security Model

Kube-SRE-Agent follows a layered safety model.

### 1. Read-only by default

Default mode:

```env
AGENT_MODE=readonly
```

The current implementation does not expose write tools.

Blocked by design in the current phase:

```text
delete namespace
delete pod
delete deployment
read secret values
patch RBAC
create ClusterRoleBinding
exec into pod
scale deployment
restart deployment
rollback deployment
```

---

### 2. No arbitrary shell execution

The MCP server does not expose a generic shell tool.

Unsafe design:

```text
run_shell(command)
run_any_kubectl_command(command)
```

Preferred design:

```text
analyze_pod_failures(namespace)
inspect_deployment_rollout(namespace, deployment_name)
validate_service_endpoints(namespace, service_name)
```

Each tool has a fixed purpose and validated parameters.

---

### 3. Kubernetes context allowlist

The server can restrict which kubeconfig contexts are allowed.

Example:

```env
ALLOWED_CONTEXTS=kube-sre-dev
```

For local early testing only:

```env
ALLOWED_CONTEXTS=*
```

Enterprise usage should avoid wildcard context access.

---

### 4. Namespace allowlist

The server can restrict which namespaces the agent can inspect.

Example:

```env
ALLOWED_NAMESPACES=default,kube-system
```

For local testing only:

```env
ALLOWED_NAMESPACES=*
```

---

### 5. Secret redaction

The log analysis tool redacts common sensitive patterns, including:

```text
password
passwd
pwd
token
access_token
id_token
refresh_token
api_key
apikey
secret
client_secret
connectionstring
connection_string
authorization bearer token
```

---

### 6. Structured logging and correlation IDs

Every tool call is wrapped with:

- correlation ID
- structured JSON logging
- consistent success/error response shape
- Kubernetes API exception handling

Important MCP note:

> MCP stdio uses stdout for protocol messages, so application logs are written to stderr.

---

### 7. Human approval for future write operations

Future write tools must use the approval guard before making any cluster-changing request.

Example future approval model:

```python
require_write_approval(
    settings=settings,
    action="restart_deployment",
    approval=approval,
)
```

Future write actions should require:

- `AGENT_MODE=write-enabled`
- explicit human approval
- approver identity
- ticket or reason
- dry-run validation
- change preview
- audit record
- rollback plan

---

### 8. Least-privilege RBAC

For in-cluster deployment, the agent should run with a dedicated service account and read-only RBAC.

The repository includes:

```text
k8s/rbac-readonly.yaml
```

This manifest creates:

```text
Namespace: ai-ops
ServiceAccount: kube-sre-agent
ClusterRole: kube-sre-agent-readonly
ClusterRoleBinding: kube-sre-agent-readonly-binding
```

Read-only verbs:

```text
get
list
watch
```

Avoid granting the following until write operations are intentionally designed and approved:

```text
create
update
patch
delete
```

---

## Prerequisites

### Required

- Windows 10 or Windows 11
- PowerShell
- Git
- Python 3.12
- Visual Studio Code
- kubectl, when testing Kubernetes tools

### Optional

- Claude Code, when using Claude as MCP client
- AWS CLI v2, when using EKS diagnostics
- Node.js/npm/npx, when using MCP Inspector with `mcp dev`
- Docker Desktop, minikube, kind, or EKS cluster
- Ollama, for future local model workflows

Verify installed tools:

```powershell
git --version
python --version
kubectl version --client
aws --version
claude --version
node -v
npm -v
npx -v
ollama --version
```

A missing optional command does not prevent the basic Python MCP server from importing or the `mcp_health` tool from running.

---

## Installation

### 1. Clone or open the repository

```powershell
git clone https://github.com/YOUR_USERNAME/kube-sre-agent.git
cd kube-sre-agent
```

For the current local project:

```powershell
cd C:\Users\sssgu\source\repo\kube-sre-agent
```

Confirm location:

```powershell
Get-Location
Get-ChildItem
```

---

### 2. Create virtual environment

```powershell
python -m venv .venv
```

Verify:

```powershell
Test-Path .\.venv\Scripts\python.exe
```

Expected:

```text
True
```

---

### 3. Activate virtual environment

```powershell
.\.venv\Scripts\Activate.ps1
```

If PowerShell blocks activation:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
.\.venv\Scripts\Activate.ps1
```

The policy change applies only to the current PowerShell session.

You can also skip activation and call Python directly:

```powershell
& .\.venv\Scripts\python.exe --version
```

---

### 4. Upgrade pip

```powershell
& .\.venv\Scripts\python.exe -m pip install --upgrade pip
```

---

### 5. Install runtime dependencies

```powershell
& .\.venv\Scripts\python.exe -m pip install -r .\requirements.txt
```

---

### 6. Install development dependencies

```powershell
& .\.venv\Scripts\python.exe -m pip install -r .\requirements-dev.txt
```

---

### 7. Verify Python dependencies

```powershell
& .\.venv\Scripts\python.exe -c "import boto3, kubernetes, mcp, yaml, structlog, tenacity; print('All Kube-SRE-Agent dependencies installed successfully')"
```

Expected:

```text
All Kube-SRE-Agent dependencies installed successfully
```

---

## Environment Configuration

Create local `.env` from the example:

```powershell
Copy-Item .env.example .env
```

Example `.env`:

```env
AGENT_MODE=readonly
KUBE_IN_CLUSTER=false
KUBE_CONFIG=
KUBE_CONTEXT=
ALLOWED_CONTEXTS=*
ALLOWED_NAMESPACES=default,kube-system
MAX_LOG_LINES=200
MAX_EVENTS=100
MAX_NAMESPACES_FOR_CLUSTER_SCAN=25
ENABLE_AWS_DIAGNOSTICS=false
AWS_REGION=us-east-2
```

Do not commit `.env`.

For local testing, this is acceptable:

```env
ALLOWED_CONTEXTS=*
ALLOWED_NAMESPACES=default,kube-system
```

For enterprise-style usage, prefer explicit values:

```env
ALLOWED_CONTEXTS=kube-sre-dev
ALLOWED_NAMESPACES=application-test,kube-system
```

---

## MCP Server Configuration

### Validate source code

```powershell
$env:PYTHONPATH="$PWD\src"
& .\.venv\Scripts\python.exe -m compileall .\src
```

A successful result must not contain:

```text
SyntaxError
IndentationError
ImportError
```

### Test MCP import

```powershell
$env:PYTHONPATH="$PWD\src"
& .\.venv\Scripts\python.exe -c "from kube_sre_agent.mcp_server import mcp; print('Kube-SRE-Agent MCP import OK')"
```

Expected:

```text
Kube-SRE-Agent MCP import OK
```

### Run server directly

```powershell
$env:PYTHONPATH="$PWD\src"
& .\.venv\Scripts\python.exe .\src\mcp_server.py
```

The process will wait for MCP stdio messages. That is expected.

---

## Register with Claude Code

This project includes a helper script:

```text
scripts/register-mcp.ps1
```

Run from the project root:

```powershell
.\scripts\register-mcp.ps1
```

Verify:

```powershell
claude mcp list
```

Expected:

```text
kube-sre-agent ... Connected
```

Inside Claude Code:

```text
/mcp
```

You should see:

```text
kube-sre-agent connected
```

Then test:

```text
Use kube-sre-agent to run mcp_health.
```

Expected response should include:

```text
status: healthy
agent_mode: readonly
read_only_first: true
```

---

## Local Tool Testing Without Claude Code

Claude Code authentication is not required to test the Python tool functions directly.

Run:

```powershell
$env:PYTHONPATH="$PWD\src"
& .\.venv\Scripts\python.exe .\scripts\test_tools.py
```

Example `scripts/test_tools.py`:

```python
from pprint import pprint

from kube_sre_agent.tools.health import mcp_health
from kube_sre_agent.tools.kubernetes_diagnostics import get_kubernetes_context

print("=== MCP HEALTH ===")
pprint(mcp_health())

print("\n=== KUBERNETES CONTEXT ===")
pprint(get_kubernetes_context())
```

If kubeconfig is not configured yet, `mcp_health` should still work, while `get_kubernetes_context` may return a controlled error.

---

## Kubernetes Configuration

The Kubernetes diagnostic tools require a valid kubeconfig.

Check whether kubeconfig exists:

```powershell
Test-Path $HOME\.kube\config
```

Check contexts:

```powershell
kubectl config get-contexts
kubectl config current-context
kubectl get namespaces
```

If no context exists, configure one using:

- Docker Desktop Kubernetes
- minikube
- kind
- Amazon EKS

For early local testing, Docker Desktop, minikube, or kind avoids EKS cost.

---

## Optional AWS/EKS Setup

AWS/EKS diagnostics require AWS CLI and an AWS identity.

### Important AWS safety note

Do not use AWS root credentials for CLI access.

Use root only to create a safer administrative identity such as:

- IAM Identity Center user
- IAM user for learning account
- IAM role/profile for enterprise use

Do not commit AWS credentials.

---

### Verify AWS CLI

```powershell
aws --version
```

### Configure an AWS CLI profile

Example for a learning IAM user:

```powershell
aws configure --profile kube-sre-admin
```

Use:

```text
Default region name: us-east-2
Default output format: json
```

Verify:

```powershell
aws sts get-caller-identity --profile kube-sre-admin
```

Set profile for the current PowerShell session:

```powershell
$env:AWS_PROFILE="kube-sre-admin"
```

Verify again:

```powershell
aws sts get-caller-identity
```

---

### List EKS clusters

```powershell
aws eks list-clusters --region us-east-2
```

If no clusters exist, the result may be:

```json
{
  "clusters": []
}
```

---

### Update kubeconfig for EKS

```powershell
aws eks update-kubeconfig `
  --region us-east-2 `
  --name YOUR_CLUSTER_NAME `
  --alias kube-sre-dev `
  --profile kube-sre-admin
```

Verify:

```powershell
kubectl config current-context
kubectl get nodes
kubectl get namespaces
```

Then update `.env`:

```env
KUBE_CONFIG=C:\Users\sssgu\.kube\config
KUBE_CONTEXT=kube-sre-dev
ALLOWED_CONTEXTS=kube-sre-dev
ENABLE_AWS_DIAGNOSTICS=true
AWS_REGION=us-east-2
```

---

## Running Tests and Quality Gates

### Run unit tests

```powershell
$env:PYTHONPATH="$PWD\src"
& .\.venv\Scripts\python.exe -m pytest -q
```

### Run linting

```powershell
& .\.venv\Scripts\python.exe -m ruff check src tests
```

### Run security scan

```powershell
& .\.venv\Scripts\python.exe -m bandit -r src
```

### Run dependency audit

```powershell
& .\.venv\Scripts\python.exe -m pip_audit -r requirements.txt
```

---

## GitHub Actions CI

The repository includes a CI workflow:

```text
.github/workflows/ci.yml
```

Recommended CI gates:

- install dependencies
- ruff linting
- pytest unit tests
- Bandit security scan
- pip-audit dependency vulnerability scan

---

## GitHub Commit Safety Checklist

Before committing, make sure these files are not staged:

```text
.venv/
.env
.env.*
.mcp.json
__pycache__/
*.pyc
.aws/
.kube/
*.kubeconfig
```

Use `.gitignore` to protect local secrets and machine-specific files.

Recommended `.gitignore`:

```gitignore
# Python
__pycache__/
*.py[cod]
*.pyo
*.pyd
.pytest_cache/
.mypy_cache/
.ruff_cache/
.coverage
htmlcov/

# Virtual environments
.venv/
venv/
env/

# Local environment files
.env
.env.*
!.env.example

# MCP / Claude local config
.mcp.json
.claude/
.claude.json

# AWS / Kubernetes credentials
.aws/
.kube/
*.kubeconfig
kubeconfig
config

# IDE
.vscode/
.idea/

# OS
.DS_Store
Thumbs.db

# Logs
*.log
logs/

# Build
dist/
build/
*.egg-info/
```

Check status:

```powershell
git status
```

Add safe files:

```powershell
git add .gitignore README.md requirements.txt requirements-dev.txt pyproject.toml .env.example .mcp.json.example src tests scripts k8s .github
```

Review staged files:

```powershell
git status
git diff --cached
```

Commit:

```powershell
git commit -m "Add read-only Kube-SRE-Agent MCP server"
```

Add remote if needed:

```powershell
git remote add origin https://github.com/YOUR_USERNAME/kube-sre-agent.git
```

Push:

```powershell
git branch -M main
git push -u origin main
```

---

## Example Prompts

### Health check

```text
Use kube-sre-agent to run mcp_health.
Show the complete structured result.
```

### Kubernetes context

```text
Use kube-sre-agent to run get_kubernetes_context.
Do not change the context.
```

### Cluster overview

```text
Use only read-only Kube-SRE-Agent MCP tools.

Show:
1. Current Kubernetes context
2. Node readiness
3. Pod phase counts
4. Problem pods
5. Recent warning events

Do not make any cluster changes.
```

### Pod failure analysis

```text
Use kube-sre-agent to analyze pod failures in namespace default.

For each affected pod:
1. Show namespace and pod name
2. Show pod phase
3. Show container restart count
4. Show waiting or terminated reasons
5. Recommend the next read-only diagnostic tool

Do not restart, delete, patch, or modify anything.
```

### CrashLoopBackOff investigation

```text
Use kube-sre-agent to investigate CrashLoopBackOff for pod my-pod in namespace default.

Show:
1. Container state
2. Restart count
3. Last terminated reason
4. Exit code
5. Recent warning events
6. Previous logs if available
7. Most likely root cause
8. Safe remediation recommendation

Do not modify the cluster.
```

### Pending pod diagnosis

```text
Use kube-sre-agent to diagnose why pod my-pod is Pending in namespace default.

Check:
- Scheduling events
- Node selectors
- Taints and tolerations
- Resource pressure
- PVC binding issues
- Affinity rules

Return evidence and recommendations only.
```

### Deployment rollout inspection

```text
Use kube-sre-agent to inspect rollout health for deployment my-app in namespace default.

Show:
- Desired replicas
- Ready replicas
- Available replicas
- Updated replicas
- Unavailable replicas
- Deployment conditions
- ReplicaSet revisions
- Recommended next read-only checks
```

### Service endpoint validation

```text
Use kube-sre-agent to validate service endpoints for service my-service in namespace default.

Check:
- Service selector
- Matched pods
- Ready endpoints
- Not-ready endpoints
- Possible selector or readiness problems
```

### HPA analysis

```text
Use kube-sre-agent to analyze HPA resources in namespace default.

Show:
- HPA target
- min replicas
- max replicas
- current replicas
- desired replicas
- CPU utilization
- HPA conditions
```

### EKS diagnostics

```text
Use kube-sre-agent read-only AWS diagnostics for cluster YOUR_CLUSTER_NAME.

Show:
- AWS caller identity
- EKS cluster status
- EKS version
- endpoint access mode
- managed node groups
- nodegroup scaling configuration

Do not modify AWS or Kubernetes resources.
```

---

## Troubleshooting

### MCP server connected but Claude Code says not logged in

Claude Code may require login before using tools.

Run inside Claude Code:

```text
/login
```

Or from PowerShell:

```powershell
claude login
```

The MCP server can still be tested directly through Python without Claude Code login.

---

### MCP server failed to connect

Run:

```powershell
$env:PYTHONPATH="$PWD\src"
& .\.venv\Scripts\python.exe -m compileall .\src
& .\.venv\Scripts\python.exe -c "from kube_sre_agent.mcp_server import mcp; print('Kube-SRE-Agent MCP import OK')"
claude mcp list
```

If compile errors appear, fix them before restarting Claude Code.

---

### `.mcp.json` is not valid JSON

If Claude reports:

```text
MCP config is not a valid JSON
```

Replace `.mcp.json` with a valid empty object or remove it if using local Claude config.

Valid empty project config:

```json
{
  "mcpServers": {}
}
```

Do not commit real `.mcp.json`.

Commit only:

```text
.mcp.json.example
```

---

### `mcp dev` says `npx not found`

The MCP Inspector launched by `mcp dev` requires Node.js/npm/npx.

Install Node.js LTS, then verify:

```powershell
node -v
npm -v
npx -v
```

After installing Node.js, close and reopen VS Code so PATH refreshes.

---

### `Invalid kube-config file. No configuration found.`

This means the MCP server is working, but kubeconfig is not configured.

Check:

```powershell
Test-Path $HOME\.kube\config
kubectl config get-contexts
```

Configure a local Kubernetes cluster or EKS kubeconfig before testing cluster tools.

---

### `aws` is not recognized

Install AWS CLI v2 and restart VS Code.

Verify:

```powershell
aws --version
```

---

### Accidentally typed `AWS Access Key ID [None]:` as a command

That line is a prompt inside `aws configure`, not a PowerShell command.

Correct command:

```powershell
aws configure --profile kube-sre-admin
```

Then answer the prompts.

---

### PowerShell blocks `Activate.ps1`

Run:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
.\.venv\Scripts\Activate.ps1
```

---

### Python import fails

Make sure `PYTHONPATH` includes `src`:

```powershell
$env:PYTHONPATH="$PWD\src"
```

Then test:

```powershell
& .\.venv\Scripts\python.exe -c "from kube_sre_agent.mcp_server import mcp; print('OK')"
```

---

## Roadmap

### Phase 1: Read-only MCP diagnostics

Status: in progress / initial implementation complete

- MCP health check
- Kubernetes context inspection
- Cluster health overview
- Pod failure analysis
- CrashLoopBackOff investigation
- Pending pod diagnosis
- Events analysis
- Pod log analysis with redaction
- Deployment rollout inspection
- Node health analysis
- Service and endpoint validation
- HPA/resource analysis
- Optional AWS/EKS diagnostics
- Structured logging
- Correlation IDs
- Context and namespace allowlists
- Unit tests
- CI security scans

---

### Phase 2: Diagnostic scoring

Planned:

- pod failure score
- deployment rollout score
- node risk score
- service endpoint health score
- event severity score
- HPA health score
- final SRE recommendation object

---

### Phase 3: Observability integrations

Planned:

- Datadog monitor status
- Datadog log query
- Datadog APM error summary
- CloudWatch log insights
- Prometheus metrics
- Grafana dashboard references
- OpenTelemetry signal correlation
- SLO impact analysis

---

### Phase 4: GitOps remediation

Planned:

- create GitHub issue
- create incident summary
- generate Helm values recommendation
- generate GitOps pull request
- ArgoCD application health inspection
- deployment diff explanation

---

### Phase 5: Human-approved write operations

Planned with strict guardrails:

- restart deployment
- scale deployment
- rollback deployment
- cordon node
- uncordon node

Every write action must require:

- explicit human approval
- dry-run validation
- namespace allowlist
- production restrictions
- audit record
- rollback plan

---

### Phase 6: Enterprise remote MCP service

Planned:

- remote authenticated MCP transport
- corporate authentication
- EKS/ECS deployment
- central policy management
- AWS Secrets Manager integration
- OpenTelemetry instrumentation
- high availability
- rate limiting
- multi-cluster support

---

## Demo Flow

A strong demonstration can follow this sequence:

### 1. Explain the problem

```text
Kubernetes incident response requires engineers to correlate pods, events, logs,
nodes, deployments, services, HPA, AWS metadata, and observability signals.
```

### 2. Show the architecture

```text
Claude Code / MCP Client
    |
    | MCP
    v
Kube-SRE-Agent
    |
    +-- Kubernetes API
    +-- AWS/EKS APIs
    +-- Observability systems
```

### 3. Show the safety model

- Read-only default
- Narrow tools
- No arbitrary shell execution
- Least-privilege RBAC
- Context allowlists
- Namespace allowlists
- Secret redaction
- Correlation IDs
- Human approval before future write operations

### 4. Run health check

```text
Use kube-sre-agent to run mcp_health.
```

### 5. Show Kubernetes context

```text
Use kube-sre-agent to run get_kubernetes_context.
```

### 6. Run cluster overview

```text
Use kube-sre-agent to run get_cluster_health_overview.
```

### 7. Run diagnostic workflow

```text
Use read-only Kube-SRE-Agent tools to inspect unhealthy pods, recent warning events,
service endpoints, and deployment rollout health. Correlate the evidence and provide
the three most likely root causes.
```

### 8. End with roadmap

```text
Read-only assistant
    |
    v
Enterprise diagnostic agent
    |
    v
Human-approved remediation platform
```

---

## Contributing

1. Create a feature branch.
2. Add or update tests.
3. Run linting and security scans.
4. Avoid committing credentials or environment-specific configuration.
5. Open a pull request.
6. Document new MCP tools, parameters, permissions, and safety considerations.

Every new tool should answer:

- What exact operation does it perform?
- Is it read-only or write-capable?
- What permissions does it require?
- Which clusters and namespaces may it access?
- What validation is applied?
- What sensitive information could it return?
- Is human approval required?
- How is the operation audited?

---

## Author

**Sharmila Gupta**

Senior Platform Engineering / DevOps / SRE / Cloud Infrastructure / AI Automation

---

## License

Add a license before publishing the repository publicly.

Common choices:

- MIT License
- Apache License 2.0
- Private / proprietary license

Until a license is selected, treat the repository as proprietary and do not assume reuse rights.