# Installe JARVIS Enterprise, ou met à jour la copie présente, puis le démarre :
#   irm https://raw.githubusercontent.com/MonkeyDBapt/Jarvis-Entreprise/main/scripts/install.ps1 | iex
#
# Dossier choisi : $env:JARVIS_DIR, sinon le dossier courant s'il contient JARVIS,
# sinon la copie déjà installée, sinon un nouveau dossier Jarvis-Entreprise.
# $env:JARVIS_NO_START = "1" installe sans démarrer.
#
# Ce fichier n'a pas de BOM : "irm | iex" le garderait et la première ligne échouerait.
& {
    $ErrorActionPreference = "Stop"
    $Repository = "https://github.com/MonkeyDBapt/Jarvis-Entreprise.git"

    function Write-Step([string]$Text) { Write-Host ""; Write-Host "== $Text" -ForegroundColor Cyan }

    function Test-JarvisFolder([string]$Path) {
        return (Test-Path -LiteralPath (Join-Path $Path "scripts\start_jarvis.ps1")) -and
            (Test-Path -LiteralPath (Join-Path $Path "src\jarvis"))
    }

    # A program installed a moment ago is not in the PATH of this window yet.
    function Update-SessionPath {
        $Known = $env:Path -split ";"
        foreach ($Scope in "Machine", "User") {
            foreach ($Entry in ([Environment]::GetEnvironmentVariable("Path", $Scope) -split ";")) {
                if ($Entry -and $Known -notcontains $Entry) { $env:Path += ";$Entry"; $Known += $Entry }
            }
        }
    }

    function Install-Program([string]$Name, [string]$Id) {
        if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
            throw "$Name est requis et winget est absent de ce PC. Installe $Name, puis relance la commande."
        }
        Write-Host "Installation de $Name..."
        winget install --id $Id --exact --source winget --silent --accept-package-agreements --accept-source-agreements
        Update-SessionPath
    }

    function Test-Python {
        foreach ($Version in "3.14", "3.13", "3.12", "3.11", "3.10") {
            if (Get-Command py -ErrorAction SilentlyContinue) {
                try { & py "-$Version" -c "pass" 2>$null; if ($LASTEXITCODE -eq 0) { return $true } } catch { }
            }
        }
        # Without Python, "python" may be a Windows alias that only opens the Store.
        try {
            & python -c "import sys; sys.exit(not (3, 10) <= sys.version_info[:2] < (3, 15))" 2>$null
            return ($LASTEXITCODE -eq 0)
        }
        catch { return $false }
    }

    function Find-Jarvis {
        if ($env:JARVIS_DIR) { return $env:JARVIS_DIR }
        $Current = (Get-Location).ProviderPath
        if (Test-JarvisFolder $Current) { return $Current }
        $Found = @(
            foreach ($Parent in "C:\Dev", $HOME, (Join-Path $HOME "Documents"), (Join-Path $HOME "Desktop")) {
                Get-ChildItem -LiteralPath $Parent -Directory -Filter "Jarvis-Entreprise*" -ErrorAction SilentlyContinue |
                    Where-Object { Test-JarvisFolder $_.FullName } | ForEach-Object { $_.FullName }
            }
        )
        if ($Found.Count -gt 1) {
            throw "Plusieurs copies de JARVIS existent :`n  $($Found -join "`n  ")`nOuvre PowerShell dans celle à mettre à jour (cd 'dossier'), puis relance la commande."
        }
        if ($Found.Count -eq 1) { return $Found[0] }
        return (Join-Path $HOME "Jarvis-Entreprise")
    }

    $Folder = Find-Jarvis

    Write-Step "Programmes nécessaires"
    if (-not (Get-Command git -ErrorAction SilentlyContinue)) { Install-Program "Git" "Git.Git" }
    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) { Install-Program "uv" "astral-sh.uv" }
    if (-not (Test-Path -LiteralPath (Join-Path $Folder ".venv\Scripts\python.exe")) -and -not (Test-Python)) {
        Install-Program "Python" "Python.Python.3.13"
    }
    foreach ($Program in "git", "uv") {
        if (-not (Get-Command $Program -ErrorAction SilentlyContinue)) {
            throw "$Program n'est pas utilisable. Ferme cette fenêtre, ouvre un nouveau PowerShell, puis relance la commande."
        }
    }
    Write-Host "Git, uv et Python sont prêts."

    if (Test-JarvisFolder $Folder) {
        Write-Step "Mise à jour de JARVIS dans $Folder"
        if (-not (Test-Path -LiteralPath (Join-Path $Folder ".git"))) {
            throw "Cette copie vient d'un fichier ZIP et ne peut pas être mise à jour. Renomme le dossier, puis relance la commande."
        }
        $Branch = git -C $Folder branch --show-current
        if ($Branch -ne "main") {
            throw "Ce dossier est sur la branche '$Branch', pas sur main. Rien n'a été modifié. Reviens sur main (git switch main), puis relance la commande."
        }
        # Never rewrites local work: Git refuses the update when it would be lost.
        git -C $Folder pull --ff-only origin main
        if ($LASTEXITCODE -ne 0) {
            throw "La mise à jour a été refusée par Git (voir le message ci-dessus). Les fichiers modifiés sur ce PC ont été gardés."
        }
    }
    else {
        Write-Step "Téléchargement de JARVIS dans $Folder"
        git clone $Repository $Folder
        if ($LASTEXITCODE -ne 0) { throw "Le téléchargement de JARVIS a échoué." }
    }

    # A script file can be blocked by the execution policy: this applies to this run only.
    $Arguments = @("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", (Join-Path $Folder "scripts\start_jarvis.ps1"), "-Update")
    if ($env:JARVIS_NO_START -eq "1") { $Arguments += "-NoStart" }
    powershell.exe @Arguments
    if ($LASTEXITCODE -ne 0) { throw "JARVIS n'a pas pu être installé ou démarré. Consulte le message ci-dessus." }
}
