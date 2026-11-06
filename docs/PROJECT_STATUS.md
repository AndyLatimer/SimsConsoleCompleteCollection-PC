# Estado — Los Sims: Toman la Calle (Xbox PAL) — 6 de noviembre de 2026

Base: `JoniNykanen/SimsBustinOut-Recomp` `1e94f99`, SDK `JoniNykanen/XboxXBERecomp` `sims-5558` `1e29cb9`.
Ramas locales: `collection/bustinout-windows` (juego) y `collection/bustinout` (SDK). Sin push.
Referencia USA de solo lectura en `../usa`. Ports de Sims 1 y Urbz: solo lectura, sin cambios.

## Elección de base

PAL: incluye los idiomas europeos (español id 6), ya corre en Windows/D3D12 y documenta pruebas
hasta la casa y guardado. La USA solo se probó en Linux (Windows compilado en cruzado, sin ejecutar)
y no tiene español. Licencia: ver `KNOWN_ISSUES.md` (uso local sí; redistribución pendiente).

## Comprobado aquí (evidencia en `out/audit/`, `out/kuvakaappaukset/`, `out/build/release/logs/`)

| Prueba | Resultado | Evidencia |
| --- | --- | --- |
| Identificación del XBE | PASS | SHA-1 `f7b7c864…`, `COMPATIBILITY.md` |
| Compilación Release (clang 19.1.5, CMake 3.31.6) | PASS | `build-release-20261106.log` |
| Arranque, D3D12 (RTX 3060 Ti), SuperSampleScale 2x2 | PASS | log r1 |
| Vídeo de introducción (NTSC) | PASS | `r1-20s.png` |
| Menú principal en español | PASS | `r1-30s.png` ("Tomar la Calle", "Créditos", "SELECCIONAR") |
| Español sin `language` en `settings.toml` | PASS | log r3: `language es (id 6)` |
| Nombre del Sim con teclado virtual por mando | PASS | `r1-42s.png` ("Introducir nombre del Sim") |
| Llegada a la primera ubicación con HUD | PASS | `r1-90s.png` (club, reloj, Sims animados) |
| Escritura de guardado | PASS | `hdd/E/UDATA/45410043/0069006D1352/SaveGame` |
| Copia de seguridad de guardados al arrancar | PASS | log: `saves backed up … (6 files)` |
| Iconos ✕ ○ en lugar de A B | PASS (visual, usuario) | confirmado por el usuario 6-nov |
| Mando real detectado | PASS (detección) | log: `controller connected on port 1`; modelo sin registrar |
| Iconos □ △ (X Y) | NOT TESTED | hashes aún no volcados |
| Carga tras reiniciar, audio, cámara, control del Sim | NOT TESTED | — |
| 60 FPS medidos, 2 jugadores, campaña, Free Play | NOT TESTED | — |

## Cambios propios

- `src/common/game_info.cpp`: idioma por defecto `es`; `button_glyphs` en `settings.toml`; instalación de la extensión de iconos.
- `src/common/button_glyphs.cpp`: extensión de iconos de Sims 1 adaptada (geometría de esfera medida, hashes de este juego, `SIMSBO_TEXDUMP`).
- SDK `runtime/gpu/ext.h`: `Decoded` recibe píxeles modificables (mismo cambio que Sims 1).

## Notas operativas

- Si el exe es más nuevo que `SimsBustinOut.dll`, el runtime recompila el código del juego al arrancar (~60 s).
  Tras `build.bat`, actualizar la fecha de la DLL o usar `kaanna-uudelleen.bat`.
- `kaappaa-peli-ikkuna.ps1` lanza, pulsa (`SIMSBO_STEP`) y captura; se ejecuta en la sesión de PowerShell (`& .\…`).

## Siguiente

1. Volcar X/Y (pantalla de nombre con partida nueva) y completar la tabla de iconos; revisar L/R, Black/White.
2. Ciclo guardar → cerrar → cargar; audio; control del Sim con DualSense.
3. Ajustes de mando de Urbz (`pad.cpp`), medición de tiempos de cuadro, manifiesto del launcher.
