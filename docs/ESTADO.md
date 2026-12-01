# Los Sims 2 (PSP) — port nativo: estado

Copia de trabajo de [tokenbroker/sims2-psp-recomp](https://github.com/tokenbroker/sims2-psp-recomp)
(MIT, remoto `upstream`, base v0.4.9 `3c74497`). Rama propia: `definitive-es`.
Objetivo: edición europea ULES-00211 en castellano, DualSense y entrada
"Los Sims 2 (PSP)" en The Sims Console Complete Collection.

## Arquitectura (heredada, verificada en código)

- Recompilación estática Allegrex → C++ con PSPRecomp; host propio (HLE de kernel,
  GE → D3D11/Vulkan, audio SDL3, FFmpeg para PMF/Atrac, ImGui F1). Sin intérprete
  ni PPSSPP en tiempo de ejecución.
- La ISO del usuario se valida (identity.json: SHA-256 del BOOT.BIN EU
  `0823aadf…`); el código generado y el exe NO se versionan (`out/`, `.gitignore`).
- Idiomas EU: PSP system param (1 EN, 2 FR, 3 ES, 4 DE, 5 IT), textos originales
  del disco. Ajustes EU en `%LOCALAPPDATA%/Sims2PSPRecomp/settings-europe.ini`.
- Timing: el motor usa periodo nativo 0,016683 s (59,94 Hz). "Native" = 60 Hz de
  simulación si el PC lo sostiene; 120/240 Hz experimentales con hook de timestep.

## Entorno de compilación (este PC)

- MSVC Build Tools 2022 14.44 + SDK 10.0.26100 (vswhere no lo lista; usar
  `VsDevCmd.bat`). CMake del propio Build Tools. venv: `.venv` (Python 3.12).
- `out/build_core.bat` → framework (3/3 tests OK).
- `out/build_hosttests.bat` → tests de host EU/D3D11 sin disco (`out/ht-eu`).
  `HT_EXTRA=--clean-first` para recompilar limpio. Logs en `out/logs/`.
- Juego completo: `.venv\Scripts\python.exe build.py <ISO> [--graphics D3D11|VULKAN|BOTH]`
  → `out/sims2-from-iso/install`. ISO: `pgs-si2.iso` en la raíz (ULES-00211, verificada).
  Atajo: `out/build_game.bat` (D3D11, `--runtime-only`, /MP 8): ~60 min, 494 unidades.
  En `--runtime-only` el build escribe `install/game/disc.path` con la ruta de la ISO.

## Hecho en `definitive-es`

1. DualSense / mando moderno (commit bb294ed):
   - L2/R2 (punto de pulsación ajustable) y clic del panel táctil asignables;
     asignación secundaria por acción (`padalt_N`).
   - Perfil Moderno por defecto (stick derecho = cámara, L2/R2 = L1/R1, panel = Select);
     botón "Classic PSP".
   - Etiquetas automáticas (PlayStation con DualSense/DS4), barra de luz verde plumbob,
     pulso de vibración al conectar (opcionales). Hotplug ya existía.
   - Steam Input: varios mandos se fusionan por OR → sin dobles pulsaciones.
2. EU arranca en castellano por defecto (USA sigue en inglés).
3. Menú F1 en castellano (commit 9d9a348): `tools/i18n/f1_es.py` (tabla) +
   `gen_f1_i18n.py` (envuelve literales en `tr()`, genera `settings_i18n.hpp`;
   idempotente). Fuente Segoe UI en Windows. Al añadir texto al F1: añadir la
   traducción a la tabla y volver a ejecutar el generador.
4. `sims2.exe` sin argumentos (commit 8defff7): usa `game/PSP_GAME/SYSDIR/BOOT.BIN`
   y la ISO de `game/disc.path` o el primer `.iso` de `game/` o de la carpeta del exe.
   Compila; sin probar hasta tener la ISO.
5. Tests de host: 52/52 OK (EU, D3D11), incluidos los nuevos de mando y traducción.
6. Primer build completo (24-nov, 38 min, comprobación de arranque OK). Verificado 25-nov:
   - `sims2.exe` sin argumentos arranca con BOOT.BIN + ISO (desde `disc.path` o `game/*.iso`).
   - Vídeos: 429 fotogramas de vídeo decodificados en el arranque.
   - Castellano: con mando por script se llega a "CREAR UN SIM" / "Atrás" / "Siguiente".
   - Rendimiento (1920x1080, render_scale 4, Native, RTX 3060 Ti) en Crear un Sim:
     p50 16,6 ms, p99 17,2 ms, velocidad 0,995, trabajo medio 7,1 ms → 60 FPS estables.
7. Colección: `tools/collection/package.ps1` copia `install/` a
   `TheSimsConsoleCompleteCollection/Games/TheSims2PSP` (ISO enlazada con hardlink en
   `game/ULES-00211.iso`, sin `disc.path`, con LEEME.txt). El launcher (editor, headless)
   la detecta como instalada; el exe empaquetado arranca solo.

8. Rendimiento, hilo de renderizado D3D11 (25-nov, sin commit): `gpu/native_renderer.cpp`.
   El hilo del juego prepara cada llamada (lee de la memoria del juego: realimentación,
   subida del framebuffer, textura decodificada) y la encola; un hilo de renderizado hace
   la conversión de vértices, la iluminación y todas las llamadas al contexto D3D11 en orden.
   Lectura del framebuffer, transferencias que tocan objetivos con dibujos en cola, ajustes,
   `context()` y la ventana (`present`, diálogo de guardado, destructor) esperan a la cola
   (`NativeRenderer::synchronize()`). `SIMS2_RENDER_THREAD=0` = modo en línea para comparar.
   Verificado: capturas idénticas byte a byte en 4 fotogramas (desierto, cinemática, taller),
   tests de host 52/52. A ritmo real (ventana oculta, 1500 fotogramas hasta la cinemática del
   desierto, ~376 dibujos/fotograma): saltados 200 -> 7, tarde 239 -> 8, p95 de trabajo en el
   desierto 17,5 -> 10,3 ms. Sin ventana (3550 fotogramas): 28,3 s -> 23,6 s. Empaquetado.

9. Gráficos y rendimiento (25-nov, noche, sin commit; empaquetado). Todo en D3D11:
   - Mipmaps generados al decodificar (`gpu/texture_mips.hpp`): color ponderado por alfa y
     cobertura del test alfa conservada en recortes (pelo, plantas). Trilineal solo en texturas
     3D que el juego filtra; HUD y arte sin filtrar siguen en el nivel 0. Anisotrópico 16x por
     defecto (antes 0; sin mips no hacía casi nada).
   - MSAA en los objetivos escalados (`msaa=0/2/4/8`, 4 por defecto): se resuelve antes de la
     copia a la memoria del juego y de la presentación.
   - Objetivo ancho: con «Ajustar cámara» y 16:9/21:9 el objetivo escalado se ensancha
     (píxeles cuadrados; 2539×1088 a 21:9 y 4x). Tamaño/muestras nuevos se aplican en el primer
     dibujo con todo volcado.
   - Lectura del framebuffer diferida (como Vulkan): `flush_frame` solo encola la copia; los
     píxeles llegan a la memoria del juego cuando algo los necesita o un fotograma después.
     Conserva lo que el juego escriba mientras tanto. `SIMS2_DEFERRED_READBACK=0` = bloqueante.
   - F1 > Calidad: «Mipmaps de texturas» y «Antialiasing (MSAA)»; launcher del repo con MSAA.
   - Medido (sin ventana, 3550 fotogramas, 4x + MSAA 4x): flush 4,7 s -> 0,78 s, total
     20,1 -> 16,0 s; mismos `guest_us` y dibujos fotograma a fotograma que el modo bloqueante.
     Coste de MSAA+mips+aniso frente a todo apagado: +0,5 ms/fotograma (antes del diferido).
     Ventana oculta: 0 saltos salvo la carga del arranque (igual que antes).
   - Capturas a resolución interna sin ventana: `SIMS2_CAPTURE_SCALED_BMP=archivo` (se escribe en
     cada PAUSE del modo `SIMS2_LIVE_INPUT`; aplica los ajustes de `SIMS2_SETTINGS_PATH`, con el
     aspecto de una ventana de 2560×1080). Tests de host 53/53 (nuevo `texture_mips`).

Medición repetible (scripts en el scratchpad de la sesión, receta): partida aislada con Sim
"Aa" guardado; `SIMS2_LIVE_INPUT` + `STEP n BOTONES` (el probe se pausa tras cada paso) y
`SIMS2_FRAME_CSV`. Camino: 900 fotogramas, START, 60, CROSS (carga el Sim), 1200 (cinemática
del desierto, la escena más pesada, ~500 dibujos), CROSS x3 -> taller jugable. Sin ventana es
determinista (mismos `guest_us` y dibujos en cada pasada). La primera ejecución de un exe
recién compilado sale lenta (antivirus): medir siempre la segunda.
Perfil del hilo principal (muestreo, desierto, antes del hilo): renderizador ~34 %
(iluminación por vértice 7 %, conversión, índices), código del juego ~15-20 %, el resto
esperas. El código generado se compila con /O1 (`profiles/sims2/CMakeLists.txt`).
`out/build_probe.bat`: recompila solo el host (~1 min) y copia los exe a `install/`.

Pruebas sin ventana: `sims2_probe.exe BOOT.BIN ISO --max-dispatches unlimited` con
`SIMS2_SETTINGS_PATH`, `SIMS2_MEMSTICK` (aislado), `SIMS2_STOP_AFTER_FRAMES`,
`SIMS2_CAPTURE_LAST_BMP`, `SIMS2_INPUT_SCRIPT="16:START;16.2:-;..."` (segundos de juego).
Con `SIMS2_WINDOW=1 SIMS2_WINDOW_HIDDEN=1 SIMS2_MUTE=1 SIMS2_FRAME_CSV=...` va a ritmo real.
3000 fotogramas → Crear un Sim.

Ojo: la herramienta Bash se come las barras invertidas en heredocs; escribir los
scripts con backslashes con Write, no con `cat <<EOF`.

## Pendiente (orden)

0. SIGUIENTE HITO (pedido del usuario 25-nov, empezar en sesión nueva): escalado de texturas
   xBRZ. Portar `src/psp/gpu/texture_scaler.cpp` de `X:/projects/sims2-pets-psp-pc` (xBRZ +
   modo híbrido con Catmull-Rom, `texture_upscale_mode`, opción en F1) al decodificar en
   `draw()` de `gpu/native_renderer.cpp` (junto a los mipmaps, que se generan del resultado).
   Cuidar el coste en el hilo del juego (fallos de caché de texturas; caché por hash ya existe;
   valorar hacerlo en el hilo de renderizado o en segundo plano). Medir y comparar con
   `SIMS2_CAPTURE_SCALED_BMP` (receta de arriba); empaquetar al terminar.
   Hecho 25-nov: valores por defecto = pantalla completa sin bordes, aspecto 21:9 y «Ajustar
   cámara» (en 2560×1080 da 2520×1080 con dos franjas de 20 px; «Estirar» + ajustar cámara la
   llenaría entera). Empaquetado y comprobado (salida 2560×1080).
1. Prueba del usuario desde el launcher: partida real (crear Sim, pueblo, guardar/cargar),
   DualSense por USB y BT; confirmar fluidez en exteriores con el hilo de renderizado.
2. Commit del hilo de renderizado y del punto 9 (pendiente de que el usuario lo pida).
3. Más rendimiento:
   b. Conversión de vértices más barata en el hilo de renderizado (matrices combinadas por
      llamada, SIMD, iluminación); hoy ~6 s de 8 s del hilo de renderizado.
   c. Código generado con /O2 en vez de /O1: probar en un directorio de build aparte con
      `SIMS2_AOT_LIBRARY` (recompilación de ~60-70 min); medir antes de adoptar.
4. Launcher: release 1.7.0 exportada el 25-nov con las dos entradas PSP; cambios del launcher
   sin commit en su repo. Tras cada rebuild: `tools/collection/package.ps1`.
5. Gráficos, siguiente: escalado de texturas al vuelo (xBRZ/híbrido, portar
   `src/psp/gpu/texture_scaler.cpp` de `sims2-pets-psp-pc`) y pack HD generado desde el disco
   (Real-ESRGAN, como Mascotas); MSAA/mips en Vulkan.
6. Matriz de pruebas de campaña (ver `docs/PRUEBAS.md` cuando exista).

## Reglas

- No tocar los ports hermanos (Syphon, Coded Arms, Sims 1/BO/Urbz/Sims2 consola, Náufragos).
- Nada propietario en commits: ISO, BOOT.BIN, código generado, partidas.
