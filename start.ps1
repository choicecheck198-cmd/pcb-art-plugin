$ErrorActionPreference = 'Stop'
$python = Join-Path $PSScriptRoot '.venv/Scripts/python.exe'
if (!(Test-Path -LiteralPath $python)) {
    $python = (Get-Command python).Source
    $workspaceDeps = Join-Path (Split-Path $PSScriptRoot) 'work/slic-deps'
    if (Test-Path -LiteralPath $workspaceDeps) {
        $env:PYTHONPATH = $workspaceDeps
    }
}
$url = 'http://127.0.0.1:8765/'
$logs = Join-Path $PSScriptRoot 'runs'
$errors = Join-Path $logs 'server.err.log'

function Test-Workshop {
    try {
        $page = Invoke-WebRequest -Uri $url -TimeoutSec 3 -NoProxy -UseBasicParsing
        return $page.StatusCode -eq 200 -and $page.Content.Contains('PCB 图像工坊')
    } catch {
        return $false
    }
}

if (Test-Workshop) {
    Write-Output "PCB 图像工坊已运行 $url"
    exit 0
}
New-Item -ItemType Directory -Path $logs -Force | Out-Null
if (Test-Path -LiteralPath $errors) {
    Move-Item -LiteralPath $errors -Destination (Join-Path $logs 'server.previous.log') -Force
}
$service = Start-Process -FilePath $python -ArgumentList '-u', '-m', 'pcb_art.server' `
    -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput (Join-Path $logs 'server.log') -RedirectStandardError $errors
for ($attempt = 0; $attempt -lt 40; $attempt++) {
    if ($service.HasExited) { throw "工作台启动失败，请查看 $errors" }
    if (Test-Workshop) {
        Write-Output "PCB 图像工坊已在后台启动 $url"
        exit 0
    }
    Start-Sleep -Milliseconds 500
}
throw "工作台启动超时，请查看 $errors"
