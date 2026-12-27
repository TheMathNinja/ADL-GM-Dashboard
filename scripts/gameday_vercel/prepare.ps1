param(
    [Parameter(Mandatory)][string]$AdlRepository,
    [Parameter(Mandatory)][string]$FaflRepository,
    [Parameter(Mandatory)][string]$OutputDirectory
)
$ErrorActionPreference = 'Stop'
foreach ($league in 'ADL', 'FAFL') {
    $source = if ($league -eq 'ADL') { $AdlRepository } else { $FaflRepository }
    $target = Join-Path $OutputDirectory "vercel-$league"
    $files = @(
        'scripts/mfl_budget.py', 'scripts/football_season.py', 'scripts/collect_live_bonus.py', 'scripts/player_availability.py',
        'scripts/lineup_submissions.py', 'scripts/nfl_live_calendar.py',
        'scripts/fs_pregame_calibration.py', 'scripts/pooled_start_counts.py',
        'scripts/live_unit_status.py', 'scripts/mfl_stat_details.py',
        'scripts/nfl_teams.py', 'scripts/live_continuous_nig.py',
        'scripts/live_win_probability.py', 'data/mfl_stat_labels.json', 'data/recovery_rules.json',
        'data/live_win_probability.json', 'config/nfl_teams.json',
        'docs/bonus-games/matchups/index.json', 'docs/bonus-games/snapshots.json',
        'docs/playoff-picture/bracket-data.json'
    )
    if ($league -eq 'ADL') { $files += 'scripts/adl_optimal.py' }
    if (Test-Path (Join-Path $source "data/forecast-seed.json.gz")) { $files += "data/forecast-seed.json.gz" }
    foreach ($record in Get-ChildItem -Path (Join-Path $source 'docs/nfl-confirmed-finals/*.json')) {
        $files += 'docs/nfl-confirmed-finals/' + $record.Name
    }
    foreach ($file in $files) {
        $dest = Join-Path $target $file
        New-Item -ItemType Directory -Force (Split-Path $dest) | Out-Null
        Copy-Item -LiteralPath (Join-Path $source $file) -Destination $dest -Force
    }
    New-Item -ItemType Directory -Force (Join-Path $target api) | Out-Null
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot forecast.py) -Destination (Join-Path $target api/forecast.py) -Force
    @(
        '[project]', 'name = "gameday-forecast"', 'version = "0.1.0"',
        'requires-python = "==3.12.*"', 'dependencies = ["numpy==2.3.5", "scipy==1.18.1", "tzdata"]',
        '[tool.vercel]', 'entrypoint = "api.forecast:app"'
    ) | Set-Content (Join-Path $target pyproject.toml) -Encoding ascii
    $obsolete = Join-Path $target requirements.txt
    if (Test-Path -LiteralPath $obsolete) { Remove-Item -LiteralPath $obsolete }
    '{"functions":{"api/forecast.py":{"maxDuration":90,"includeFiles":"{scripts,data,config,docs}/**"}}}' | Set-Content (Join-Path $target vercel.json) -Encoding ascii
}
