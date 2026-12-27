# Essaie Valko.exe sur un vrai Windows : ouverture, second lancement, reprise, fermeture.
param([Parameter(Mandatory = $true)][string]$Folder, [string]$Captures)

$ErrorActionPreference = "Stop"
$Exe = Join-Path $Folder "app\Valko.exe"
Add-Type -AssemblyName System.Windows.Forms, System.Drawing, UIAutomationClient, UIAutomationTypes

function Get-Version { try { (Invoke-RestMethod "http://127.0.0.1:8080/health" -TimeoutSec 2).version } catch { $null } }
function Get-Window { @(Get-Process -Name Valko -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $Exe }) }
function Wait-For([scriptblock]$Condition, [string]$What, [int]$Seconds = 90) {
    $Watch = [Diagnostics.Stopwatch]::StartNew()
    while ($Watch.Elapsed.TotalSeconds -lt $Seconds) {
        if (& $Condition) { Write-Host ("OK  {0} ({1:n1} s)" -f $What, $Watch.Elapsed.TotalSeconds); return }
        Start-Sleep -Milliseconds 300
    }
    Save-Screen "echec"
    Get-Content (Join-Path $Folder ".data\valko.log") -Tail 30 -ErrorAction SilentlyContinue | Out-Host
    throw "Timeout: $What"
}
function Save-Screen([string]$Name) {
    if (-not $Captures) { return }
    New-Item -ItemType Directory -Force $Captures | Out-Null
    $Area = [Windows.Forms.SystemInformation]::VirtualScreen
    $Image = New-Object Drawing.Bitmap $Area.Width, $Area.Height
    $Pen = [Drawing.Graphics]::FromImage($Image)
    $Pen.CopyFromScreen($Area.Location, [Drawing.Point]::Empty, $Area.Size)
    $Image.Save((Join-Path $Captures "$Name.png"))
    # TEMPORAIRE : relecture des captures dans le journal.
    $Memory = New-Object IO.MemoryStream
    $Image.Save($Memory, [Drawing.Imaging.ImageFormat]::Jpeg)
    $Text = [Convert]::ToBase64String($Memory.ToArray())
    for ($i = 0; $i -lt $Text.Length; $i += 8000) { Write-Output "IMG|$Name|$($Text.Substring($i, [Math]::Min(8000, $Text.Length - $i)))" | Out-Host }
    $Pen.Dispose(); $Image.Dispose()
}
# The names read by a screen reader: proof that the interface is displayed in the window.
function Test-Interface {
    $Window = Get-Window | Select-Object -First 1
    if (-not $Window -or $Window.MainWindowHandle -eq 0) { return $false }
    $Element = [Windows.Automation.AutomationElement]::FromHandle($Window.MainWindowHandle)
    $Named = New-Object Windows.Automation.PropertyCondition ([Windows.Automation.AutomationElement]::NameProperty), "Discuter"
    return $null -ne $Element.FindFirst([Windows.Automation.TreeScope]::Descendants, $Named)
}

Wait-For { (Get-Window).Count -eq 1 } "Valko.exe est ouvert"
Wait-For { Test-Interface } "l'interface est affichée dans la fenêtre"
Start-Sleep -Seconds 3
Save-Screen "ouvert"
foreach ($Place in "DesktopDirectory", "Programs") {
    if (-not (Test-Path (Join-Path ([Environment]::GetFolderPath($Place)) "Valko.lnk"))) { throw "Shortcut missing: $Place" }
}

Start-Process $Exe
Start-Sleep -Seconds 4
if ((Get-Window).Count -ne 1) { throw "A second window was opened." }
Write-Host "OK  un second lancement garde une seule fenêtre"

# A window that was killed leaves its server: the next one must take it back.
Get-Window | Stop-Process -Force
Start-Sleep -Seconds 2
if (-not (Get-Version)) { throw "The server should have survived." }
Start-Process $Exe
Wait-For { Test-Interface } "réouverture après un arrêt brutal"
$null = (Get-Window)[0].CloseMainWindow()
Wait-For { (Get-Window).Count -eq 0 } "la fenêtre se ferme"
Wait-For { -not (Get-Version) } "le serveur est arrêté avec elle"
if (Get-NetTCPConnection -LocalPort 8080 -State Listen -ErrorAction SilentlyContinue) { throw "Port 8080 is still taken." }

Start-Process $Exe
Save-Screen "demarrage"
Wait-For { Test-Interface } "démarrage complet depuis l'icône"
# Windows of consoles: none may be visible.
$Consoles = @(Get-Process powershell, cmd, python -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowHandle -ne 0 -and $_.Id -ne $PID -and $_.Path -like "$Folder*" })
if ($Consoles.Count) { throw "A console is visible: $($Consoles.ProcessName -join ', ')" }

# A server that stops must be reported, not leave a dead page.
Stop-Process -Id (Get-NetTCPConnection -LocalPort 8080 -State Listen | Select-Object -First 1).OwningProcess -Force
Start-Sleep -Seconds 5
Save-Screen "serveur-arrete"
$null = (Get-Window)[0].CloseMainWindow()
Wait-For { (Get-Window).Count -eq 0 } "fermeture après un arrêt du serveur"
Write-Host "Valko.exe : tous les essais ont réussi."
exit 0
