# Called by build.ps1 -Package after the isolated browser test succeeds.
#Requires -Version 7.0
[CmdletBinding()]
param([Parameter(Mandatory)][string]$Exe)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$dist = Join-Path $root 'dist'
$zipName = 'Luma-windows-x64.zip'
$zipPath = Join-Path $dist $zipName
$metadata = cargo.exe metadata --format-version 1 --locked --offline --filter-platform x86_64-pc-windows-msvc | ConvertFrom-Json -Depth 100
if($LASTEXITCODE){ throw 'Unable to read locked dependencies' }
$version = ($metadata.packages | Where-Object id -eq $metadata.resolve.root).version
if(!$version -or (Get-Item -LiteralPath $Exe).VersionInfo.FileVersion -ne $version){
    throw 'The executable version must match Cargo.toml'
}

# Keep the notice for each dependency even when multiple crates use the same text.
$notices = [ordered]@{}
foreach($pkg in $metadata.packages | Where-Object source | Sort-Object name,version){
    $dir = Split-Path -Parent $pkg.manifest_path
    $files = @(Get-ChildItem -LiteralPath $dir -File | Where-Object Name -Match '^(LICENSE|LICENCE|COPYING|NOTICE|COPYRIGHT)' | Sort-Object Name)
    if(!$files.Count -and $pkg.name -in 'webview2-com','webview2-com-sys','webview2-com-macros'){
        $files = @(Get-Item -LiteralPath (Join-Path $root 'docs\webview2-rs-license.md'))
    }
    if(!$files.Count){ throw "Missing license for $($pkg.name)" }
    foreach($item in $files){
        $hash = (Get-FileHash -LiteralPath $item.FullName).Hash
        if(!$notices.Contains($hash)){
            $notices[$hash] = @{text=[IO.File]::ReadAllText($item.FullName).TrimEnd(); crates=@()}
        }
        $notices[$hash].crates += "$($pkg.name) $($pkg.version)"
    }
}
$text = foreach($entry in $notices.Values){
    '------------------------------------------------------------'
    $entry.crates -join ', '
    ''
    $entry.text
    ''
}
$intro = @"
Luma $version for Windows x64
Experimental, unsigned build. English is the default. Change it under Settings > Language.

Extract the files, then run Luma.exe. Requires Microsoft Edge WebView2 Runtime.
https://developer.microsoft.com/microsoft-edge/webview2/

Luma stores its profile in %LOCALAPPDATA%\LumaBrowser.
Back up that folder before upgrading. Use test accounts during the preview.
https://github.com/DontCallMeShurley/luma-browser
"@
$payload = [ordered]@{
    'Luma.exe' = [IO.File]::ReadAllBytes($Exe)
    'LICENSE' = [IO.File]::ReadAllBytes((Join-Path $root 'LICENSE'))
    'THIRD_PARTY.md' = [IO.File]::ReadAllBytes((Join-Path $root 'THIRD_PARTY.md'))
    'DEPENDENCIES.txt' = [Text.Encoding]::UTF8.GetBytes(($text -join [Environment]::NewLine))
    'README.txt' = [Text.Encoding]::UTF8.GetBytes($intro)
}
foreach($key in $payload.Keys){
    $bytes = $payload[$key]
    foreach($encoding in [Text.Encoding]::UTF8,[Text.Encoding]::Unicode){
        if($encoding.GetString($bytes) -match '(?i)[a-z]:[\\/]Users[\\/]'){
            throw "Found a local user path in $key"
        }
    }
}
[void][IO.Directory]::CreateDirectory($dist)
$temp = Join-Path $dist "$([guid]::NewGuid()).zip"
$archive = [IO.Compression.ZipFile]::Open($temp,'Create')
try {
    foreach($key in $payload.Keys){
        $stream = $archive.CreateEntry($key).Open()
        try { $stream.Write($payload[$key],0,$payload[$key].Length) } finally { $stream.Dispose() }
    }
} finally { $archive.Dispose() }
$check = [IO.Compression.ZipFile]::OpenRead($temp)
try {
    if($check.Entries.Count -ne $payload.Count){ throw 'Unexpected ZIP contents' }
    foreach($key in $payload.Keys){
        $stream = $check.GetEntry($key).Open()
        $source = [IO.MemoryStream]::new($payload[$key])
        try {
            if((Get-FileHash -InputStream $stream).Hash -ne (Get-FileHash -InputStream $source).Hash){
                throw "ZIP verification failed for $key"
            }
        } finally { $stream.Dispose(); $source.Dispose() }
    }
} finally { $check.Dispose() }
[IO.File]::Move($temp,$zipPath,$true)
$sum = (Get-FileHash -LiteralPath $zipPath -Algorithm SHA256).Hash.ToLowerInvariant()
"$sum  $zipName" | Set-Content -LiteralPath (Join-Path $dist 'SHA256SUMS.txt') -Encoding ascii
Get-Item -LiteralPath $zipPath | Select-Object Name,Length,@{Name='SHA256';Expression={$sum}}
