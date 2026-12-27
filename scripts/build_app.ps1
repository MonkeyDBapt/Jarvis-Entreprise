# Compile Valko.exe, la fenêtre Windows de Valko, et crée ses raccourcis.
#
# L'application est compilée ici, avec le compilateur livré avec Windows, plutôt que
# téléchargée : Windows n'affiche donc pas l'alerte réservée aux programmes venus d'Internet.
[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"
# The progress bar of Windows PowerShell 5.1 makes downloads many times slower.
$ProgressPreference = "SilentlyContinue"
$Root = Split-Path -Parent $PSScriptRoot
$Source = Join-Path $Root "windows"
$App = Join-Path $Root "app"
$Exe = Join-Path $App "Valko.exe"
$Stamp = Join-Path $App "build.txt"

# Microsoft's own package, free to redistribute. Its content is checked before use.
$WebViewVersion = "1.0.4443.33"
$WebViewHash = "A570CB0767DB31C525040C4F889AA32CEDBD71FF92D5FC2E0E98B85F9530D44B"
$WebViewUrl = "https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/$WebViewVersion/microsoft.web.webview2.$WebViewVersion.nupkg"
$WebViewFiles = [ordered]@{
    "lib/net462/Microsoft.Web.WebView2.Core.dll" = "Microsoft.Web.WebView2.Core.dll"
    "lib/net462/Microsoft.Web.WebView2.WinForms.dll" = "Microsoft.Web.WebView2.WinForms.dll"
    "runtimes/win-x64/native/WebView2Loader.dll" = "runtimes\win-x64\native\WebView2Loader.dll"
    "runtimes/win-x86/native/WebView2Loader.dll" = "runtimes\win-x86\native\WebView2Loader.dll"
    "runtimes/win-arm64/native/WebView2Loader.dll" = "runtimes\win-arm64\native\WebView2Loader.dll"
    "LICENSE.txt" = "WebView2-LICENSE.txt"
}

# Windows refuses to replace the file of an open program, but accepts to rename it.
function Install-File([string]$From, [string]$To) {
    New-Item -ItemType Directory -Force (Split-Path -Parent $To) | Out-Null
    if (Test-Path -LiteralPath $To) {
        try { Remove-Item -LiteralPath $To -Force }
        catch { Move-Item -LiteralPath $To -Destination "$To.$([Guid]::NewGuid().ToString('N')).old" }
    }
    Move-Item -LiteralPath $From -Destination $To
}

function Set-Shortcut([string]$Path) {
    $Shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut($Path)
    $Shortcut.TargetPath = $Exe
    $Shortcut.WorkingDirectory = $App
    $Shortcut.IconLocation = "$Exe,0"
    $Shortcut.Description = "Valko"
    $Shortcut.Save()
}

function Test-WebViewRuntime {
    $Client = "Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
    foreach ($Key in "HKLM:\SOFTWARE\WOW6432Node\$Client", "HKLM:\SOFTWARE\$Client", "HKCU:\Software\$Client") {
        $Version = (Get-ItemProperty -Path $Key -Name pv -ErrorAction SilentlyContinue).pv
        if ($Version -and $Version -ne "0.0.0.0") { return $true }
    }
    return $false
}

$Hashes = foreach ($Name in "Valko.cs", "app.manifest", "valko.ico", "valko.png") {
    (Get-FileHash -LiteralPath (Join-Path $Source $Name) -Algorithm SHA256).Hash
}
$Wanted = (@($WebViewVersion) + $Hashes) -join " "
$FirstBuild = -not (Test-Path -LiteralPath $Stamp)
$Complete = Test-Path -LiteralPath $Exe
foreach ($Name in $WebViewFiles.Values) { $Complete = $Complete -and (Test-Path -LiteralPath (Join-Path $App $Name)) }

if ($FirstBuild -or -not $Complete -or (Get-Content -LiteralPath $Stamp -Raw).Trim() -ne $Wanted) {
    $Compiler = $null
    foreach ($Folder in "FrameworkArm64", "Framework64", "Framework") {
        $Candidate = Join-Path $env:WINDIR "Microsoft.NET\$Folder\v4.0.30319\csc.exe"
        if (Test-Path -LiteralPath $Candidate) { $Compiler = $Candidate; break }
    }
    if (-not $Compiler) { throw "Le compilateur de Windows (.NET Framework 4) est introuvable." }

    $Work = Join-Path ([IO.Path]::GetTempPath()) ("valko-" + [Guid]::NewGuid().ToString("N"))
    New-Item -ItemType Directory $Work | Out-Null
    try {
        Write-Host "Préparation de l'application Valko.exe..."
        [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
        $Package = Join-Path $Work "webview2.zip"
        Invoke-WebRequest -Uri $WebViewUrl -OutFile $Package -UseBasicParsing
        if ((Get-FileHash -LiteralPath $Package -Algorithm SHA256).Hash -ne $WebViewHash) {
            throw "Le composant WebView2 téléchargé n'est pas celui attendu. Il n'a pas été utilisé."
        }
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        $Archive = [IO.Compression.ZipFile]::OpenRead($Package)
        try {
            foreach ($Entry in $WebViewFiles.Keys) {
                $Target = Join-Path $Work $WebViewFiles[$Entry]
                New-Item -ItemType Directory -Force (Split-Path -Parent $Target) | Out-Null
                [IO.Compression.ZipFileExtensions]::ExtractToFile($Archive.GetEntry($Entry), $Target)
            }
        }
        finally { $Archive.Dispose() }

        & $Compiler /nologo /target:winexe /optimize+ /codepage:65001 "/out:$Work\Valko.exe" `
            "/win32icon:$Source\valko.ico" "/win32manifest:$Source\app.manifest" "/resource:$Source\valko.png,valko.png" `
            /reference:System.dll /reference:System.Drawing.dll /reference:System.Windows.Forms.dll `
            "/reference:$Work\Microsoft.Web.WebView2.Core.dll" "/reference:$Work\Microsoft.Web.WebView2.WinForms.dll" `
            "$Source\Valko.cs" | Out-Host
        if ($LASTEXITCODE -ne 0) { throw "La compilation de Valko.exe a échoué." }

        Get-ChildItem -LiteralPath $App -Recurse -Filter "*.old" -ErrorAction SilentlyContinue |
            Remove-Item -Force -ErrorAction SilentlyContinue
        foreach ($Name in @($WebViewFiles.Values) + "Valko.exe") {
            Install-File (Join-Path $Work $Name) (Join-Path $App $Name)
        }
        [IO.File]::WriteAllText($Stamp, $Wanted)
    }
    finally { Remove-Item -LiteralPath $Work -Recurse -Force -ErrorAction SilentlyContinue }
}

# A desktop shortcut deleted by the user stays deleted.
$Desktop = Join-Path ([Environment]::GetFolderPath("DesktopDirectory")) "Valko.lnk"
if ($FirstBuild -or (Test-Path -LiteralPath $Desktop)) { Set-Shortcut $Desktop }
Set-Shortcut (Join-Path ([Environment]::GetFolderPath("Programs")) "Valko.lnk")

if (-not (Test-WebViewRuntime) -and (Get-Command winget -ErrorAction SilentlyContinue)) {
    Write-Host "Installation du composant WebView2 de Windows..."
    winget install --id Microsoft.EdgeWebView2Runtime --exact --source winget --silent --accept-package-agreements --accept-source-agreements | Out-Host
}
Write-Host "Valko.exe est prêt : $Exe"
exit 0
