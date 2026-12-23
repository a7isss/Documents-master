param(
    [Parameter(Mandatory)][string]$Installer,
    [Parameter(Mandatory)][string]$Executable,
    [Parameter(Mandatory)][string]$PublisherThumbprint
)
$ErrorActionPreference = "Stop"
foreach ($file in @($Installer, $Executable)) {
    $signature = Get-AuthenticodeSignature -LiteralPath $file
    if ($signature.Status -ne "Valid" -or $signature.SignerCertificate.Thumbprint -ne $PublisherThumbprint) {
        throw "Publisher verification failed for $file"
    }
    Get-FileHash -Algorithm SHA256 -LiteralPath $file
}
