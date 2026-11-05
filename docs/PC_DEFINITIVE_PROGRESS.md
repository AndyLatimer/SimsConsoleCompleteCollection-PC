# Los Urbz: Sims en la ciudad - PC Definitive Edition: progreso

Estados: **Probado** (implementado y verificado ejecutando el juego) · **Sin probar** (implementado, sin
compilar o sin ejecutar) · **En desarrollo** · **Bloqueado** · **Pendiente**.

## Base upstream

| Elemento | Valor |
| --- | --- |
| Repositorio | `abilliontokens/urbz-recomp`, remoto `upstream` |
| Commit base | `aac2198` (master, posterior a v0.6.0) |
| SDK | `abilliontokens/XboxXBERecomp` rama `urbz-port-fixes`, `07ae85c` |
| Rama de trabajo | `pc-definitive` en el repo y en el submódulo `sdk` |

**v0.5.0 frente a v0.6.0:** entre las dos etiquetas solo hay 2 commits (`453d8f2` HDR en el panel F1 y
`bdda816` nombre del zip). La diferencia real de la 0.6.0 es que su `Urbz.exe` se compiló cruzado desde
Linux (clang-cl + xwin) y no se probó en Windows. El código fuente es prácticamente el mismo, así que la
base elegida es el master actual **compilado de forma nativa en Windows** con `build.bat`, lo que elimina
la duda sobre el binario cruzado sin renunciar a las correcciones posteriores. Pendiente de verificar en
cuanto haya compilador y archivos del juego.

## Bloqueos actuales (2026-11-05)

| Bloqueo | Efecto | Qué hace falta |
| --- | --- | --- |
| Sin archivos del juego (XBE USA, SHA-1 `5712b6a3...`) | No se puede recompilar: `generated/` sale del XBE, así que **no hay compilación posible del juego** ni pruebas | Imagen/archivos de la versión **Xbox USA** del usuario en `assets/` (en este equipo solo hay ISOs de PS2 de otros Sims, que no sirven) |
| ~~Sin toolchain~~ **Resuelto** | Instalados VS 2022 Build Tools (MSVC 14.44, Windows SDK, clang de VS, CMake 3.31, Ninja) y Python 3.12. `xbe_symbols.exe` y `xbe_recomp.exe` compilan (`-DXBE_HOST_TOOLS_ONLY=ON`). `cmake --preset release` falla solo porque falta `assets/default.xbe` | - |
| `gh` sin autenticar | No se puede crear el fork remoto | `gh auth login` por parte del usuario; después `gh repo fork` para el repo y el SDK |

## Cambios implementados

### 1. Idioma de la consola configurable - **Sin probar** (sintaxis comprobada con clang++ `-fsyntax-only`; sin enlazar ni ejecutar)

Hasta ahora el kernel HLE respondía siempre inglés a `ExQueryNonVolatileSetting(XC_LANGUAGE)`
(`sdk/runtime/kernel/xboxkrnl.cpp`, índice 7 y la copia del EEPROM en `0xE8`). Es la vía por la que
cualquier título XDK (`XGetLanguage`) decide su idioma.

- `sdk/runtime/app/app.h`, `settings.cpp`: nuevo ajuste `language` en `settings.toml`
  (`english`, `spanish`, ... los nueve valores de `XC_LANGUAGE`), `app::XboxLanguage()` y la variable
  `XBE_LANGUAGE=<nombre>` para pruebas. Un nombre desconocido conserva el valor por defecto (inglés).
- `sdk/runtime/kernel/xboxkrnl.cpp`: ambas respuestas usan `app::XboxLanguage()`.
- `src/common/overlay.cpp`: sección "Language / Idioma" en F1 con English / Español (España); se guarda
  con *Save* y avisa de que hay que reiniciar (el juego lo lee al arrancar).

Lo que **no** se sabe todavía: si el disco USA contiene textos en castellano. Si los contiene, este
ajuste debería bastar para activarlos; si no, el juego caerá a inglés y la siguiente fase es la capa de
localización alimentada con los recursos de la versión PAL del usuario (ver abajo). El valor por
defecto sigue siendo inglés hasta comprobarlo, para no cambiar el comportamiento del SDK con otros juegos.

## Investigación

- **Idioma:** el XBE USA lee el idioma del EEPROM. El disco USA trae vídeos USA y PAL (`movies/`), lo
  que sugiere un disco con contenido compartido, pero nada de `docs/` documenta tablas de cadenas por
  idioma en `DATA/*.arc`. Primera prueba con el juego: `XBE_LANGUAGE=spanish` y comprobar el menú.
  Si no hay castellano: comparar `DATA/` de la versión PAL (archivos de idioma, índices `index*.ind`,
  codificación) antes de diseñar el mapeo de identificadores. No se sustituirá el XBE USA.
- **Guardado:** las partidas van a `hdd\` junto al exe (ruta relativa: portable). upstream solo ha
  probado cargar la partida del autor; guardar/cargar/reabrir sigue sin verificar en este fork.
- **Audio/vídeo:** según `docs/gap-analysis.md` faltan efectos DSP, filtros y envolventes en DirectSound;
  XMV se ejecuta como código recompilado.
- **Rendimiento:** upstream mide 60 fps en distritos a todas las distancias de cámara, 183-278 fps sin
  límite, y paso de simulación por tiempo real (`src/game/hooks.cpp`). Límites ya disponibles en F1:
  30/60/72/120/144/165/240/sin límite; 60 por defecto.
- **Mando:** SDL3 ya gestiona DualSense, DualShock 4 y mandos Xbox; zona muerta, sensibilidad y
  vibración configurables aún no comprobados.

## Pendiente (orden)

1. Compilar referencia sin cambios (rama `upstream/master`) y la rama `pc-definitive`; arrancar ambas.
2. Probar `language = "spanish"` con el disco USA.
3. Guardar / cargar / reabrir: matriz de pruebas real.
4. Benchmarks por distrito (media, 1% low, percentiles de frame time) upstream vs fork.
5. Mando: DualSense USB, reconexión, ajustes de zona muerta y vibración.
6. `release.bat`: comprobar dependencias del exe (runtime VC++) en Windows limpio.
