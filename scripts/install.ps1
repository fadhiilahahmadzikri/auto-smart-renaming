# scripts/install.ps1 — One-line PowerShell installer for Auto Smart Renaming
# Usage (PowerShell):
#   irm https://raw.githubusercontent.com/fadhiilahahmadzikri/auto-smart-renaming/main/scripts/install.ps1 | iex

function Install-AutoSmartRenaming {
    [CmdletBinding()]
    param(
        [string]$Version = "latest",
        [switch]$AllUsers
    )

    $ErrorActionPreference = "Stop"

    # Ensure TLS 1.2+ on Windows PowerShell 5.1 before querying GitHub.
    try {
        [Net.ServicePointManager]::SecurityProtocol = (
            [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
        )
    } catch {
        Write-Verbose "Using system default TLS protocol settings."
    }

    $RepoOwner = "fadhiilahahmadzikri"
    $RepoName = "auto-smart-renaming"
    $InstallerPrefix = "AutoSmartRenaming-Setup-"
    $UserAgent = "AutoSmartRenaming-PowerShellInstaller"

    function Assert-TrustedGitHubUrl {
        param([Parameter(Mandatory)][string]$Url)
        $uri = [uri]$Url
        $hostName = $uri.Host.ToLowerInvariant()
        $trusted = (
            $hostName -eq "api.github.com" -or
            $hostName -eq "github.com" -or
            $hostName.EndsWith(".githubusercontent.com")
        )
        if ($uri.Scheme -ne "https" -or -not $trusted) {
            throw "Rejected untrusted download URL: $Url"
        }
    }

    $apiUrl = if ($Version -eq "latest") {
        "https://api.github.com/repos/$RepoOwner/$RepoName/releases/latest"
    } else {
        $cleanTag = "v" + ($Version -replace "^[vV]+", "")
        "https://api.github.com/repos/$RepoOwner/$RepoName/releases/tags/$cleanTag"
    }

    Assert-TrustedGitHubUrl -Url $apiUrl
    Write-Host "Checking GitHub release ($Version)..."

    $release = Invoke-RestMethod -Uri $apiUrl -Headers @{
        Accept = "application/vnd.github+json"
        "User-Agent" = $UserAgent
    }

    $exeAsset = $release.assets | Where-Object {
        $_.name -match "^$([regex]::Escape($InstallerPrefix))\d+\.\d+\.\d+\.exe$"
    } | Select-Object -First 1

    if (-not $exeAsset) {
        throw "Could not find Windows setup executable asset in release $($release.tag_name)."
    }

    $shaAsset = $release.assets | Where-Object {
        $_.name -eq "$($exeAsset.name).sha256"
    } | Select-Object -First 1

    if (-not $shaAsset) {
        throw "Could not find SHA-256 checksum sidecar ($($exeAsset.name).sha256) in release $($release.tag_name)."
    }

    Assert-TrustedGitHubUrl -Url $exeAsset.browser_download_url
    Assert-TrustedGitHubUrl -Url $shaAsset.browser_download_url

    $workDir = Join-Path ([System.IO.Path]::GetTempPath()) ("asr-install-" + [guid]::NewGuid().ToString("N").Substring(0, 8))
    New-Item -ItemType Directory -Path $workDir -Force | Out-Null

    try {
        $exePath = Join-Path $workDir $exeAsset.name
        $shaPath = Join-Path $workDir $shaAsset.name

        Write-Host "Downloading $($exeAsset.name)..."
        Invoke-WebRequest -Uri $exeAsset.browser_download_url -OutFile $exePath -Headers @{ "User-Agent" = $UserAgent } -UseBasicParsing
        Invoke-WebRequest -Uri $shaAsset.browser_download_url -OutFile $shaPath -Headers @{ "User-Agent" = $UserAgent } -UseBasicParsing

        $checksumRaw = Get-Content -LiteralPath $shaPath -Raw -Encoding UTF8
        $hashMatch = [regex]::Match($checksumRaw, "(?im)^([0-9a-f]{64})\b")
        if (-not $hashMatch.Success) {
            throw "Checksum file $($shaAsset.name) does not contain a valid SHA-256 digest."
        }

        $expectedHash = $hashMatch.Groups[1].Value.ToLowerInvariant()
        $actualHash = (Get-FileHash -LiteralPath $exePath -Algorithm SHA256).Hash.ToLowerInvariant()
        if ($actualHash -ne $expectedHash) {
            throw "SHA-256 verification failed for $($exeAsset.name). Expected $expectedHash, got $actualHash."
        }
        Write-Host "Verified SHA-256: $actualHash"

        $installArgs = @(
            "/VERYSILENT",
            "/SUPPRESSMSGBOXES",
            "/NORESTART",
            "/TASKS=shellmenu,sendto"
        )
        if ($AllUsers) {
            $installArgs += "/ALLUSERS"
        } else {
            $installArgs += "/CURRENTUSER"
        }

        Write-Host "Installing Auto Smart Renaming ($($release.tag_name))..."
        $proc = Start-Process -FilePath $exePath -ArgumentList $installArgs -Wait -PassThru
        if ($proc.ExitCode -ne 0) {
            throw "Setup exited with code $($proc.ExitCode)."
        }

        $installDir = if ($AllUsers) {
            Join-Path $env:ProgramFiles "Auto Smart Renaming"
        } else {
            Join-Path $env:LOCALAPPDATA "Programs\Auto Smart Renaming"
        }

        $installedExe = Join-Path $installDir "asr.exe"
        if (-not (Test-Path -LiteralPath $installedExe)) {
            throw "Installation finished, but executable was not found at '$installedExe'."
        }

        $selfTest = Start-Process -FilePath $installedExe -ArgumentList "--self-test" -Wait -PassThru
        if ($selfTest.ExitCode -ne 0) {
            throw "Installed self-test failed with exit code $($selfTest.ExitCode)."
        }

        Write-Host "Installed Auto Smart Renaming $($release.tag_name) at '$installDir'."
        Write-Host "Explorer context menu (classic) and Send To shortcut are ready."
    }
    finally {
        Remove-Item -LiteralPath $workDir -Recurse -Force -ErrorAction SilentlyContinue
    }
}

Install-AutoSmartRenaming
