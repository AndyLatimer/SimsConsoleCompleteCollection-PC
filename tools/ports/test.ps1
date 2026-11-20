# Prueba en el juego de los objetos portados (docs/estudio-port-objetos.md).
#
#   test.ps1 backup              copia la partida (hdd/E/UDATA) a out/objport-save y guarda sus hashes
#   test.ps1 install -Dir OUT    copia los .arc de OUT (salida de objport.py) a assets/DATA y lanza el juego
#   test.ps1 step -Tokens A,RTx6 -Shot X.png   pulsaciones SIMS2_STEP (+ captura de la ventana)
#   test.ps1 restore             cierra el juego, vuelve a enlazar assets/DATA al disco PAL, comprueba todo
#
# Reglas: nunca guardar en el juego; los hardlinks de assets/DATA no se escriben nunca
# (se borran y se sustituyen por copias, y "restore" los rehace).
# Desde la partida del usuario: START en el título a veces entra directo al solar ya en Comprar
# (hogar con 2.220 §); si sale el menú: A (Modo Historia), A (Continuar), A (Sim 1), A (Sí),
# A (Un jugador) carga el hogar de 12.311 §. En modo vivir START abre el menú de modos
# (Comprar = RIGHT x4, A). En el catálogo RT/LT cambian de pestaña (Decoración = RT x6 desde
# Asientos); el catálogo se desplaza por columnas con LEFT/RIGHT; A compra; en Colocar el
# stick mueve, RT gira, A coloca (objeto en rojo = sitio no válido); B sale.
# Mandar las pulsaciones de una en una: las ráfagas "RIGHTx4" pierden alguna.
param([Parameter(Position = 0)][string]$Cmd, [string]$Dir = "", [string[]]$Tokens = @(),
      [string]$Shot = "", [int]$Wait = 1500)
$R = "x:\projects\sims2-pc\sims2-recomp"; $B = "$R\out\build\release"; $P = "X:\projects\sims2-pc\pal\DATA"
$Save = "$B\hdd\E\UDATA"; $Bak = "$R\out\objport-save"; $Step = "$R\out\objport-step.txt"
$names = 'quickdat.arc', 'edithtre.arc', 'datasets.arc', 'index.ind', 'models.arc', 'shaders.arc', 'textures.arc',
         'animatio.arc', 'characte.arc'

function SaveHashes($dir) {
    Get-ChildItem -Recurse $dir -File | Where-Object Name -ne 'hashes.txt' | Get-FileHash -Algorithm SHA1 |
        ForEach-Object { "{0} {1}" -f $_.Hash, $_.Path.Substring($dir.Length) } | Sort-Object
}
function Shot($out) {
    Add-Type -AssemblyName System.Drawing
    if (-not ("PW2" -as [type])) {
        Add-Type @"
using System; using System.Runtime.InteropServices;
public class PW2 { [StructLayout(LayoutKind.Sequential)] public struct R { public int L,T,Ri,B; }
 [DllImport("user32.dll", CharSet=CharSet.Auto)] public static extern IntPtr FindWindow(string cls, string title);
 [DllImport("user32.dll")] public static extern bool GetClientRect(IntPtr h, out R r);
 [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr hdc, uint f);
 [DllImport("user32.dll")] public static extern bool SetProcessDPIAware(); }
"@ -ReferencedAssemblies System.Drawing
    }
    [void][PW2]::SetProcessDPIAware()
    $p = Get-Process Sims2 -ErrorAction Stop | Select-Object -First 1
    $hwnd = [PW2]::FindWindow("Sims2", "The Sims 2")
    if ($hwnd -eq [IntPtr]::Zero) { $hwnd = $p.MainWindowHandle }
    $r = New-Object PW2+R; [void][PW2]::GetClientRect($hwnd, [ref]$r)
    $w = $r.Ri - $r.L; $h = $r.B - $r.T
    $bmp = New-Object System.Drawing.Bitmap $w, $h
    $g = [System.Drawing.Graphics]::FromImage($bmp); $hdc = $g.GetHdc()
    [void][PW2]::PrintWindow($hwnd, $hdc, 3); $g.ReleaseHdc($hdc)
    $s = New-Object System.Drawing.Bitmap $bmp, ([int]($w / 2)), ([int]($h / 2))
    $s.Save($out, [System.Drawing.Imaging.ImageFormat]::Png); "captura $out"
    $bmp.Save(($out -replace '\.png$', '-full.png'), [System.Drawing.Imaging.ImageFormat]::Png)
}

switch ($Cmd) {
    "backup" {
        Remove-Item -Recurse -Force $Bak -ErrorAction SilentlyContinue
        Copy-Item -Recurse $Save $Bak
        SaveHashes $Save | Set-Content "$Bak\hashes.txt"; "partida copiada en $Bak"
    }
    "install" {
        if (-not (Test-Path "$Bak\hashes.txt")) { throw "primero: test.ps1 backup" }
        Get-Process Sims2 -ErrorAction SilentlyContinue | Stop-Process -Force; Start-Sleep -Seconds 2
        foreach ($n in $names) {
            $dst = "$R\assets\DATA\$n"; Remove-Item $dst -Force
            if (Test-Path "$Dir\$n") { Copy-Item "$Dir\$n" $dst; "instalado $n" }
            else { New-Item -ItemType HardLink -Path $dst -Target "$P\$n" | Out-Null }
        }
        Set-Content -Path $Step -Value "NONE" -NoNewline
        $env:SIMS2_STEP = $Step
        $p = Start-Process -FilePath "$B\Sims2.exe" -WorkingDirectory $B -PassThru
        "juego lanzado, pid $($p.Id)"
    }
    "step" {
        foreach ($t in $Tokens) {
            Set-Content -Path $Step -Value "NONE" -NoNewline; Start-Sleep -Milliseconds 200
            Set-Content -Path $Step -Value $t -NoNewline; Start-Sleep -Milliseconds $Wait
        }
        if ($Shot) { Shot $Shot }
        $log = Get-ChildItem "$B\logs\sims2_*.log" | Sort-Object LastWriteTime -Descending | Select-Object -First 1
        Select-String -Path $log.FullName -Pattern '\[error\]' | Select-Object -First 3 | ForEach-Object { $_.Line }
    }
    "restore" {
        Get-Process Sims2 -ErrorAction SilentlyContinue | Stop-Process -Force; Start-Sleep -Seconds 2
        Set-Content -Path $Step -Value "NONE" -NoNewline
        foreach ($n in $names) {
            $dst = "$R\assets\DATA\$n"; Remove-Item $dst -Force
            New-Item -ItemType HardLink -Path $dst -Target "$P\$n" | Out-Null
        }
        $bad = Get-ChildItem "$R\assets\DATA" -File | Where-Object {
            (Get-FileHash $_.FullName -Algorithm SHA1).Hash -ne (Get-FileHash "$P\$($_.Name)" -Algorithm SHA1).Hash }
        if ($bad) { "DIFERENTE DEL PAL: $($bad.Name -join ', ')" } else { "assets/DATA = disco PAL" }
        if (Compare-Object (Get-Content "$Bak\hashes.txt") (SaveHashes $Save)) { "LA PARTIDA HA CAMBIADO (copia en $Bak)" }
        else { "partida intacta" }
    }
    default { Get-Content $PSCommandPath | Select-Object -First 12 }
}
