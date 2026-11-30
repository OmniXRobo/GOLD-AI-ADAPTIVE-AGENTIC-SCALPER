# Owner-approved cleanup and fresh virtual start (docs/audit/STORAGE_AUDIT_2026-11-30.md, approved "all" on
# 2026-11-30). Run once on the VPS from any folder:
#   powershell -ExecutionPolicy Bypass -File deploy\windows\cleanup-20261130.ps1
# Steps: stop the service, reset-virtual A1-A8 (rows archived to backups\ first), delete MT5/app logs and temp files
# (C1-C4, D1-D2), compact the database (B1), turn on automatic storage cleanup, start the service.
# Every step is written to logs\cleanup-20261130.log. Any failure stops the script and restarts the service.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location $root
$log = Join-Path $root "logs\cleanup-20261130.log"
function Say($m) { $line = "$(Get-Date -Format o) $m"; Write-Host $line; Add-Content $log $line }
function FreeGB { [math]::Round((Get-PSDrive C).Free / 1GB, 2) }
function Remove-Old($path, $days, $label) {
    if (-not (Test-Path $path)) { Say "${label}: $path not found, skipped"; return }
    $cut = (Get-Date).AddDays(-$days)
    $files = Get-ChildItem $path -Recurse -File -Force -ErrorAction SilentlyContinue | Where-Object { $_.LastWriteTime -lt $cut }
    $bytes = ($files | Measure-Object Length -Sum).Sum
    $n = 0
    foreach ($f in $files) { try { Remove-Item $f.FullName -Force -ErrorAction Stop; $n++ } catch { } }
    Say ("{0}: removed {1} of {2} files, {3:N0} MB" -f $label, $n, @($files).Count, ($bytes / 1MB))
}
$py = Join-Path $root ".venv\Scripts\python.exe"
# Python writes its INFO log lines to stderr; under ErrorActionPreference=Stop, Windows PowerShell 5.1 turns the
# first such line into a terminating error (this stopped the first run). Run Python with Continue and judge it
# by its exit code only.
function Invoke-Py([string[]]$pyArgs) {
    $old = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    & $py @pyArgs 2>&1 | Where-Object { "$_" -notmatch "tick archive:" } | ForEach-Object { Add-Content $log "$_" }
    $code = $LASTEXITCODE
    $ErrorActionPreference = $old
    if ($code -ne 0) { throw "python $($pyArgs -join ' ') failed (exit $code); see $log" }
}
$mq = Join-Path $env:APPDATA "MetaQuotes\Terminal"
$before = FreeGB
Say "START cleanup; C: free $before GB; DB $([math]::Round((Get-Item data\gold_ai.db).Length / 1GB, 2)) GB"

# 1. stop the service
New-Item -ItemType File -Force logs\STOP | Out-Null
Stop-ScheduledTask -TaskName GoldAI-Equiti -ErrorAction SilentlyContinue
Get-CimInstance Win32_Process -Filter "name='python.exe'" | Where-Object { $_.CommandLine -match "gold_ai .*serve" } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Start-Sleep -Seconds 5
if (Get-NetTCPConnection -LocalPort 8001 -State Listen -ErrorAction SilentlyContinue) { throw "service still listening on 8001" }
Say "service stopped"

try {
    # 2. A1-A8. The first run (10:18 UTC) completed A1-A6 and part of A7 before PowerShell stopped on Python's log
    #    output; only A7 and A8 are left. A1-A6 are not run again: they would delete the fresh engines' new state.
    $done = & $py -c "import sqlite3;c=sqlite3.connect('data/gold_ai.db');print(c.execute('select count(*) from audit_log where action=?',('virtual_reset',)).fetchone()[0])"
    if ("$done".Trim() -eq "0") {
        Invoke-Py @("-m", "gold_ai", "--config", "config.local.json", "reset-virtual", "--items", "A7,A8",
                    "--approved-by", "owner mignas, project thread, 'Approve all', 2026-11-30 09:04 UTC")
        # results are counted from the first reset run, when the virtual history was removed
        Invoke-Py @("-c", "import sqlite3,json;c=sqlite3.connect('data/gold_ai.db');c.execute('update kv_state set value=? where key=?',(json.dumps({'v':'2026-11-30T10:18:19+00:00'}),'adaptive_review:since'));c.commit()")
        Say "A7-A8 done; results counted from 2026-11-30 10:18 UTC"
    } else { Say "reset already recorded, skipped" }

    # 3. C1-C4, D1-D2
    Remove-Old (Join-Path $mq "FE03D68273D9C1C1A4C55978BE0380F1\Tester\logs") 0 "C1 MT5_Research tester logs"
    Remove-Old (Join-Path $mq "BF16A1364B5EB523A7369E9EB554A60B\logs") 7 "C2 MT5_1 logs > 7 days"
    Remove-Old (Join-Path $mq "ECFC27B168D5E639F10EA3065D31ED6A\logs") 7 "C3 MT5_2 logs > 7 days"
    Remove-Old (Join-Path $mq "0B8FBD5193C61DAE31CE269CB4F19FE1\temp") 0 "C4 MT5_4 temp"
    Remove-Old (Join-Path $mq "F5344FFE649EEE1AC2A85E99CC0FE9D9\temp") 0 "C4 MT5_5 temp"
    Remove-Old (Join-Path $root "logs") 7 "D1 app logs > 7 days"
    Remove-Old $env:TEMP 1 "D2 temp files > 24 h"
    Say "files done; C: free $(FreeGB) GB"

    # 4. B1: compact the database (needs free space about the size of the remaining data)
    Invoke-Py @("-m", "gold_ai", "--config", "config.local.json", "compact-db")
    Say "B1 done; DB $([math]::Round((Get-Item data\gold_ai.db).Length / 1GB, 2)) GB; C: free $(FreeGB) GB"

    # 5. retention policy approved: automatic safe cleanup on; MT5_1 terminal logs kept 7 days
    Invoke-Py @("-c", "import json;p='config.local.json';d=json.load(open(p,encoding='utf-8-sig'));d['storage_auto_cleanup']=True;d['storage_extra_log_dirs']=[r'%APPDATA%\MetaQuotes\Terminal\BF16A1364B5EB523A7369E9EB554A60B\logs'];json.dump(d,open(p,'w',encoding='utf-8'),indent=4)")
    Say "storage_auto_cleanup enabled"
}
finally {
    # 6. always start the service again
    Remove-Item logs\STOP -ErrorAction SilentlyContinue
    Start-ScheduledTask -TaskName GoldAI-Equiti
    Say "service started"
}
$after = FreeGB
Say ("END; C: free before {0} GB, after {1} GB, recovered {2:N2} GB" -f $before, $after, ($after - $before))


