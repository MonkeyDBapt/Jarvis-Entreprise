# Lancé par le bouton « Installer et redémarrer » de Valko, dans sa propre fenêtre.
#
# Le serveur ouvert n'est arrêté qu'une fois la nouvelle version téléchargée. Si elle ne
# s'installe pas ou ne démarre pas, la version précédente est remise en place et relancée.
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][int]$ServerPid,
    [Parameter(Mandatory = $true)][string]$StatusFile
)

$ErrorActionPreference = "Stop"
$Repository = "https://github.com/MonkeyDBapt/Jarvis-Entreprise.git"
$Root = Split-Path -Parent $PSScriptRoot
$Launcher = Join-Path $PSScriptRoot "start_jarvis.ps1"
$Host.UI.RawUI.WindowTitle = "Valko"

function Write-Step([string]$Text) { Write-Host ""; Write-Host "== $Text" -ForegroundColor Cyan }

# Read by jarvis.runtime.updates, which turns the reason into a sentence.
function Write-Status([string]$State, [string]$Reason) {
    [IO.File]::WriteAllText($StatusFile, "{`"state`": `"$State`", `"reason`": `"$Reason`"}")
}

# Sets $LASTEXITCODE. A separate process, so that a "throw" in the launcher does not end this script.
function Invoke-Launcher([string[]]$Options) {
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File $Launcher @Options
}

function Wait-Reader {
    if ([Environment]::UserInteractive) { Read-Host "Appuie sur Entrée pour fermer cette fenêtre" | Out-Null }
}

function Restore-Previous([string]$Reason) {
    Write-Step "Échec : retour à la version précédente"
    Write-Status "failed" $Reason
    # "--keep" refuses to touch files modified on this PC.
    git -C $Root reset --keep $Previous
    if ($LASTEXITCODE -ne 0) { Write-Warning "Git n'a pas pu remettre les fichiers précédents." }
    Invoke-Launcher @("-Update", "-NoStart")
    Invoke-Launcher @("-NoBrowser")
    if ($LASTEXITCODE -ne 0) {
        Write-Warning "Valko n'a pas redémarré. Relance la commande d'installation dans PowerShell."
        Wait-Reader
    }
}

try {
    Write-Step "Téléchargement de la nouvelle version de Valko"
    Write-Host "Laisse cette fenêtre ouverte : Valko redémarrera ici."
    $Previous = git -C $Root rev-parse HEAD
    if ($LASTEXITCODE -ne 0) { throw "Git ne peut pas lire le dossier de Valko." }
    # Never rewrites local work: Git refuses the update when it would be lost.
    git -C $Root pull --ff-only $Repository main
    if ($LASTEXITCODE -ne 0) { throw "Git a refusé la mise à jour." }
}
catch {
    # The server was not stopped: Valko is still open with its current version.
    Write-Status "failed" "download"
    Write-Warning "$_ Rien n'a changé et Valko reste ouvert."
    Wait-Reader
    exit 1
}

Write-Step "Installation"
# Windows locks the files of a running program: they could not be replaced.
Stop-Process -Id $ServerPid -Force -ErrorAction SilentlyContinue
Wait-Process -Id $ServerPid -Timeout 20 -ErrorAction SilentlyContinue
Invoke-Launcher @("-Update", "-NoStart")
if ($LASTEXITCODE -ne 0) {
    Restore-Previous "install"
    return
}

Write-Step "Redémarrage"
# Returns only when Valko is closed, or when it could not start.
Invoke-Launcher @("-NoBrowser")
if ($LASTEXITCODE -ne 0) { Restore-Previous "start" }
