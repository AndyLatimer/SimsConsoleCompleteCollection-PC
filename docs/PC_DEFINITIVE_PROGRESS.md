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

| Bloqueo | Estado |
| --- | --- |
| Archivos del juego | **Resuelto.** Discos Xbox USA (volcado completo, XBE SHA-1 `5712b6a3...`, coincide) y PAL (`ef9f7455...`) del usuario, extraídos con `tools/xiso_extract.py` a `assets/` y a `X:/projects/urbz-pc/pal/` (fuera del repo) |
| Toolchain | **Resuelto.** VS 2022 Build Tools (MSVC 14.44, Windows SDK, clang de VS, CMake 3.31, Ninja) y Python 3.12. `build.bat` compila `Urbz.exe` de forma nativa en unos minutos |
| `gh` sin autenticar | **Bloqueado.** No se puede crear el fork remoto: `gh auth login` por parte del usuario. Hasta entonces el submódulo `sdk` apunta a un commit (`b18fba4`) que solo existe en local |

## Cambios implementados

### 1. Idioma de la consola configurable (SDK) - **Probado**

El kernel HLE respondía siempre inglés a `ExQueryNonVolatileSetting(XC_LANGUAGE)`. Ahora:

- `sdk/runtime/app/app.h`, `settings.cpp`: ajuste `language` en `settings.toml` (los nueve valores de
  `XC_LANGUAGE`), `app::XboxLanguage()` y `XBE_LANGUAGE=<nombre>` para pruebas.
- `sdk/runtime/kernel/xboxkrnl.cpp`: índice 7 y la copia del EEPROM usan `app::XboxLanguage()`.
- `src/common/overlay.cpp`: sección "Language / Idioma" en F1 (English / Español (España)), avisa de que
  hace falta reiniciar.

Por sí solo **no bastó**: el XBE USA no consulta el idioma para sus textos (solo en la pantalla de disco
sucio). Ver el punto 2.

### 2. Castellano oficial con el XBE USA - **Probado** (menú principal y diálogo de partida)

Hallazgos, verificados con los dos discos del usuario:

- `DATA/` y `movies/` son **idénticos byte a byte** en USA y PAL (44 archivos); solo cambia
  `default.xbe`. El disco USA ya trae las tablas de texto en inglés, francés, alemán, italiano y
  castellano (UTF-16, `datasets.arc` / `quickdat.arc`).
- El XBE USA conserva todo el código que elige por idioma (global `0x36BF44`, leída en `0x117E4`,
  `0x14004`, `0x453C0`, `0x45450` → `ea_games_sp`, `0x454E0`, `0x12E024`). La única diferencia: su
  función de arranque guarda **0** (`0x11911: mov [0x36BF44], ebx`) donde la PAL guarda
  `GetGameLanguage()` (PAL `0x118B0`, que traduce `XGetLanguage`: alemán 3, francés 2, español 5,
  italiano 4, resto 1).
- `config/game.toml`: `[[hook]]` después de `0x11911` → `src/game/language.cpp` escribe el valor que
  habría devuelto la función PAL. Inglés sigue siendo 0, idéntico al original.
- `src/common/game_info.cpp`: **castellano por defecto** si `settings.toml` no nombra un idioma.

Verificado ejecutando `Urbz.exe` (2026-11-05):
- Sin `language` en el archivo: log `language: console 5 -> game 5`, logotipo "Los Urbz - Sims en la
  ciudad", menú "1 Jugador / 2 Jugadores / Créditos", diálogo "¿Quieres cargar una partida existente o
  empezar una nueva partida?" con "Nueva partida / Cargar partida / Cancelar". Tildes y "¿" correctos.
- `language = "english"`: log `console 1 -> game 0`, logotipo "The Urbz" como el original.

Verificado también (2026-11-05, partida nueva en castellano):
- Pantalla "Creación del jugador 1" y su teclado (Mayús, Espacio, Más..., Intro), "¿Listo para entrar
  en la ciudad con este Urb?".
- Escena inicial con diálogos: "Éste es mi amigo Darius. ¡Tiene la mejor REP de la ciudad!".
- Créditos de arranque: "Todos los derechos reservados"; cartel de lugar "Av. 98, 3ª pl.".

Pendiente: en una captura reducida "¡Así se hace!" parecía mostrar "Asi". El disco sí tiene "Así", así
que hay que ampliar un diálogo con "í" para descartar que la fuente del HUD moderno pierda la tilde.
También quedan objetivos, trabajos, minijuegos, vídeos `_sp` y textos largos que puedan desbordar.

### 3. Guardar y cargar - **Probado** (un ciclo)

- El usuario guardó una partida en castellano desde el juego. Se escribió en
  `hdd/E/UDATA/45410060/0072006213C8/` (`SaveGame` 876.568 bytes, `Config`, `SaveMeta.xbx`), una ruta
  relativa al exe, así que la carpeta se puede mover.
- Se cerró el proceso, se relanzó `Urbz.exe` y la partida apareció en "Selecciona el Urb: Chris
  Urbie"; al elegirla, el juego cargó en la ciudad con hora, necesidades y lugar.
- Pendiente: varios perfiles, carga tras progreso largo (trabajos, relaciones, inventario), archivo
  dañado, guardar/cargar varias veces en una sesión.

### 4. HUD moderno mejorado - **Probado** en la ciudad y en un turno de trabajo

HUD de trabajo, resuelto el 2026-11-05. Upstream ocultaba siempre el HUD de trabajo del juego, que el
moderno no redibuja (las necesidades propias del trabajo).
- La mitad alta de `[clip+4]` es el fotograma del clip. En la ciudad `mc_meters` está en 17 y
  `mc_meters_job` en reposo en 14; en un turno, `mc_meters` baja a 9 y `mc_meters_job` sube a 21-22.
  `HUD_jobLevel` (`[H+0xCE]`) pasa a 1 al empezar la transición al turno, casi un segundo antes, y a 0
  al terminar.
- Durante un turno no se oculta nada de `hud0` y las esquinas del HUD moderno no se dibujan; la
  tarjeta de diálogo moderna se mantiene. `mc_meters_job` no se oculta nunca: un clip sin el bit de
  vivo descarta el código que tiene encolado, así que, oculto, nunca reproducía su "show" y el turno no
  se detectaba.
- Verificado con el usuario: log `into a job shift` a los 140,86 s, y el HUD de trabajo del juego
  aparece con los iconos de las necesidades del trabajo. Pendiente: confirmar en pantalla la vuelta al
  HUD moderno al terminar el turno (el log de sesiones anteriores ya registra esa transición).

- **Fuentes TrueType** (`hud::LoadFonts`, desde el gancho `window` de `game_info.cpp`): Segoe UI
  Semibold para el HUD, rasterizada a 64 px, y Segoe UI para el panel F1, a 32 px con la escala
  compensada (`hud::UiFontScale`). Cubren Latin-1 (acentos, ñ, ¿, ¡, ª, º, «, »), las comillas
  tipográficas, los guiones, «…» y «€». Antes se usaba ProggyClean, una fuente de mapa de bits de
  13 px ampliada al doble: texto pixelado y tildes pequeñas dudosas. En Linux se usa DejaVu Sans; sin
  ninguna fuente del sistema se queda la de ImGui.
- **Reloj en 24 horas** (`07:18`) con una pequeña esfera analógica.
- **Placas translúcidas** detrás de los grupos superior e inferior izquierdos: se leen sobre paredes
  claras y sobre el cielo nocturno. La barra de reputación vacía ya se ve.
- **Iconos de necesidades** más grandes (de 26 a 32 px a 1080p) y barras algo más gruesas.
- **Necesidad crítica** (< 20 %): el contorno de la barra parpadea en rojo una vez por segundo.
  Implementado, pero no se ha visto todavía en pantalla.
- **Tarjeta de diálogo**: nombre con mayúscula inicial ("will" pasa a "Will"), ancho ajustado al
  texto y etiqueta de continuar del juego (`[D+0x0C]`) con el botón Ⓐ. **Probada** en dos diálogos
  reales ("Relaciónate con otros Urbz para conseguir RESPETO y gánate tu REPUTACIÓN", "¡Pilla un CURRO
  para ganar $ !"): ancho ajustado, texto nítido y colores del juego. Los dos diálogos vistos no tenían
  nombre de hablante ni etiqueta de continuar, así que esas dos partes siguen sin verse.
- **Iconos de la fuente del juego** dentro del texto: en `<FONT_96>`, "`" es la estrella de reputación
  (los 106 usos que hay en el disco son así), y ahora se dibuja como la estrella del HUD; "$" es el
  simoleón y se escribe como "§". **Probado**: 15 capturas automáticas de diálogos reales muestran
  "REPUTACIÓN ★", "ganar § !", "¡Así se hace!" con tilde y los nombres "Will" y "Darius".
- **Botones del mando** (`<BUTTON_xx>`, más de 3.000 usos en el disco): antes se descartaban y dejaban
  un hueco ("Presiona   para empezar"). Ahora se dibujan como un botón: 00 Ⓐ verde, 01 Ⓑ roja,
  02 stick izquierdo (L), 04 stick derecho (R). Los cuatro se han deducido de las frases en inglés del
  disco. El resto (03, 05, 06, 09...) aparece como una ficha neutra hasta identificarlos.
  "_" es el espacio no separable del juego ("CAPACIDAD_SOCIAL", "This_is_your_XAM") y se muestra como
  espacio. **Probado**: "Presiona Ⓐ para empezar la CAPACIDAD SOCIAL. Presiona Ⓐ otra vez para
  alcanzar la zona objetivo." aparece con el botón A verde y sin guiones bajos; "¡Gástate § en
  ESTILO!" también se ve bien. Siguen sin verse en pantalla B, L, R, los botones sin identificar y la
  etiqueta de continuar.

### 5. Mando (DualSense y otros) - **Probado** con un DualSense por USB (ajustes finos sin probar)

La entrada ya pasaba por SDL3 3.4.16 con HIDAPI (DualSense y DualShock 4 nativos, sin DS4Windows) y
WGI (mandos Xbox). Ningún log de las sesiones de prueba registra un mando: se ha jugado con teclado.
En este PC Windows ve un mando Xbox por Bluetooth y el bus virtual ViGEm (DS4Windows/Steam), que puede
duplicar un DualSense si alguno de esos programas está abierto.

- SDK `core/input`: `input::Name(port)` (nombre del mando para la interfaz), `input::SetLight` (barra
  de luz de DualSense/DS4 en naranja Urbz, también al reconectar) y el clic del panel táctil como Back.
- `src/common/pad.{h,cpp}`: zona muerta radial (0-40 %, se reescala para no perder velocidad máxima),
  sensibilidad de movimiento (50-150 %) y de cámara (50-200 %), vibración sí/no e intensidad
  (10-100 %). Los valores por defecto (0 %, 100 %, 100 %, sí, 100 %) dejan la entrada idéntica a la
  original. Se guardan en `settings.toml` (`pad_*`).
- Panel F1, sección "Controller / Mando": mandos conectados por puerto y los cinco ajustes, que se
  aplican al momento.

- Panel F1, "Test": prueba en vivo del primer mando (sticks dibujados y botones que se iluminan con
  los nombres de PlayStation o Xbox según el mando), presión de L2/R2 y un botón "Test vibration" que
  vibra medio segundo por la misma vía que el juego. Con el panel abierto el juego recibe el mando en
  reposo, igual que ya pasaba con el teclado.

Verificado (2026-11-05):
- Windows ve el DualSense por USB una sola vez, sin el duplicado de ViGEm. El log registra
  `controller 1 plugged in: DualSense Wireless Controller` y el panel lo muestra en el puerto 1.
- El usuario ha jugado con el DualSense por USB y dice que va bastante bien.
- El test del panel muestra los nombres de PlayStation y los sticks centrados en reposo.
- Los cinco ajustes se cargan de `settings.toml` (log de arranque).

Pendiente: confirmar la barra de luz naranja y la vibración (ni el juego ni el test la registran en el
log), la conexión y desconexión en caliente, el efecto real de la zona muerta y las sensibilidades,
Bluetooth, y otros mandos (Xbox, DualShock 4).

### 6. Rendimiento - **En desarrollo**

Equipo de prueba: Ryzen 7 5700G, RTX 3060 Ti, 15,6 GB de RAM, monitor 2560x1080, Windows 11.
Modo ventana sin bordes, límite de 60 FPS con vsync, misma partida (copia del 2026-11-05 15:57).

- **Medición por fotograma**: `URBZ_FRAMELOG=<csv>` (`src/common/framelog.cpp`, solo instrumentación)
  y `tools/framestats.py` (media, 1 % y 0,1 % low, percentiles, tirones). Referencia: worktree
  `X:/projects/urbz-pc/urbz-upstream`, rama `bench-upstream` (upstream `aac2198` más solo el
  registro).
- **Hallazgo**: el README de upstream anuncia una caché de shaders en disco, pero se revirtió en el SDK
  (`15dcf87`) por un cuelgue del driver. En Direct3D 12 cada efecto nuevo se compilaba en el momento
  (`D3DCompile`).
- **Corrección** (SDK `4705df0`): caché de bytecode en `shadercache/<hash>.cso`, síncrona (sin draws
  aplazados, que era lo que rompía el driver), clave con sal de compilador y opciones, cabecera DXBC
  validada y escritura atómica.

Recorrido automático: cargar la partida y, en la ciudad, 20 s quieto, 5 s alejando la cámara al
máximo, 20 s alejado y 5 s girando la cámara. Ventana de unos 50 s:

| Ejecución | FPS medios | 1 % low | 0,1 % low | p99 ms | Peor fotograma | Tirones >2x |
| --- | --- | --- | --- | --- | --- | --- |
| upstream (sin caché en disco) | 60,0 | 48,1 | 33,8 | 18,8 | 38,6 ms | 1 |
| fork, caché vacía | 58,2 | 13,1 | 2,1 | 20,2 | 874,8 ms | 8 |
| fork, caché llena (1) | 59,7 | 33,8 | 14,7 | 21,8 | 131,9 ms | 3 |
| fork, caché llena (2) | 60,0 | 47,7 | 37,2 | 19,1 | 30,6 ms | 0 |

Límites de la comparación, para no sobrevenderla: la simulación no es determinista. Con la misma
partida, upstream entró en el turno de trabajo (interior, cámara corta) y el fork se quedó en la calle
(la cámara alejada enseña más ciudad), así que las filas no son el mismo escenario. Lo que sí se ve
dentro del fork es el efecto de la caché: los picos de 1,8 s al cargar y de 875 ms al girar la cámara
de la primera ejecución no se repiten cuando la caché está llena. Upstream sufre esos mismos picos
cada vez que aparece un efecto nuevo en una sesión. Solo se ha medido a 60 FPS con vsync; faltan
las mediciones sin límite, otros distritos y otro hardware.

## Investigación

- **Idioma:** resuelto (ver punto 2). El XBE PAL no hace falta para jugar; solo sirvió de referencia.
- **Guardado:** ver punto 3.
- **Audio/vídeo:** según `docs/gap-analysis.md` faltan efectos DSP, filtros y envolventes en DirectSound;
  XMV se ejecuta como código recompilado.
- **Rendimiento:** upstream mide 60 fps en distritos a todas las distancias de cámara, 183-278 fps sin
  límite, y paso de simulación por tiempo real (`src/game/hooks.cpp`). Límites ya disponibles en F1:
  30/60/72/120/144/165/240/sin límite; 60 por defecto.
- **Mando:** ver punto 5.

## Pendiente (orden)

1. Compilar referencia sin cambios (`upstream/master`) para comparar rendimiento.
2. Recorrer en castellano: creación del Urb, primer distrito, diálogos, objetivos.
3. Guardar / cargar / reabrir: matriz de pruebas real.
4. Benchmarks por distrito (media, 1% low, percentiles de frame time) upstream vs fork.
5. Mando: DualSense USB, reconexión, ajustes de zona muerta y vibración.
6. `release.bat`: comprobar dependencias del exe (runtime VC++) en Windows limpio.
