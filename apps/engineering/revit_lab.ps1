$ErrorActionPreference='Stop'
$env:LL_LAB_ROOT=(Resolve-Path "$PSScriptRoot/../..").Path
$env:LL_LAB_OUTPUT=Join-Path $env:LOCALAPPDATA ("LowLife\RevitLab\"+[guid]::NewGuid().ToString('N'))
$env:LL_BLOCKED_PIDS='0,'+((Get-Process Revit -ErrorAction SilentlyContinue).Id -join ',')
New-Item -ItemType Directory -Path $env:LL_LAB_OUTPUT | Out-Null
Write-Output $env:LL_LAB_OUTPUT
pyrevit run "$PSScriptRoot/revit_lab.py" --revit=2024
$report=Join-Path $env:LL_LAB_OUTPUT 'run.log'
if (!(Test-Path $report)) { throw "No report in $env:LL_LAB_OUTPUT" }
$lines=Get-Content $report -Encoding UTF8
$lines
if ($lines[-1] -ne 'PASS') { throw 'Revit lab failed' }
