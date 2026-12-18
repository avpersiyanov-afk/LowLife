param([string]$BuildName='dist')
$ErrorActionPreference='Stop'
if ($BuildName -notmatch '^[a-zA-Z0-9_-]+$') { throw 'Invalid build name' }
Set-Location "$PSScriptRoot/../.."
$dest = Join-Path $PWD ".venv/$BuildName"
New-Item -ItemType Directory -Force "$dest/gateway/bin" | Out-Null
& "$env:WINDIR/Microsoft.NET/Framework64/v4.0.30319/csc.exe" /target:library /reference:System.Web.dll "/out:$dest/gateway/bin/LowLifeGateway.dll" "$PSScriptRoot\iis\Gateway.cs"
if ($LASTEXITCODE) {throw 'Gateway compile failed'}
Copy-Item apps/engineering/iis/web.config "$dest/gateway/"
& .venv/Scripts/python -m PyInstaller --noconfirm --clean --onedir --name LowLifeServer --distpath $dest --workpath .venv/build --specpath .venv --paths "$PWD" --paths "$PWD/lib" --hidden-import sqlalchemy.dialects.postgresql.psycopg --hidden-import sqlalchemy.dialects.sqlite.pysqlite --collect-all psycopg_binary --add-data "$PWD/apps/engineering/static;apps/engineering/static" --add-data "$PWD/apps/engineering/env.py;apps/engineering" --add-data "$PWD/apps/engineering/versions/*.py;apps/engineering/versions" "$PWD/apps/engineering/run.py"
if ($LASTEXITCODE) {throw 'Server build failed'}
Copy-Item apps/engineering/LowLifeService.xml "$dest/LowLifeServer/"
Copy-Item apps/engineering/Run-Demo.cmd "$dest/LowLifeServer/"
New-Item -ItemType Directory -Force "$dest/manual" | Out-Null
Copy-Item docs/engineering-base/* "$dest/manual/" -Recurse -Force
