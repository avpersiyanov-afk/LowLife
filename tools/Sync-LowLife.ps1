# PowerShell 7. Install a local copy so a pull cannot change the scheduled code.
param([switch]$Install, [string]$GitPath = 'git.exe')

$ErrorActionPreference = 'Stop'
$root = Join-Path $env:USERPROFILE 'Documents\Project\LowLife.extension'
$homeDir = Join-Path $env:LOCALAPPDATA 'LowLife\GitSync'
$log = Join-Path $homeDir 'status.txt'
$taskName = 'LowLife-Main-Sync'
$env:GIT_TERMINAL_PROMPT = '0'
$env:GCM_INTERACTIVE = 'never'
New-Item -ItemType Directory -Force -Path $homeDir | Out-Null
try {
    $git = (Get-Command $GitPath -CommandType Application | Select-Object -First 1).Source
    Set-Location -LiteralPath $root
    $top = & $git rev-parse --show-toplevel
    if ($LASTEXITCODE -ne 0 -or ($top -replace '/', '\') -ne $root) { throw 'Unexpected repository root' }
    $origin = & $git remote get-url origin
    if ($LASTEXITCODE -ne 0 -or $origin -notmatch '^(https://github\.com/|git@github\.com:)avpersiyanov-afk/LowLife(\.git)?$') {
        throw 'Unexpected origin'
    }
    if ($Install) {
        $copy = Join-Path $homeDir 'Sync-LowLife.ps1'
        Copy-Item -LiteralPath $PSCommandPath -Destination $copy -Force
        $exe = Join-Path $PSHOME 'pwsh.exe'
        if (-not (Test-Path -LiteralPath $exe)) { throw 'Install using PowerShell 7' }
        $argsLine = '-NoProfile -NonInteractive -WindowStyle Hidden -File "{0}" -GitPath "{1}"' -f $copy, $git
        $action = New-ScheduledTaskAction -Execute $exe -Argument $argsLine
        $user = "$env:USERDOMAIN\$env:USERNAME"
        $login = New-ScheduledTaskTrigger -AtLogOn -User $user
        $timer = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(15) -RepetitionInterval (New-TimeSpan -Minutes 15)
        $principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
        $settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable
        Register-ScheduledTask -TaskName $taskName -Action $action -Trigger @($login,$timer) -Principal $principal -Settings $settings -Force | Out-Null
    }

    $before = & $git rev-parse HEAD
    if ($LASTEXITCODE -ne 0) { throw 'Cannot resolve HEAD' }
    $message = 'Skipped: not on main'
    $branch = & $git branch --show-current
    if ($LASTEXITCODE -ne 0) { throw 'Cannot read branch' }
    if ($branch -eq 'main') {
        & $git fetch --quiet --no-tags origin refs/heads/main:refs/remotes/origin/main
        if ($LASTEXITCODE -ne 0) { throw 'Fetch failed' }
        $target = & $git rev-parse refs/remotes/origin/main
        if ($LASTEXITCODE -ne 0) { throw 'Cannot resolve origin/main' }
        $state = & $git status --porcelain --untracked-files=normal
        if ($LASTEXITCODE -ne 0) { throw 'Cannot read status' }
        $busy = @('MERGE_HEAD','CHERRY_PICK_HEAD','REVERT_HEAD','rebase-apply','rebase-merge','sequencer','index.lock','BISECT_START') |
            Where-Object { Test-Path -LiteralPath ".git\$_" }
        $current = & $git branch --show-current
        if ($LASTEXITCODE -ne 0 -or $current -ne 'main' -or $state -or $busy) {
            $message = 'Skipped: local changes, branch switch or active Git operation'
        } elseif ($before -eq $target) {
            $message = "Current: $before"
        } else {
            & $git merge-base --is-ancestor $before $target
            if ($LASTEXITCODE -eq 1) {
                $message = 'Skipped: main has local commits or diverged'
            } elseif ($LASTEXITCODE -ne 0) {
                throw 'Cannot compare commits'
            } else {
                & $git merge --quiet --ff-only --no-overwrite-ignore $target
                if ($LASTEXITCODE -ne 0) { throw 'Fast-forward failed' }
                $message = "Updated: $before -> $target"
            }
        }
    }
    "$(Get-Date -Format s) $message" | Set-Content -LiteralPath $log -Encoding UTF8
    Write-Output $message
} catch {
    "$(Get-Date -Format s) Error: $_" | Set-Content -LiteralPath $log -Encoding UTF8
    throw
}
