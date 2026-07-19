param(
    [string]$ServerName = "kube-sre-agent"
)

$ErrorActionPreference = "Stop"

Write-Host "========================================"
Write-Host " Registering Kube-SRE-Agent MCP Server"
Write-Host "========================================"

# Resolve project root from the script location.
# scripts\register-mcp.ps1 -> project root is one folder up.
$ProjectRoot = Resolve-Path "$PSScriptRoot\.."

Set-Location $ProjectRoot

Write-Host "Project root:"
Write-Host "  $ProjectRoot"
Write-Host ""

# Local virtual environment Python
$PythonPath = Join-Path $ProjectRoot ".venv\Scripts\python.exe"

# Wrapper MCP server file.
# This file imports kube_sre_agent.mcp_server and runs it.
$ServerPath = Join-Path $ProjectRoot "src\mcp_server.py"

# Validate Python exists
if (-not (Test-Path $PythonPath)) {
    throw "Python executable not found at: $PythonPath"
}

# Validate MCP server wrapper exists
if (-not (Test-Path $ServerPath)) {
    throw "MCP server file not found at: $ServerPath"
}

Write-Host "Using Python:"
Write-Host "  $PythonPath"
Write-Host ""

Write-Host "Using MCP server:"
Write-Host "  $ServerPath"
Write-Host ""

# Optional: quick import/syntax check before registering
Write-Host "Running quick Python syntax check..."
& $PythonPath -m py_compile $ServerPath

if ($LASTEXITCODE -ne 0) {
    throw "Python syntax check failed for $ServerPath"
}

Write-Host "Syntax check passed."
Write-Host ""

# Remove existing registration if it exists.
# This avoids duplicate/stale MCP entries.
Write-Host "Checking existing Claude MCP registration..."

try {
    claude mcp remove $ServerName 2>$null
    Write-Host "Removed existing MCP server registration: $ServerName"
}
catch {
    Write-Host "No existing registration found, continuing..."
}

Write-Host ""

# Register MCP server with Claude Code.
# We use src\mcp_server.py as the entrypoint so Python automatically has src on sys.path.
Write-Host "Registering MCP server with Claude Code..."

claude mcp add --transport stdio $ServerName -- $PythonPath $ServerPath

if ($LASTEXITCODE -ne 0) {
    throw "Claude MCP registration failed."
}

Write-Host ""
Write-Host "========================================"
Write-Host " Registration complete"
Write-Host "========================================"
Write-Host ""
Write-Host "Verify with:"
Write-Host "  claude mcp list"
Write-Host ""
Write-Host "Then inside Claude Code, run:"
Write-Host "  /mcp"
Write-Host ""
Write-Host "Try asking Claude Code:"
Write-Host "  Use kube-sre-agent to run mcp_health."
Write-Host ""