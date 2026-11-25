# Copies the compiled runtime into The Sims Console Complete Collection (Games/TheSims2PSP).
# The ISO is hard-linked into game/ when it is on the same drive (no extra space), else copied.
# Usage: powershell -ExecutionPolicy Bypass -File tools\collection\package.ps1 [-Iso <path>] [-Target <dir>]
param(
    [string]$Iso = "$PSScriptRoot\..\..\pgs-si2.iso",
    [string]$Target = "$PSScriptRoot\..\..\..\TheSimsConsoleCompleteCollection\Games\TheSims2PSP"
)
$ErrorActionPreference = "Stop"
$install = Resolve-Path "$PSScriptRoot\..\..\out\sims2-from-iso\install"
$Iso = (Resolve-Path $Iso).Path
if (-not (Test-Path "$install\sims2.exe")) { throw "Build first: out\build_game.bat" }
New-Item -ItemType Directory -Force $Target | Out-Null
$Target = (Resolve-Path $Target).Path

# Runtime + prepared disc files. disc.path holds a dev path, so the package finds game\*.iso instead.
robocopy $install $Target /E /XF disc.path /NFL /NDL /NJH /NJS /NP | Out-Null
if ($LASTEXITCODE -ge 8) { throw "robocopy failed ($LASTEXITCODE)" }
Remove-Item "$Target\game\disc.path" -ErrorAction SilentlyContinue

$disc = "$Target\game\ULES-00211.iso"
if (-not (Test-Path $disc)) {
    if ([IO.Path]::GetPathRoot($Iso) -eq [IO.Path]::GetPathRoot($disc)) {
        New-Item -ItemType HardLink -Path $disc -Target $Iso | Out-Null
    } else {
        Copy-Item $Iso $disc
    }
}

$readme = @"
LOS SIMS 2 (PSP) PARA PC
========================

Port nativo de la edición europea (ULES-00211), en castellano.

1. Deja una ISO limpia de tu propio disco en la carpeta "game"
   (cualquier nombre terminado en .iso).
2. Abre sims2.exe (o lánzalo desde The Sims Console Complete Collection).

F1 (o L3+R3 en el mando) abre los ajustes; F2 muestra los FPS.
Mando: DualSense, DualShock 4 y Xbox, con perfil moderno por defecto
(stick derecho = cámara, L2/R2 = L/R, panel táctil = Select).
Teclado: flechas = cruceta, IJKL = stick, X = Equis, Z = Círculo,
A = Cuadrado, S = Triángulo, Q/E = L/R, Intro = Start, Retroceso = Select.

Ajustes: %LOCALAPPDATA%\Sims2PSPRecomp\settings-europe.ini
Partidas: %LOCALAPPDATA%\Sims2PSPRecomp\memstick\PSP\SAVEDATA

El port no incluye el juego. No distribuyas la ISO ni esta carpeta.
"@
[IO.File]::WriteAllText("$Target\LEEME.txt", ($readme -replace "`r?`n", "`r`n"), (New-Object Text.UTF8Encoding $true))
Write-Output "Packaged: $Target"
