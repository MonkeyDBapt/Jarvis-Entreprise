[CmdletBinding()]
param(
    [switch]$InstallHermes
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$VenvPython = Join-Path $Root ".venv\Scripts\python.exe"
$HermesRunner = Join-Path $Root ".runtime\hermes-agent\run_agent.py"
$Url = "http://127.0.0.1:8080"

Set-Location $Root

if (-not (Test-Path $VenvPython)) {
    if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
        throw "Python 3.10–3.14 est requis. Installe Python, puis relance scripts\start_jarvis.ps1."
    }
    Write-Host "Création de l'environnement Python local..."
    python -m venv (Join-Path $Root ".venv")
    if ($LASTEXITCODE -ne 0) { throw "Impossible de créer .venv." }

    Write-Host "Installation de JARVIS Enterprise..."
    & $VenvPython -m pip install --upgrade pip
    if ($LASTEXITCODE -ne 0) { throw "La mise à jour de pip a échoué." }
    & $VenvPython -m pip install -e $Root
    if ($LASTEXITCODE -ne 0) { throw "L'installation de JARVIS Enterprise a échoué." }
}

& $VenvPython -c "import jarvis, agent_framework" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Installation ou réparation du paquet JARVIS Enterprise..."
    & $VenvPython -m pip install -e $Root
    if ($LASTEXITCODE -ne 0) { throw "L'installation de JARVIS Enterprise a échoué." }
}

if (-not (Test-Path $HermesRunner)) {
    if (-not $InstallHermes) {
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
    $Bash = Get-Command bash -ErrorAction SilentlyContinue
    if (-not $Bash) {
        throw "Bash est requis pour scripts/setup_hermes.sh. Installe Git for Windows avec Git Bash, puis relance."
    }
    & $Bash.Source (Join-Path $Root "scripts\setup_hermes.sh")
    if ($LASTEXITCODE -ne 0) { throw "L'installation Hermes a échoué. Consulte les messages ci-dessus." }
}

Write-Host "Vérification de l'installation locale..."
& $VenvPython -m jarvis.doctor
if ($LASTEXITCODE -ne 0) {
    throw "JARVIS n'est pas prêt. Corrige les points signalés par jarvis-doctor avant de relancer."
}

$env:JARVIS_HOST = "127.0.0.1"
$env:JARVIS_PORT = "8080"
Start-Process $Url
Write-Host "JARVIS Enterprise démarre sur $Url"
Write-Host "Laisse cette fenêtre ouverte. Ctrl+C arrête le serveur."
& $VenvPython -m jarvis.interfaces.web --host 127.0.0.1 --port 8080
