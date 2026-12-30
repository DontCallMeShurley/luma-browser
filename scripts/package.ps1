# Called after the isolated WebView2 tests. Publish a single Windows executable.
#Requires -Version 7.0
[CmdletBinding()]
param([Parameter(Mandatory)][string]$Exe)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$dist = Join-Path $root 'dist'
$name = 'Luma.exe'
$path = Join-Path $dist $name
$metadata = cargo.exe metadata --format-version 1 --locked --offline --filter-platform x86_64-pc-windows-msvc | ConvertFrom-Json -Depth 100
if($LASTEXITCODE){ throw 'Unable to read locked dependencies' }
$version = ($metadata.packages | Where-Object id -eq $metadata.resolve.root).version
if(!$version -or (Get-Item -LiteralPath $Exe).VersionInfo.FileVersion -ne $version){
    throw 'The executable version must match Cargo.toml'
}

$bytes = [IO.File]::ReadAllBytes($Exe)
$binary = [Text.Encoding]::UTF8.GetString($bytes)
# Keep the embedded markup shared by normal startup, fallback and smoke code.
$marker = '<div id="tabs" role="tablist">'
$first = $binary.IndexOf($marker, [StringComparison]::Ordinal)
if($first -lt 0 -or $first -ne $binary.LastIndexOf($marker, [StringComparison]::Ordinal)){
    throw 'Expected one copy of the tab strip in the embedded interface'
}
if($binary -match '(?i)[a-z]:[\\/]Users[\\/]' -or
   [Text.Encoding]::Unicode.GetString($bytes) -match '(?i)[a-z]:[\\/]Users[\\/]'){
    throw 'Local user path found in the Windows package'
}
foreach($notice in @((Join-Path $root 'LICENSE'), (Join-Path $root 'THIRD_PARTY.md'), $env:LUMA_NOTICES_FILE)){
    $text = [IO.File]::ReadAllText($notice).Trim()
    if(!$text -or !$binary.Contains($text)){ throw 'Missing embedded license or third-party notices' }
}
[void][IO.Directory]::CreateDirectory($dist)
$temp = Join-Path $dist "$([guid]::NewGuid()).tmp"
try {
    [IO.File]::WriteAllBytes($temp, $bytes)
    $sum = (Get-FileHash -LiteralPath $temp -Algorithm SHA256).Hash.ToLowerInvariant()
    if($sum -ne (Get-FileHash -LiteralPath $Exe).Hash){ throw 'Executable copy failed verification' }
    [IO.File]::Move($temp, $path, $true)
} finally {
    if(Test-Path -LiteralPath $temp){ Remove-Item -LiteralPath $temp }
}
"$sum  $name" | Set-Content -LiteralPath (Join-Path $dist 'SHA256SUMS.txt') -Encoding ascii
Get-Item -LiteralPath $path | Select-Object Name,Length,@{Name='SHA256';Expression={$sum}}
