param(
    [Parameter(Mandatory=$true)][string]$GeometryFile,
    [string]$Name='PCB Art',
    [string]$RunFolder
)
$ErrorActionPreference = 'Stop'
$app = (Get-Command lceda-pro).Source
$geometry = Get-Content -LiteralPath $GeometryFile -Raw | ConvertFrom-Json -AsHashtable
$colors = @('purple','green','blue','red','white','yellow','black')
$allowedLayers = @('TOP','TOP_SOLDER_MASK','TOP_SILKSCREEN','BOTTOM','BOTTOM_SOLDER_MASK')
if ($geometry.boardMm -ne 100 -or $geometry.gridMm -ne .02 -or $geometry.marginMm -ne 2 -or
    $colors -notcontains $geometry.mask -or $geometry.layers -isnot [System.Collections.IDictionary]) {
    throw 'Invalid PCB artwork geometry.'
}
foreach ($layer in $geometry.layers.Keys) {
    if ($allowedLayers -notcontains $layer) { throw "Invalid layer $layer." }
    foreach ($r in $geometry.layers[$layer]) {
        if ($r.Count -ne 4 -or ($r | Where-Object { $_ -isnot [long] -and $_ -isnot [int] }) -or
            $r[0] -lt 0 -or $r[1] -lt 0 -or $r[2] -le 0 -or $r[3] -le 0 -or
            $r[0]+$r[2] -gt 4800 -or $r[1]+$r[3] -gt 4800) { throw "Invalid rectangle on $layer." }
    }
}
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss-fff'
if (!$RunFolder) { $RunFolder = Join-Path (Split-Path $PSScriptRoot) "runs/$stamp" }
if (Test-Path -LiteralPath $RunFolder) { throw "Choose a new run directory: $RunFolder" }
$folder = (New-Item -ItemType Directory -Path $RunFolder -Force).FullName

function Invoke-EdaCli([string]$Step,[string]$Arguments) {
    $stdout = Join-Path $folder "$Step.json"
    $stderr = Join-Path $folder "$Step.err"
    $process = Start-Process -FilePath $app -ArgumentList $Arguments -RedirectStandardOutput $stdout -RedirectStandardError $stderr -WindowStyle Hidden -PassThru
    if (!$process.WaitForExit(250000)) { throw "EDA step timed out: $Step. Check $folder before retrying." }
    $result = Get-Content -LiteralPath $stdout -Raw | ConvertFrom-Json
    if (!$result.ok) { throw "EDA step failed: $Step. See $stdout and $stderr." }
    return $result.value
}

$session = (Invoke-EdaCli 'open' 'open').sessionId
$settings = @{name="$Name $stamp"; mask=$geometry.mask} | ConvertTo-Json -Compress
$createSource = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'create.js') -Raw
$createPath = Join-Path $folder 'invoke-create.js'
Set-Content -LiteralPath $createPath -Value ('const settings='+$settings+';'+[Environment]::NewLine+$createSource) -Encoding utf8
$prefix = 'invoke --session '+$session+' --timeout 240000 --code-file '
$identity = Invoke-EdaCli 'create' ($prefix+'"'+$createPath+'"')
$identityJson = $identity | ConvertTo-Json -Compress
$geometryJson = $geometry | ConvertTo-Json -Depth 12 -Compress
$drawSource = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'draw.js') -Raw
$drawPath = Join-Path $folder 'invoke-draw.js'
Set-Content -LiteralPath $drawPath -Value ('const identity='+$identityJson+'; const geometry='+$geometryJson+';'+[Environment]::NewLine+$drawSource) -Encoding utf8
$draw = Invoke-EdaCli 'draw' ($prefix+'"'+$drawPath+'"')
Write-Output "Project: $($identity.project)"
Write-Output "Set the 3D preview solder-mask color to $($draw.mask)."
Write-Output "CLI logs: $folder"
