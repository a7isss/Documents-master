# Run on the Windows publisher machine with the signing certificate installed.
param(
    [Parameter(Mandatory)][ValidatePattern('^[A-Fa-f0-9]{40}$')][string]$PublisherThumbprint,
    [Parameter(Mandatory)][uri]$TimestampUrl
)
$ErrorActionPreference = 'Stop'
if (!$TimestampUrl.IsAbsoluteUri -or $TimestampUrl.Scheme -notin @('http','https')) {
    throw 'Expected an absolute timestamp service URL'
}
$root = Split-Path $PSScriptRoot -Parent
$repo = (Resolve-Path (Join-Path $root '..\..')).Path
function Invoke-ReleaseStep([string]$Program, [string[]]$Arguments) {
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Program failed with exit code $LASTEXITCODE" }
}
Push-Location $root
try {
    Invoke-ReleaseStep python @('-X','utf8',"$repo\work\check.py")
    Invoke-ReleaseStep npm.cmd @('ci')
    Invoke-ReleaseStep npm.cmd @('run','build')
    Invoke-ReleaseStep npm.cmd @('run','test:ui')
    Invoke-ReleaseStep python @('-X','utf8','scripts/bundle_python.py')
    Invoke-ReleaseStep cargo @('test','--release','--locked','--lib','--manifest-path','src-tauri/Cargo.toml')
    $config = @{bundle=@{windows=@{
        certificateThumbprint=$PublisherThumbprint
        digestAlgorithm='sha256'
        timestampUrl=$TimestampUrl.AbsoluteUri
    }}} | ConvertTo-Json -Compress -Depth 5
    $started = Get-Date
    $configPath = Join-Path $root 'src-tauri/target/publisher-config.json'
    Set-Content -LiteralPath $configPath -Value $config -Encoding utf8NoBOM
    Invoke-ReleaseStep npm.cmd @('run','tauri','build','--','--ci','--config',$configPath)
    $installer = Get-ChildItem -LiteralPath 'src-tauri/target/release/bundle/nsis' -Filter '*-setup.exe' |
        Where-Object { $_.LastWriteTime -ge $started } | Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if (!$installer) { throw 'No new installer was produced' }
    & "$PSScriptRoot\verify-release.ps1" -Installer $installer.FullName -Executable 'src-tauri/target/release/docforge.exe' -PublisherThumbprint $PublisherThumbprint
} finally {
    Pop-Location
}
