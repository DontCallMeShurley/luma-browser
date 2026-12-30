[CmdletBinding()]
param([switch]$Test,[switch]$Online,[switch]$Package,[switch]$MeasureBackups,[switch]$MeasureTabState,[switch]$MeasureProfile)
$ErrorActionPreference = 'Stop'
$toolsDir = Join-Path $env:LOCALAPPDATA 'LumaBuild'
$names = @('Path','Lib','Include','RUSTUP_HOME','CARGO_HOME','CARGO_TARGET_DIR','CARGO_BUILD_JOBS','CARGO_ENCODED_RUSTFLAGS','LUMA_NOTICES_FILE')
$before = @{}
foreach($name in $names){ $before[$name] = [Environment]::GetEnvironmentVariable($name) }
Push-Location -LiteralPath $PSScriptRoot
try {
    if(Test-Path -LiteralPath "$toolsDir\cargo\bin\cargo.exe"){
        $env:RUSTUP_HOME = Join-Path $toolsDir 'rustup'
        $env:CARGO_HOME = Join-Path $toolsDir 'cargo'
        $env:PATH = "$env:CARGO_HOME\bin;$env:PATH"
    }
    $vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
    if(Test-Path -LiteralPath $vswhere){
        $vs = & $vswhere -latest -prerelease -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
        if($vs){
            $msvc = Get-ChildItem -LiteralPath "$vs\VC\Tools\MSVC" -Directory | Sort-Object Name -Descending | Select-Object -First 1
            $sdk = Join-Path ${env:ProgramFiles(x86)} 'Windows Kits\10'
            $ver = (Get-ChildItem -LiteralPath "$sdk\Lib" -Directory | Sort-Object Name -Descending | Select-Object -First 1).Name
            $env:PATH = "$msvc\bin\Hostx64\x64;$sdk\bin\$ver\x64;$env:PATH"
            $env:LIB = "$msvc\lib\x64;$sdk\Lib\$ver\ucrt\x64;$sdk\Lib\$ver\um\x64"
            $env:INCLUDE = "$msvc\include;$sdk\Include\$ver\ucrt;$sdk\Include\$ver\um;$sdk\Include\$ver\shared"
        }
    }
    $env:CARGO_BUILD_JOBS = if ($env:GITHUB_ACTIONS -eq 'true') {
        [Math]::Min(4, [Environment]::ProcessorCount)
    } else { 2 }
    $env:CARGO_TARGET_DIR = Join-Path $toolsDir 'target'
    if($Package){
        $Test = $true
        $env:CARGO_TARGET_DIR = Join-Path $toolsDir 'portable'
        $env:CARGO_ENCODED_RUSTFLAGS = @(
            "--remap-path-prefix=$PSScriptRoot=/luma"
            "--remap-path-prefix=$env:USERPROFILE=/build"
            "-Clink-arg=/PDBALTPATH:%_PDB%"
        ) -join [char]31
    }
    $env:LUMA_NOTICES_FILE = $null
    if($Test -or $Online -or $MeasureBackups -or $MeasureTabState -or $MeasureProfile){
        cargo.exe test --release --locked
        if($LASTEXITCODE){throw 'Unit tests failed'}
    }
    function Write-LumaMeasurement([string]$TestName, [string]$Marker, [string]$Destination){
        $lines = cargo.exe test --locked --release $TestName -- --exact --ignored --nocapture --test-threads=1
        if($LASTEXITCODE){throw "Measurement failed for $TestName"}
        $sample = @($lines | Where-Object { $_.StartsWith($Marker) })
        if($sample.Count -ne 1){throw "Missing measurement for $TestName"}
        $sample[0].Substring($Marker.Length) | Set-Content -LiteralPath $Destination -Encoding utf8
    }
    if($MeasureBackups){
        Write-LumaMeasurement 'profile::tests::measure_backup_preparation' 'BACKUP_MEASUREMENT ' 'backup.json'
    }
    if($MeasureTabState){
        Write-LumaMeasurement 'tab_state::tests::measure_tab_state' 'TAB_STATE_MEASUREMENT ' 'tab-state.json'
        Write-LumaMeasurement 'tab_state::tests::measure_tab_lookup' 'TAB_LOOKUP_MEASUREMENT ' 'tab-lookup.json'
    }
    if($MeasureProfile){
        Write-LumaMeasurement 'profile::tests::measure_profile_load' 'PROFILE_LOAD_MEASUREMENT ' 'profile-load.json'
        Write-LumaMeasurement 'session::tests::measure_session_checkpoint' 'CHECKPOINT_MEASUREMENT ' 'checkpoint.json'
        Write-LumaMeasurement 'visit_bench::paired_visit_saves' 'VISIT_SAVE_MEASUREMENT ' 'visit-saves.json'
    }
    if($Package){
        $env:LUMA_NOTICES_FILE = Join-Path $env:CARGO_TARGET_DIR 'LumaNotices.txt'
        & (Join-Path $PSScriptRoot 'scripts\notices-windows.ps1') -Destination $env:LUMA_NOTICES_FILE
    }
    cargo.exe build --release --locked
    if($LASTEXITCODE){throw 'Build failed'}
    $exe = Join-Path $env:CARGO_TARGET_DIR 'release\luma.exe'
    if($Test -or $Online){
        # Exercise the initial document and force a pre-script fallback.
        foreach($fallback in $false,$true){
            $options = @('--self-test')
            if($fallback){$options += '--test-shell-fallback'}
            elseif($Online){$options += '--online-test'}
            # Windows can recycle a PID while a previous test's files still exist.
            $sandbox = Join-Path ([IO.Path]::GetTempPath()) ("LumaTest-" + [guid]::NewGuid().ToString("N"))
            [void][IO.Directory]::CreateDirectory($sandbox)
            $previousTemp = $env:TEMP
            $previousTmp = $env:TMP
            try {
                $env:TEMP = $env:TMP = $sandbox
                $proc = Start-Process -FilePath $exe -ArgumentList $options -WindowStyle Hidden -Wait -PassThru
            } finally {
                $env:TEMP = $previousTemp
                $env:TMP = $previousTmp
            }
            $dir = Join-Path $sandbox "LumaCheck-$($proc.Id)"
            if($proc.ExitCode){throw "Test failed. See $dir"}
            $result = Get-Content -Raw -LiteralPath "$dir\result.json" | ConvertFrom-Json
            if(-not $result.ok){throw "Test failed. See $dir"}
            $path = if($fallback){'Shell fallback'}else{'Shell initial'}
            $starts = @(Get-Content -LiteralPath "$dir\trace.txt" | Where-Object { $_ -in 'Shell fallback','Shell initial' })
            if($starts.Count -ne 1 -or $starts[0] -ne $path){throw "Unexpected startup path. See $dir"}
            Write-Output "$($result.passed.Count) checks passed. $path. See $dir"
        }
    }
    if($Package){
        & (Join-Path $PSScriptRoot 'scripts\package.ps1') -Exe $exe
        return
    }
    Copy-Item -LiteralPath $exe -Destination (Join-Path $PSScriptRoot 'Luma.exe')
    Get-Item -LiteralPath '.\Luma.exe' | Select-Object FullName,Length
} finally {
    Pop-Location
    foreach($name in $names){ [Environment]::SetEnvironmentVariable($name,$before[$name]) }
}
