[CmdletBinding()]
param(
    [ValidateSet("check","build","test")] [string] $Mode = "check",
    [string] $OutputDirectory,
    [string] $Scratch = [IO.Path]::GetTempPath()
)
$ErrorActionPreference = "Stop"
if ($Mode -eq "build" -and !$OutputDirectory) { throw "Specify -OutputDirectory to preserve the binary." }
$root = (Resolve-Path -LiteralPath $Scratch).ProviderPath
$target = Join-Path $root ("docforge-cargo-" + [guid]::NewGuid().ToString("N"))
$manifest = (Resolve-Path (Join-Path $PSScriptRoot "../src-tauri/Cargo.toml")).ProviderPath
$oldIncremental = $env:CARGO_INCREMENTAL
$oldDebug = $env:CARGO_PROFILE_DEV_DEBUG
$oldTarget = $env:CARGO_TARGET_DIR
$env:CARGO_TARGET_DIR = $target
$env:CARGO_INCREMENTAL = "0"
$env:CARGO_PROFILE_DEV_DEBUG = "line-tables-only"
try {
    $cargoArgs = @($Mode, "--locked", "--manifest-path", $manifest, "--target-dir", $target, "-j", "1")
    if ($Mode -eq "build") { $cargoArgs += @("--release","--features","tauri/custom-protocol") }
    if ($Mode -eq "test") { $cargoArgs += "--lib" }
    & cargo @cargoArgs
    if ($LASTEXITCODE) { throw "Cargo $Mode failed." }
    if ($Mode -eq "build") {
        $dir = New-Item -ItemType Directory -Force -Path $OutputDirectory
        $binary = Join-Path $dir.FullName "docforge.exe"
        if (Test-Path -LiteralPath $binary) { throw "Output already exists. Choose an empty destination." }
        Copy-Item -LiteralPath (Join-Path $target "release/docforge.exe") -Destination $binary
    }
} finally {
    $env:CARGO_INCREMENTAL = $oldIncremental
    $env:CARGO_PROFILE_DEV_DEBUG = $oldDebug
    $env:CARGO_TARGET_DIR = $oldTarget
    if (Test-Path -LiteralPath $target) {
        $item = Get-Item -LiteralPath $target
        if ($item.FullName -ne $target -or $item.LinkType -or $item.Parent.FullName -ne [IO.Path]::GetDirectoryName($target)) {
            throw "Unexpected temporary directory. Refusing cleanup of $target"
        }
        cargo clean --manifest-path $manifest --target-dir $target
        if ($LASTEXITCODE -or (Test-Path -LiteralPath $target)) { throw "Verify cleanup at $target" }
    }
}
