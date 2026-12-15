# Standalone installer for refman (Windows x86_64).
# Usage:
#   irm https://github.com/LostDocument/refman/releases/latest/download/install.ps1 | iex
# Optional env vars:
#   $env:REFMAN_VERSION      Release tag (e.g. v0.2.0) or "latest" (default: latest)
#   $env:REFMAN_INSTALL_DIR  Destination directory (default: $env:LOCALAPPDATA\refman\bin)

$ErrorActionPreference = "Stop"

$Repo = "LostDocument/refman"
$Version = if ($env:REFMAN_VERSION) { $env:REFMAN_VERSION } else { "latest" }
$InstallDir = if ($env:REFMAN_INSTALL_DIR) {
    $env:REFMAN_INSTALL_DIR
} else {
    Join-Path $env:LOCALAPPDATA "refman\bin"
}

$Archive = "refman-x86_64-pc-windows-msvc.zip"
$BaseUrl = if ($Version -eq "latest") {
    "https://github.com/$Repo/releases/latest/download"
} else {
    "https://github.com/$Repo/releases/download/$Version"
}

$TmpDir = Join-Path ([System.IO.Path]::GetTempPath()) ("refman-install-" + [System.Guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $TmpDir -Force | Out-Null

try {
    $ArchivePath = Join-Path $TmpDir $Archive
    $SumsPath = Join-Path $TmpDir "SHA256SUMS.txt"

    Write-Host "Downloading $Archive ($Version)..."
    Invoke-WebRequest -Uri "$BaseUrl/$Archive" -OutFile $ArchivePath -UseBasicParsing
    Invoke-WebRequest -Uri "$BaseUrl/SHA256SUMS.txt" -OutFile $SumsPath -UseBasicParsing

    $ExpectedLine = Get-Content $SumsPath | Where-Object { $_ -match "\s+$([regex]::Escape($Archive))$" } | Select-Object -First 1
    if (-not $ExpectedLine) {
        throw "$Archive not found in SHA256SUMS.txt"
    }
    $ExpectedHash = ($ExpectedLine -split "\s+")[0].ToLowerInvariant()
    $ActualHash = (Get-FileHash -Path $ArchivePath -Algorithm SHA256).Hash.ToLowerInvariant()

    if ($ActualHash -ne $ExpectedHash) {
        throw "SHA-256 mismatch for $Archive (expected $ExpectedHash, got $ActualHash)"
    }

    New-Item -ItemType Directory -Path $InstallDir -Force | Out-Null
    Expand-Archive -Path $ArchivePath -DestinationPath $TmpDir -Force
    Copy-Item -Path (Join-Path $TmpDir "refman.exe") -Destination (Join-Path $InstallDir "refman.exe") -Force

    $UserPath = [Environment]::GetEnvironmentVariable("Path", "User")
    $PathEntries = if ($UserPath) { $UserPath -split ";" } else { @() }
    if ($PathEntries -notcontains $InstallDir) {
        $NewPath = if ($UserPath) { "$UserPath;$InstallDir" } else { $InstallDir }
        [Environment]::SetEnvironmentVariable("Path", $NewPath, "User")
        $env:Path = "$env:Path;$InstallDir"
        Write-Host "Added $InstallDir to your User PATH (restart your terminal if needed)."
    }

    $ExePath = Join-Path $InstallDir "refman.exe"
    Write-Host "Installed refman to $ExePath"
    & $ExePath --version
} finally {
    Remove-Item -Path $TmpDir -Recurse -Force -ErrorAction SilentlyContinue
}
