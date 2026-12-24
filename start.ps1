$ErrorActionPreference = 'Stop'
$python = Join-Path $PSScriptRoot '.venv/Scripts/python.exe'
if (!(Test-Path -LiteralPath $python)) {
    $python = (Get-Command python).Source
    $workspaceDeps = Join-Path (Split-Path $PSScriptRoot) 'work/slic-deps'
    if (Test-Path -LiteralPath $workspaceDeps) {
        $env:PYTHONPATH = $workspaceDeps
    }
}
Push-Location -LiteralPath $PSScriptRoot
try { & $python -m pcb_art.server }
finally { Pop-Location }
exit $LASTEXITCODE
