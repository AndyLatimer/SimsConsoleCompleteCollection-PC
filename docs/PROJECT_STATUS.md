# Los Sims 2 (Xbox) - PC: estado del proyecto

Estados: **Probado** (verificado jugando o con capturas) · **Sin probar** · **Pendiente** · **Bloqueado**.

## Base

| Elemento | Valor |
| --- | --- |
| Repositorio | `abilliontokens/sims2-recomp`, `8ce155d`; rama de trabajo `pc-definitive` |
| SDK | `XboxXBERecomp` `adc40ab` más los commits genéricos del fork de Urbz y Bustin' Out, rama local `pc-definitive` del submódulo |
| Disco del usuario | **solo Europa (PAL)**: `X:/projects/sims-console-complete-collection-pc/isos/Sims 2, The (Europe) (En,Fr,De,Es,It,Nl,Sv).xiso.iso` |
| XBE PAL | SHA-1 `68d7eabd...` (el USA `16f9e41c...` no está disponible) |
| Archivos extraídos | `X:/projects/sims2-pc/pal/`, enlazados (hardlinks) en `assets/` |
| Equipo | Ryzen 7 5700G, RTX 3060 Ti, monitor 2560x1080, Windows 11 |

## Hecho

| Sistema | Estado | Evidencia |
| --- | --- | --- |
| Compilación PAL (región detectada por el hash del XBE) | **Probado** | `docs/REGIONS.md`; 74 s de recompilación |
| Arranque, vídeos, menús y entrada en partida | **Probado** | partidas del usuario del 2026-11-06 |
| Castellano por defecto | **Probado** | logotipo "Los Sims 2", menú de partidas en castellano |
| Pantalla de banderas en cada arranque | **Probado** | sale España preseleccionada; no usar `SIMS2_AUTOSTART` (elige otro idioma a ciegas) |
| Cierre por llamada indirecta a `0x20BF0` | **Sin probar** | añadida en `[functions]`; el juego se cerraba a los 37,9 s de jugar |
| A → ✕ Cruz (DXT3 `dd9aa593...`) | **Probado** | visto en el volcado repintado; el usuario coge objetos con ✕ |
| X → □ Cuadrado (DXT3 `bb44466a...`) | **Sin probar** | |
| B → ○, Y → △, Blanco → L1, Negro → R1, gatillos → L2/R2 | **Sin probar** en pantalla | hashes sacados de `textures.arc`; dibujo comprobado fuera del juego con el código real (20-nov) |
| Sin límite de construcción ("código de incendios") | **Probado** | hook `sub_00059A60` pone el medidor a 0; log `fire code meter: off`; `SIMS2_FIRECODE=1` lo devuelve. No probado con un solar enorme (el límite venía de los 64 MB de la Xbox) |
| Solares vacíos 15 y 16 en el taxi de la historia | **Probado** (partida editada); **sin probar** en partida nueva | ver "Solar nuevo por taxi" abajo |
| Paso temporal PAL (tick de 20 ms → tiempo real) | **Probado** (el hook se ejecuta) | log `frame step`; falta medir el reloj del juego |
| Caché de shaders en disco, nombres de mando y barra de luz (SDK) | **Sin probar** en Sims 2 | importado del SDK de Urbz |
| Contenido de Urbz (muebles, suelos, paredes, Crear un Sim) | **Datos principales del juego** desde el 18-nov (build29, aceptado "por ahora") | `docs/estudio-port-objetos.md`; muebles bien, pelo pasable, **ropa mal** (ver abajo) |

## Pendiente

**Por probar jugando** (ya está hecho en código o datos):
- Iconos nuevos (B, Y, L1/R1, L2/R2): verlos en el modo vivir (cámara) o en las pestañas de comprar.
- Partida nueva desde cero → taxi al 15 o al 16: tiene que haber Sim y teléfono, y poder construir.
- X → □ y el cierre por llamada indirecta a `0x20BF0` (tabla de arriba).

**Mejoras, por prioridad** (propuesta del 20-nov; el usuario elige):
1. Guardar, cerrar y cargar: matriz real de pruebas, incluidos los solares 15/16, partidas nuevas
   y precios normales. Lo más delicado (perder la partida).
2. Ropa de Urbz en Crear un Sim (marcada "mal"; `docs/estudio-port-objetos.md`).
3. Paso temporal: medir el reloj del juego y las necesidades frente al tiempo real a 60 FPS y sin
   límite, comparando con `SIMS2_NO_STEP=1`.
4. Mando: DualSense en el menú F1 (ajustes `pad_*` de Urbz), conexión y desconexión en caliente,
   jugador 2.
5. Rendimiento: medir con `framelog` y `framestats` (Urbz).
6. Pantalla dividida, 16:9 y empaquetado (`release.bat`, `manifest.json`).

Iconos de botón: tabla completa en `X:/projects/sims2-pc/button-assets/README.md`. Back/Start,
sticks y cruceta se dejan como en Xbox (se parecen a los del DualSense).

Tras un cierre, `CrashDumps/` tiene el minidump y al lado un `.guest` con la RAM de la Xbox
(trozos `[u32 va][u32 tamaño][bytes]`; SDK `dfb7185`).

## Contenido de Urbz en los datos del juego

Desde el 18-nov `assets/DATA` lleva **copias** de `out/objport-build29` (quickdat, edithtre,
datasets, models, shaders, textures, animatio, characte e index.ind; el resto siguen siendo
hardlinks al disco PAL). Se rehace con `python tools/objport.py X:/projects/sims2-pc/pal/DATA
X:/projects/urbz-pc/pal/DATA tools/ports/urbz.json -o out/objport-buildN` y se instala con
`tools/ports/test.ps1 install -Dir out/objport-buildN`. **`test.ps1 restore` vuelve al disco PAL
sin nada de Urbz**: usarlo solo para quitar el contenido. El ejecutable necesita los hooks
`FloorTable*` de `config/game_pal.toml` (más de 72 suelos). La copia de la partida de antes del
port está en `out/objport-save`. Estado y pendientes de cada parte: `docs/estudio-port-objetos.md`.

## Solar nuevo por taxi (hecho, 2026-11-20)

Dos destinos **más** en el taxi del modo historia, los solares vacíos 15 y 16 (casas de modo libre
que la historia no usa), siempre disponibles, para construir y guardar. No sustituyen ningún destino
de la historia. Detalle en `docs/estudio-solar-nuevo.md`.

- Menú del taxi: `tools/ports/taxi_lot14.py` (15–16); datos en `out/lots15-16-build2`
  (build29 + parche), instalados en `assets/DATA`.
- Llegada del Sim: hook de `sub_000A1BD0` en `hooks.cpp` (tu familia pasa a vivir en el solar).
- Teléfono del taxi: injertado en la plantilla de partida nueva `assets/default.NGH`
  (original en `../pal/default.NGH`).
- Sin cambios temporales: precios normales; trazas solo con `SIMS2_LEVELLOG=1` / `SIMS2_TRAVELLOG=1`.

## Volcado de texturas

`SIMS2_TEXDUMP=X:\projects\sims2-pc\texdump`: el usuario juega y cierra el juego; luego se revisan las
texturas que no son vídeo (los 640x480 lineales son fotogramas de vídeo).
