param(
    [switch]$KeepAlive,
    [switch]$Worker,
    [string]$EdaCliPath
)

$ErrorActionPreference = 'Stop'
$url = 'http://127.0.0.1:8765/'
$logs = Join-Path $PSScriptRoot 'runs'
$taskName = 'PCB Art Workshop - EasyEDA'
$windowsPowerShell = Join-Path $env:WINDIR 'System32/WindowsPowerShell/v1.0/powershell.exe'
$scriptHost = Join-Path $env:WINDIR 'System32/wscript.exe'
$launcher = Join-Path $PSScriptRoot 'eda/workshop-launch.js'
$workerArguments = '//B //NoLogo "' + $launcher + '" "' + $windowsPowerShell + '" "' + $PSCommandPath + '"'

function Test-Workshop {
    try {
        $page = Invoke-WebRequest -Uri $url -TimeoutSec 3 -NoProxy -UseBasicParsing
        return $page.StatusCode -eq 200 -and $page.Content.Contains('PCB 图像工坊')
    } catch {
        return $false
    }
}

function Start-WindowlessProcess {
    param([string]$FilePath, [string]$Arguments)

    $info = [Diagnostics.ProcessStartInfo]::new($FilePath, $Arguments)
    $info.WorkingDirectory = $PSScriptRoot
    $info.UseShellExecute = $false
    $info.CreateNoWindow = $true
    $info.RedirectStandardOutput = $true
    $info.RedirectStandardError = $true
    $info.StandardOutputEncoding = [Text.Encoding]::UTF8
    return [Diagnostics.Process]::Start($info)
}

function Invoke-EdaCli {
    param([string]$Arguments)

    $process = Start-WindowlessProcess -FilePath $EdaCliPath -Arguments $Arguments
    try {
        $output = $process.StandardOutput.ReadToEndAsync()
        $errors = $process.StandardError.ReadToEndAsync()
        $capture = [Threading.Tasks.Task[]]@($output, $errors)
        if (!$process.WaitForExit(10000) -or ![Threading.Tasks.Task]::WaitAll($capture, 1000)) {
            if (!$process.HasExited) {
                try { $process.Kill() } catch [InvalidOperationException] {}
            }
            return
        }
        if ($output.Result) { $output.Result | ConvertFrom-Json }
    } finally {
        $process.Dispose()
    }
}

function Test-EdaLogin {
    $response = Invoke-EdaCli 'session list'
    if (!$response.ok) { return $false }

    $probe = Join-Path $PSScriptRoot 'eda/workshop-session.js'
    foreach ($session in $response.value) {
        if ($session.status -ne 'alive' -or $session.headless) { continue }
        $sessionId = [guid]::Empty
        if (![guid]::TryParse($session.sessionId, [ref]$sessionId)) { continue }
        $account = Invoke-EdaCli "invoke --session $sessionId --timeout 3000 --code-file `"$probe`""
        if ($account.ok -and $account.value -eq $true) { return $true }
    }
    return $false
}

if (!$Worker) {
    if ($KeepAlive) {
        $user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
        $cli = (Get-Command lceda-pro -CommandType Application).Source
        $scheduledArguments = $workerArguments + ' "' + $cli + '"'
        $task = Get-ScheduledTask -TaskName $taskName -TaskPath '\' -ErrorAction SilentlyContinue
        if ($task) {
            $existing = $task.Actions[0]
            $legacyArguments = '-NoProfile -NonInteractive -WindowStyle Hidden -File "' + $PSCommandPath + '" -Worker -EdaCliPath "'
            $sameLauncher = $existing.Execute -eq $scriptHost -and $existing.Arguments.StartsWith($workerArguments + ' "')
            $sameLegacyScript = $existing.Execute -eq $windowsPowerShell -and $existing.Arguments.StartsWith($legacyArguments)
            if ($task.Actions.Count -ne 1 -or !($sameLauncher -or $sameLegacyScript)) {
                throw "任务 $taskName 指向其他工作目录。请在任务计划程序中核对它的操作。"
            }
        }
        $action = New-ScheduledTaskAction -Execute $scriptHost -Argument $scheduledArguments -WorkingDirectory $PSScriptRoot
        $retry = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 1)
        $principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
        $settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -StartWhenAvailable `
            -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero)
        $task = Register-ScheduledTask -TaskName $taskName -TaskPath '\' -Action $action `
            -Trigger $retry -Principal $principal -Settings $settings -Force
        if ($task.State -ne 'Running') { Start-ScheduledTask -TaskName $taskName -TaskPath '\' }
        Write-Output "已启用嘉立创 EDA 登录检测。检测到已登录后启动图像工坊 $url"
        exit 0
    }

    if (!(Test-Workshop)) {
        Start-Process -FilePath $scriptHost -ArgumentList $workerArguments `
            -WorkingDirectory $PSScriptRoot -WindowStyle Hidden
        $deadline = (Get-Date).AddSeconds(20)
        while (!(Test-Workshop)) {
            if ((Get-Date) -ge $deadline) {
                throw "工作台启动超时。请查看 $logs/server.err.log 和 server.lifecycle.log"
            }
            Start-Sleep -Milliseconds 500
        }
    }
    Write-Output "PCB 图像工坊已运行 $url"
    exit 0
}

# The scheduled action runs this branch in Windows PowerShell and waits for Python.
$lock = [Threading.Mutex]::new($false, 'Local\PCBArtWorkshop-8765')
$locked = $false
try {
    try {
        $locked = $lock.WaitOne(0)
    } catch [Threading.AbandonedMutexException] {
        $locked = $true
    }
    if (!$locked) { exit 0 }

    $listeners = [Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners()
    if ($listeners | Where-Object { $_.Port -eq 8765 -and $_.Address.ToString() -in @('127.0.0.1', '0.0.0.0', '::') }) {
        exit 0
    }
    if ($EdaCliPath -and !(Test-EdaLogin)) { exit 0 }

    New-Item -ItemType Directory -Path $logs -Force | Out-Null
    $errors = Join-Path $logs 'server.err.log'
    $lifecycle = Join-Path $logs 'server.lifecycle.log'
    try {
        $python = Join-Path $PSScriptRoot '.venv/Scripts/python.exe'
        if (!(Test-Path -LiteralPath $python)) {
            $python = (Get-Command python -CommandType Application).Source
            $workspaceDeps = Join-Path (Split-Path $PSScriptRoot) 'work/slic-deps'
            if (Test-Path -LiteralPath $workspaceDeps) { $env:PYTHONPATH = $workspaceDeps }
        }
        if (Test-Path -LiteralPath $errors) {
            Move-Item -LiteralPath $errors -Destination (Join-Path $logs 'server.previous.log') -Force
        }
        $stdout = $stderr = $service = $null
        try {
            $stdout = [IO.FileStream]::new((Join-Path $logs 'server.log'), 'Create', 'Write', 'Read', 1)
            $stderr = [IO.FileStream]::new($errors, 'Create', 'Write', 'Read', 1)
            $service = Start-WindowlessProcess -FilePath $python -Arguments '-u -m pcb_art.server'
            $capture = [Threading.Tasks.Task[]]@(
                $service.StandardOutput.BaseStream.CopyToAsync($stdout),
                $service.StandardError.BaseStream.CopyToAsync($stderr)
            )
            Add-Content -LiteralPath $lifecycle -Value "$(Get-Date -Format o) started PID $($service.Id)" -Encoding utf8
            $service.WaitForExit()
            [Threading.Tasks.Task]::WaitAll($capture)
            $exitCode = $service.ExitCode
            Add-Content -LiteralPath $lifecycle -Value "$(Get-Date -Format o) exited PID $($service.Id) code $exitCode" -Encoding utf8
            exit $exitCode
        } finally {
            if ($service) { $service.Dispose() }
            if ($stderr) { $stderr.Dispose() }
            if ($stdout) { $stdout.Dispose() }
        }
    } catch {
        Add-Content -LiteralPath $lifecycle -Value "$(Get-Date -Format o) $($_.Exception.Message)" -Encoding utf8
        throw
    }
} finally {
    if ($locked) { $lock.ReleaseMutex() }
    $lock.Dispose()
}
