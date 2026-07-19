from kube_sre_agent.tools.health import mcp_health
from kube_sre_agent.tools.kubernetes_diagnostics import get_kubernetes_context

print("=== MCP HEALTH ===")
print(mcp_health())

print("\n=== KUBERNETES CONTEXT ===")
print(get_kubernetes_context())