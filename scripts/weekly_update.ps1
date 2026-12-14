# Weekly refresh of the Industrial Intelligence dashboard (Windows task "industrial-intelligence weekly").
#   1. scripts\weekly_update.py downloads new data (SEC_USER_AGENT from the environment for EDGAR), rebuilds the
#      live steps and stages the dashboard bundle in data\staged\dashboard\, then checks it: the study's results are
#      byte-equal to the published bundle, 20 companies, today's date, no phone numbers or e-mail addresses.
#   2. If the website folder sits next to this repository (..\website\tools\publish_app.py), the changed bundle files
#      go to the live site, apps/industrial-intelligence/ only, and the app's /static/ links get the site's version
#      stamps. Nothing is published when step 1 fails.
# Logs: data\logs\weekly_<date>_<time>.log; last run's summary: data\logs\weekly_status.json.
# Exit code: 1 rebuild failed, 2 check failed (nothing published), 3 publish failed, else 0.
# Manual run:  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\weekly_update.ps1
# Test run:    add -DryRun (no downloads: rebuild from the cache; the publisher only reports what it would send)
param([switch]$DryRun)
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$logs = Join-Path $root "data\logs"
New-Item -ItemType Directory -Force $logs | Out-Null
$log = Join-Path $logs ("weekly_{0}.log" -f (Get-Date -Format "yyyyMMdd_HHmm"))
$stage = Join-Path $root "data\staged\dashboard"
$py = "`"$root\.venv\Scripts\python.exe`" -X utf8 -u -W ignore"
$offline = if ($DryRun) { " --offline" } else { "" }
$dry = if ($DryRun) { " --dry-run" } else { "" }
cmd /c "$py `"$root\scripts\weekly_update.py`" --stage `"$stage`"$offline >> `"$log`" 2>&1"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
$site = Join-Path (Split-Path -Parent $root) "website"
$publisher = Join-Path $site "tools\publish_app.py"
if (Test-Path $publisher) {
    $sitepy = "`"$site\.venv\Scripts\python.exe`" -X utf8 -u"
    cmd /c "$sitepy `"$publisher`" industrial-intelligence `"$stage`" --subdir data --sync-stamps$dry >> `"$log`" 2>&1"
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
exit 0
