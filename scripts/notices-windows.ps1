# Materialize Rust notices before the release build so the EXE is self-contained.
[CmdletBinding()]
param([Parameter(Mandatory)][string]$Destination)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$metadata = cargo.exe metadata --format-version 1 --locked --offline --filter-platform x86_64-pc-windows-msvc | ConvertFrom-Json -Depth 100
if($LASTEXITCODE){ throw 'Unable to read locked dependencies' }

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
$text | Set-Content -LiteralPath $Destination -Encoding utf8
