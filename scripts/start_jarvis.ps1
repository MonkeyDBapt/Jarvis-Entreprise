[CmdletBinding()]
param(
    [switch]$InstallHermes,
    [switch]$Update,
    [switch]$NoStart,
    [switch]$NoBrowser,
    [switch]$Console,
    [switch]$FreePort,
    [switch]$CheckPythonOnly,
    [switch]$ConfigureModel,
    [switch]$DiscoverOllama,
    [switch]$ValidateProviderLive
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$VenvPython = Join-Path $Root ".venv\Scripts\python.exe"
$HermesRunner = Join-Path $Root ".runtime\hermes-agent\run_agent.py"
$AppExe = Join-Path $Root "app\Valko.exe"
$DataDir = if ($env:JARVIS_DATA_DIR) { $env:JARVIS_DATA_DIR } else { ".data" }
$Url = "http://127.0.0.1:8080"

Set-Location $Root

function Test-SupportedPython {
    param(
        [Parameter(Mandatory = $true)][string]$Executable,
        [string[]]$PrefixArgs = @()
    )
    try {
        $Arguments = @()
        $Arguments += $PrefixArgs
        $Arguments += @(
            "-c",
            "import sys; raise SystemExit(0 if (3, 10) <= sys.version_info[:2] < (3, 15) else 1)"
        )
        & $Executable @Arguments 2>$null
        return ($LASTEXITCODE -eq 0)
    }
    catch {
        return $false
    }
}

function Resolve-SupportedPython {
    $Launcher = Get-Command py -ErrorAction SilentlyContinue
    if ($Launcher) {
        foreach ($Version in @("3.14", "3.13", "3.12", "3.11", "3.10")) {
            $PrefixArgs = @("-$Version")
            if (Test-SupportedPython -Executable $Launcher.Source -PrefixArgs $PrefixArgs) {
                return @{
                    Executable = $Launcher.Source
                    PrefixArgs = $PrefixArgs
                    Version = $Version
                }
            }
        }
    }

    $Python = Get-Command python -ErrorAction SilentlyContinue
    if ($Python -and (Test-SupportedPython -Executable $Python.Source)) {
        $Version = & $Python.Source -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')" 2>$null
        return @{
            Executable = $Python.Source
            PrefixArgs = @()
            Version = [string]$Version
        }
    }
    return $null
}

# Returns $true when this version already answers. An older Valko is stopped to free the port.
function Clear-Port {
    $ExistingListener = Get-NetTCPConnection -LocalPort 8080 -State Listen -ErrorAction SilentlyContinue
    if (-not $ExistingListener) { return $false }
    $Health = $null
    try { $Health = Invoke-RestMethod -Uri "$Url/health" -TimeoutSec 2 } catch { }
    if (-not $Health -or $Health.status -ne "ok" -or $Health.interface -ne "api") {
        throw "Le port 8080 est déjà utilisé, mais le service ne répond pas comme Valko. Ferme le service concerné ou configure un autre port."
    }

    $InstalledVersion = & $VenvPython -c "import jarvis; print(jarvis.__version__)"
    # Several old servers can share the port on Windows, so one answer is not enough.
    $Owners = @($ExistingListener | Select-Object -ExpandProperty OwningProcess -Unique)
    if ($Health.version -eq $InstalledVersion -and $Owners.Count -eq 1) { return $true }

    Write-Host "Un ancien serveur Valko est encore ouvert. Arrêt avant de démarrer la version $InstalledVersion..."
    foreach ($Owner in $Owners) {
        $OldProcess = Get-Process -Id $Owner -ErrorAction SilentlyContinue
        if (-not $OldProcess) { continue }
        if ($OldProcess.ProcessName -notmatch "^(python|jarvis)") {
            throw "Le port 8080 est aussi utilisé par $($OldProcess.ProcessName). Ferme ce programme puis relance."
        }
        Stop-Process -Id $Owner -Force
    }
    for ($Attempt = 0; $Attempt -lt 20; $Attempt++) {
        if (-not (Get-NetTCPConnection -LocalPort 8080 -State Listen -ErrorAction SilentlyContinue)) { break }
        Start-Sleep -Milliseconds 500
    }
    return $false
}

function Stop-App {
    # Waits for the end: a new window gives way to the one that is still open.
    foreach ($Window in @(Get-Process -Name Valko -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $AppExe })) {
        Stop-Process -Id $Window.Id -Force -ErrorAction SilentlyContinue
        Wait-Process -Id $Window.Id -Timeout 10 -ErrorAction SilentlyContinue
    }
}

# Called by Valko.exe before it starts the server.
if ($FreePort) {
    $null = Clear-Port
    return
}

if ($CheckPythonOnly) {
    if (Test-Path $VenvPython) {
        if (-not (Test-SupportedPython -Executable $VenvPython)) {
            throw "La version Python existante dans .venv n'est pas prise en charge (3.10 à 3.14)."
        }
        $CheckVersion = & $VenvPython -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')" 2>$null
        if ($LASTEXITCODE -ne 0) { throw "Impossible de déterminer la version Python de .venv." }
        Write-Host "Prévalidation Python OK : .venv utilise Python $CheckVersion."
        return
    }

    $Python = Resolve-SupportedPython
    if (-not $Python) {
        throw "Python 3.10 à 3.14 introuvable. Installe une version prise en charge ; aucun environnement n'a été créé."
    }
    Write-Host "Prévalidation Python OK : version $($Python.Version) disponible via $($Python.Executable)."
    return
}

if (-not (Test-Path $VenvPython)) {
    $Python = Resolve-SupportedPython
    if (-not $Python) {
        throw @"
Python 3.10 à 3.14 est requis pour Valko.
Installe une version prise en charge, puis relance scripts\start_jarvis.ps1.
Si plusieurs versions sont installées, le lanceur 'py' sera utilisé pour choisir une version compatible.
Aucun Python ni modèle n'a été téléchargé automatiquement.
"@
    }
    Write-Host "Création de l'environnement Python local avec Python $($Python.Version)..."
    $VenvArgs = @()
    $VenvArgs += $Python.PrefixArgs
    $VenvArgs += @("-m", "venv", (Join-Path $Root ".venv"))
    & $Python.Executable @VenvArgs
    if ($LASTEXITCODE -ne 0) { throw "Impossible de créer .venv avec Python $($Python.Version)." }

    Write-Host "Installation de Valko..."
    & $VenvPython -m pip install --upgrade pip
    if ($LASTEXITCODE -ne 0) { throw "La mise à jour de pip a échoué." }
    & $VenvPython -m pip install -e $Root
    if ($LASTEXITCODE -ne 0) { throw "L'installation de Valko a échoué." }
}

if (-not (Test-Path $VenvPython)) {
    throw "L'environnement .venv ne contient pas python.exe. Vérifie l'installation avant de relancer."
}
if (-not (Test-SupportedPython -Executable $VenvPython)) {
    throw "La version Python existante dans .venv n'est pas prise en charge (3.10 à 3.14). L'environnement n'a pas été supprimé ; sauvegarde-le puis recrée-le avec une version compatible."
}
$VenvVersion = & $VenvPython -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')" 2>$null
if ($LASTEXITCODE -ne 0) { throw "Impossible de déterminer la version Python de .venv." }
Write-Host "Python Valko : $VenvVersion"

# Windows PowerShell 5.1 turns redirected native stderr into a terminating error.
$PackageReady = $false
try {
    & $VenvPython -c "import jarvis, agent_framework" 2>$null
    $PackageReady = ($LASTEXITCODE -eq 0)
}
catch {
    $PackageReady = $false
}
if ($Update -or -not $PackageReady) {
    Write-Host "Installation ou réparation du paquet Valko..."
    & $VenvPython -m pip install -e $Root
    if ($LASTEXITCODE -ne 0) { throw "L'installation de Valko a échoué." }
}

if ($Update -or -not (Test-Path $HermesRunner)) {
    if (-not ($InstallHermes -or $Update)) {
        throw @"
Le runtime Hermes n'est pas installé.
Si Git, uv et Bash sont disponibles, lance :
  .\scripts\start_jarvis.ps1 -InstallHermes
Cette option télécharge et installe Hermes dans .runtime.
"@
    }

    if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
        throw "Git est requis pour installer Hermes."
    }
    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
        throw "uv est requis pour installer Hermes. Installe uv, puis relance cette commande."
    }
    # Prefer Git Bash: a bare "bash" on Windows is often the WSL launcher.
    $BashPath = $null
    $GitRoot = Split-Path -Parent (Split-Path -Parent (Get-Command git).Source)
    foreach ($Candidate in @(
        (Join-Path $GitRoot "bin\bash.exe"),
        (Join-Path $env:ProgramFiles "Git\bin\bash.exe")
    )) {
        if (Test-Path $Candidate) { $BashPath = $Candidate; break }
    }
    if (-not $BashPath) {
        $Bash = Get-Command bash -ErrorAction SilentlyContinue
        if ($Bash) { $BashPath = $Bash.Source }
    }
    if (-not $BashPath) {
        throw "Bash est requis pour scripts/setup_hermes.sh. Installe Git for Windows avec Git Bash, puis relance."
    }
    & $BashPath "scripts/setup_hermes.sh"
    if ($LASTEXITCODE -ne 0) { throw "L'installation Hermes a échoué. Consulte les messages ci-dessus." }
}

# Valko works without it: the browser voice is used when this fails.
if ($Update) {
    & $VenvPython -m jarvis.voice.install
    if ($LASTEXITCODE -ne 0) {
        Write-Warning "Valko utilisera la voix du navigateur. Relance la commande d'installation pour réessayer."
    }
}

# Valko works without it: the browser is used when this fails.
if ($Update -or -not (Test-Path $AppExe)) {
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "build_app.ps1")
    if ($LASTEXITCODE -ne 0) {
        Write-Warning "L'application Valko.exe n'a pas pu être préparée. Valko s'ouvrira comme avant. Relance la commande d'installation pour réessayer."
    }
}

if ($ConfigureModel) {
    Write-Host "Configuration guidée du registre local de modèles (aucune clé API ne sera enregistrée)..."
    & $VenvPython -m jarvis.intelligence.config_cli configure
    if ($LASTEXITCODE -ne 0) {
        throw "La configuration guidée du modèle a échoué. Corrige les informations saisies puis relance."
    }
    & $VenvPython -m jarvis.intelligence.config_cli validate
    if ($LASTEXITCODE -ne 0) { throw "Le registre de modèles est invalide." }
}

if ($DiscoverOllama) {
    Write-Host "Découverte explicite des modèles Ollama déjà installés (aucun téléchargement de modèle)..."
    & $VenvPython -m jarvis.intelligence.config_cli discover-ollama
    if ($LASTEXITCODE -ne 0) {
        throw "La découverte Ollama a échoué. Vérifie qu'Ollama est démarré et accessible sur son endpoint configuré."
    }
    & $VenvPython -m jarvis.intelligence.config_cli validate
    if ($LASTEXITCODE -ne 0) { throw "Le registre de modèles est invalide après découverte Ollama." }
}

if ($ValidateProviderLive) {
    Write-Host "Validation réelle du fournisseur configuré. Cette opération peut contacter un service distant et consommer du quota..."
    & $VenvPython -m jarvis.doctor --live
    if ($LASTEXITCODE -ne 0) {
        throw "La validation réelle du fournisseur a échoué. Consulte les diagnostics puis relance après correction."
    }
}

Write-Host "Vérification de l'installation locale..."
& $VenvPython -m jarvis.doctor
if ($LASTEXITCODE -ne 0) {
    throw "Valko n'est pas prêt. Corrige les points signalés par jarvis-doctor avant de relancer."
}

if ($NoStart) {
    Write-Host "Valko est installé et à jour. Il n'a pas été démarré."
    return
}

$env:JARVIS_HOST = "127.0.0.1"
$env:JARVIS_PORT = "8080"

$Running = Clear-Port

if (-not $Console -and (Test-Path $AppExe)) {
    # A window left from before the update would keep the old program open.
    if (-not $Running) { Stop-App }
    # The update that led here is over: Valko.exe waits for as long as one is running.
    $StatusFile = Join-Path $DataDir "update-status.json"
    if ((Test-Path $StatusFile) -and (Get-Content $StatusFile -Raw) -match '"running"') { Remove-Item $StatusFile -Force }
    Write-Host "Ouverture de Valko..."
    Start-Process -FilePath $AppExe -WorkingDirectory (Split-Path -Parent $AppExe)
    for ($Attempt = 0; $Attempt -lt 120; $Attempt++) {
        try {
            $null = Invoke-RestMethod -Uri "$Url/health" -TimeoutSec 2
            Write-Host "Valko est ouvert. La prochaine fois, utilise l'icône Valko du bureau ou du menu Démarrer."
            return
        }
        catch { Start-Sleep -Seconds 1 }
    }
    Stop-App
    throw "Valko n'a pas démarré. Le fichier $(Join-Path $DataDir 'valko.log') donne la raison."
}

if ($Running) {
    Write-Host "Valko est déjà actif sur $Url."
    if (-not $NoBrowser) { Start-Process $Url }
    return
}

Write-Host "Démarrage de Valko sur $Url..."
$ServerProcess = Start-Process -FilePath $VenvPython -ArgumentList @(
    "-m", "jarvis.interfaces.web", "--host", "127.0.0.1", "--port", "8080"
) -PassThru -NoNewWindow

try {
    $Ready = $false
    for ($Attempt = 0; $Attempt -lt 60; $Attempt++) {
        if ($ServerProcess.HasExited) {
            throw "Le serveur Valko s'est arrêté avant de devenir prêt. Consulte les erreurs affichées dans cette fenêtre."
        }
        try {
            $null = Invoke-RestMethod -Uri "$Url/health" -TimeoutSec 2
            $Ready = $true
            break
        }
        catch {
            Start-Sleep -Seconds 1
        }
    }

    if (-not $Ready) {
        throw "Valko n'a pas répondu à /health après 60 secondes. Vérifie les erreurs du serveur avant de réessayer."
    }

    Write-Host "Valko est prêt : $Url"
    if (-not $NoBrowser) { Start-Process $Url }
    Write-Host "Laisse cette fenêtre ouverte. Ctrl+C arrête le serveur."
    $ServerProcess.WaitForExit()
}
finally {
    if ($ServerProcess -and -not $ServerProcess.HasExited) {
        Stop-Process -Id $ServerProcess.Id -Force -ErrorAction SilentlyContinue
    }
}
