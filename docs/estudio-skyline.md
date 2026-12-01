# Skyline Beach (Urbz) como destino nuevo del taxi

Estado: **cerrado 27-nov**, sustituido por `estudio-urbz-mapas.md` (los 12 distritos de Urbz). Solo hay una prueba (`SIMS2_SKYLINE_TEST=1`, `hooks.cpp`, `sub_000452A0`).

## Decisión del usuario (26-nov)
- Debe ser un destino **nuevo**. No se pueden perder los solares 13 ni 14 (casas del modo libre),
  ni el 15 ni el 16 (los suyos: "Mi casa" y el solar donde construyó).

## Lo que hay en los datos
- `levels.arc`: `outer_lot_125th_street` (hash `0xBE48445B`, 0x155 bytes). Tiene el mismo formato
  de 3 secciones que `lot_03`, es decir, es un registro de nivel de Los Sims 2, no de Urbz.
- `models.arc`: modelo `outer_lot_125th_street` (0xA8E37 bytes; un `lot_NN` ocupa unos 0x70000).
  `outer_lot_freeplay_03`, que se descartó, **no** tiene modelo.
- `HouseData` "house 00" apunta a ese nivel. No hay `housepre00`.
- El selector de solares del menú de desarrollo solo ofrece los solares 1–16, así que no carga la casa 00.

## Por qué no vale el 17 tal cual
Prueba 077/078 (`estudio-solar-nuevo.md`): con el solar 17 el juego se cierra (C0000005, `edx`=16),
porque hay tablas de 16. La partida guarda exactamente 16 secciones de solar (tipo 3, de 0x24004 a
0x114004).

## Plan propuesto: "solar 17 virtual" sobre el hueco 14
1. El taxi ofrece una entrada más con `Param[0]` = 17 (`taxi_lot14.py`, el bucle ya llega a 16).
2. Un hook en el evento de viaje (tipo 5, `0xCA8A0`) traduce 17 → 14 y apunta "estamos en Skyline".
3. Mientras se está en Skyline:
   - el hash de nivel (+0x24, `sub_000452A0` desde `0x2EA71`) devuelve `0xBE48445B`;
   - `sub_000A1BD0` devuelve la familia del jugador (no los Newbie);
   - el estado del solar 14 en la partida se **intercambia** con un blob propio de Skyline
     (archivo aparte junto a la partida): se guarda el de los Newbie al entrar y se restaura al salir.
4. Hace falta RE: dónde serializa el motor el solar N en la sección tipo 3 en RAM (entrada y salida).

Alternativa (más cara): ampliar el motor a 17 solares (tablas de 16, formato de la partida).

## Prueba del 26-nov (segunda sesión): qué es `outer_lot_125th_street`
- `SIMS2_SKYLINE_TEST=1` hace que la casa 14 devuelva `0xBE48445B` como hash de nivel. Menú de
  desarrollo → DEFAULT.NGH → Pº de la Arboleda, 14: **carga sin errores**.
- **El hash de nivel solo cambia el entorno de fuera del solar.** La parcela (césped, casa de los
  Newbie, buzón, acera) sigue igual. Sin la prueba se ven la valla y las casas del barrio; con ella,
  mesetas de roca roja de desierto.
- Render del modelo fuera del juego (`render_icons.read_model`, sin la cúpula de cielo de ±1630):
  terreno de 300×300 unidades con rocas, acantilados, un puente o carretera y un plano grande y
  oscuro (agua o suelo sin textura). **No es una ciudad.**
- Urbz tiene 17 `outer_lot_*` (`gasoline_row`, `neon_east`, `kicktail_park`, `diamond_heights`,
  `central_station`, `cozmo_street`, `the_foundry`, `south_side_bridge`, `penthouse`, `mansion`,
  `bonus_apartment_01/02`, `freeplay_01..03`, `125th_street`). Ninguno se llama Skyline.
- La E/S de la partida va directa al fichero (`sub_000A66A0` lee [desplazamiento, tamaño] de la
  ruta `[obj+0x24]`; la carga con CRC está en `0xA7EE0`). El intercambio del hueco 14 se podría
  hacer redirigiendo esa E/S a un fichero aparte mientras se está en el destino nuevo.

## Implementado (26-nov, tercera sesión), sin probar
- Menú de desarrollo y gnomo **desactivados** por defecto (`dev_menu`/`debug_gnome` = false en
  `src/common/game_info.cpp`; se pueden volver a poner en `settings.toml`).
- Taxi: bucle hasta 17 (`taxi_lot14.py`, FIRST/LAST = 15/17), casa 17 = "Skyline Beach".
  Archivos instalados en `assets/DATA`; copia previa en `out/taxi-backup-20261126/`.
- `hooks.cpp`, `namespace skyline`:
  - evento de viaje tipo 5 con 17 → 14 y "se quiere Skyline"; con 14 → "se quiere la casa Newbie";
  - nombre del 17 (`sub_00135090`): la clave "house 16" pasa a "house 17" durante esa consulta;
  - nivel de la casa 14 = `0xBE48445B` mientras se quiera Skyline;
  - familia del solar 14 (`sub_000A1BD0`): la tuya en Skyline; los Newbie si no;
  - intercambio **físico** del hueco 14 de `SaveGame` (0x104004, 0x10000) con `SaveGame.skyline`
    (cabecera `SYKL` + qué hay en el hueco + el otro contenido) en la primera lectura del hueco
    tras el viaje, y nueva firma (HMAC-SHA1, clave cero). Skyline nuevo = hueco 16 de `default.NGH`.
    Gancho nuevo del SDK: `kernel::g_file_transfer_hook` (`files.cpp`).
- Traza: `XBE_SAVETRACE=1` registra lecturas/escrituras de `SaveGame` (desplazamiento y tamaño).
- Copia de la partida antes de todo: `out/save-tests/backup-20261126-skyline/`.
- Riesgos: que el viaje lea el hueco 14 antes de escribir el solar que se deja (lo dirá la traza);
  que el BHAV de viaje use `Param[0]`=17 en tablas de 16; Global[10]=14 en Skyline oculta la casa
  Newbie en el taxi (y ofrece el 17 estando en él).

## Revisión del 27-nov (antes de la primera prueba)
- **Dos errores corregidos** que habrían estropeado la partida: el hueco 14 está en `0x104004` y mide
  `0x10000` (`savegame.py <SaveGame> list`); el código usaba `0xFF004`/`0xF000`, que pisaba el final del
  solar 13. En `default.NGH` (sin prefijo de 4 bytes) el solar 16 está en `0x114000`, no en `0x114004`.
- `Swap` guarda antes una copia `SaveGame.skyline.prev` por si el juego se cierra entre las dos escrituras.
- El enganche del SDK se llama **antes** de cada lectura (`files.cpp:486`), así que el intercambio llega a tiempo.
- VS 18 (MSVC 14.52) se instaló y su STL pide clang 22: `tools/devshell.bat` elige ahora la instalación de
  VS que trae clang (VS 2022, MSVC 14.44, clang 19).
- Copia de la partida actual: `out/save-tests/backup-20261127-skyline/0069006D1352` (sha1 61e2d32b…).
- Pendiente: enlazar `Sims2.exe` (estaba abierto, PID 18568) y la primera prueba con `XBE_SAVETRACE=1`.
- Riesgo sin resolver: si el modo libre usa esta misma partida, la casa 14 podría salir como Skyline
  mientras el hueco tenga Skyline. Mirarlo en la prueba.

## Prueba 116 (27-nov): el intercambio en fichero no sirve
- Al cargar la partida el juego lee **todas** las secciones de golpe (solares 0x24004..0x114004, de
  0x10000 en 0x10000). El viaje no lee ni escribe `SaveGame`: los solares viven en RAM.
- Resultado: entrada 17 en el taxi **sin nombre**; llega a la casa de los Newbie (Betty) con el hash de
  nivel ya cambiado; la familia la devuelve el gancho como la del jugador. La partida no se tocó (sha1 42fe885c…).
- Consecuencia: el intercambio tiene que hacerse **en RAM** (el búfer donde se guarda el solar 14 tras la
  carga) o en la ruta de serialización del solar, no en el fichero.
- El usuario pide ahora estudiar cómo traer **todos** los mapas de Urbz (no solo uno).
- 27-nov: entrada 17 retirada del taxi (copia `out/taxi-backup-20261126` restaurada; la versión con 17 guardada en `out/taxi-skyline-20261127`). El código de `namespace skyline` sigue compilado pero inactivo sin viaje a 17.
- **Corrección del 27-nov (log 118)**: el solar 14 está en `0xF4004` (en la imagen, `0xF4000`). El `0x104004` que
  puse por la mañana es el **solar 15** ("Mi casa"). No llegó a ejecutarse (el intercambio nunca saltó), pero
  queda dicho: solar N = `0x24004 + (N-1)*0x10000` en `SaveGame`, `0x24000 + (N-1)*0x10000` en la imagen y en `default.NGH`.
