# Los 12 distritos de Urbz como destinos del taxi

Estado: **estudio, 27-nov**. Sustituye al plan de "un solo Skyline" (`estudio-skyline.md`, cuya prueba 116
demostró que el intercambio en fichero no sirve: los solares viven en RAM tras cargar la partida).

## Qué hay en los datos (comprobado)
- Disco de Urbz: `X:/projects/urbz-pc/pal/` (`DATA/*.arc`, `DEFAULT.NGH`). Solo lectura.
- `levels.arc` de Urbz: 16 `outer_lot_*` + 2 escenas de crear Sim. `models.arc` de Urbz: modelo para los 16
  (mismo hash que el registro de nivel; hash = `arc.name_hash(nombre)`).
- `quickdat.arc:urbzui` HouseData (0x2C por casa, +0x24 = hash de nivel):

| casa | distrito | nivel |
|---|---|---|
| 01 | Neon East | neon_east |
| 02 | Cozmo Street | cozmo_street |
| 03 | Diamond Heights | diamond_heights |
| 04 | South Side Bridge | south_side_bridge |
| 05 | Skyline Beach | 125th_street |
| 06 | Gasoline Row | gasoline_row |
| 07 | Central Station | central_station |
| 08 | Kicktail Park | kicktail_park |
| 09 | The Foundry | the_foundry |
| 10 | 98th Ave, 3rd Floor | bonus_apartment_01 |
| 11 | Blankwood Towers | bonus_apartment_02 |
| 12 | Darius' Penthouse | penthouse |

  00 y 13–16 son de relleno (mansion, freeplay_01..03: modelos de 7 primitivas).
- Contenido inicial: `DEFAULT.NGH` de Urbz, 12 secciones tipo 3 en `0x14000 + 0x10000*(n-1)` (sin prefijo).
  Tamaños en casillas: 36x36, 26x52, 30x50, 22x52, 30x45, 18x60, 32x36, 22x53, 34x34, 17x16, 20x15, 33x32.
  `lotstate.Lot()` lee los 12. Diferencias con Los Sims 2: cabecera de sección x1 = 6 (8 en Sims 2), ObjM
  versión 0x5B (0x61 en Sims 2); solo 11–33 GUID por solar existen ya en Los Sims 2.
- Registros de nivel: misma familia (los mismos 5 hashes en la tabla) pero otro orden y más entradas; no se
  pueden copiar tal cual.
- Modelos: Urbz MODL v53 → Sims 2 v58 con `modl.urbz_to_s2` (convierte los 16 sin errores, probado en memoria).
  `objport.Porter._model()` ya trae sombreadores (convertidos v20→v22) y texturas.
- **Corrección**: el `outer_lot_125th_street` de Los Sims 2 es un desierto propio; el Skyline Beach real es el
  `125th_street` de **Urbz** (0x82132 bytes, 118 primitivas). `outer_lot_freeplay_03` sí tiene modelo en Los Sims 2.
- La HouseData de Los Sims 2 conserva los nombres de los distritos de Urbz en +0x0C y tiene casas 17–26
  (apuntan a freeplay_03).

## Plan por hitos
> **27-nov, decisión del usuario:** nada de solares virtuales ni de compartir el hueco 14 ("quiero que sean
> entradas nuevas, nada de trucos raros"). El hito 1 pasa a ser **ampliar el motor a 28 solares reales**.
> El código de `vlots` se retiró (copia en `out/vlots-hooks-20261127.cpp.txt`) y el taxi vuelve a 15/16.

1. ~~**Solares virtuales en RAM** (motor).~~ Sustituido por: **28 solares reales**. La partida se describe en una
   tabla estática (`0x324DF0`, entradas de 0x18 = {cuántos, tamaño, desplazamiento, total, etiqueta, etiqueta}):
   cabecera 0x4000, 0x2000, 0x2000, 0xA000; 36 × 0x800 (Sims) en 0x12000; **16 × 0x10000 (solares) en 0x24000**
   (`0x324E68`); 4 × 0x400 en 0x124000 y 4 × 0x400 en 0x125000; total 0x126000. Otra tabla en `0x324EC8`
   (¿plantilla?). Pasar a 28 solares = 0x1C en esa entrada, desplazar las dos últimas, total 0x1E6000, convertir
   una vez la partida del usuario (con copia) y `default.NGH`, y ensanchar todas las tablas de 16 del código
   (inventario en curso). Antiguo texto del hito 1:
   **Solares virtuales en RAM** (motor). Encontrar dónde quedan las 16 secciones tras la carga y por dónde se
   desempaqueta/empaqueta un solar al viajar. Destinos 17..28 usan el hueco 14; cada uno guarda su estado en
   `SaveGame.urbz` cuando el juego guarda. La casa Newbie no se pierde. Prueba con un solar de Los Sims 2.
2. **Entorno**: los 12 modelos de Urbz a `models.arc` (convertidos) + registro de nivel clonado del de
   Los Sims 2 con nombre y hash de cada distrito. Prueba: casa 14 con el entorno de Neon East.
3. **Contenido del solar**: convertidor Urbz → Sims 2 (cabecera, ObjM 0x5B→0x61, GUID → objetos ya portados
   en `urbz.json`, quitar lo que no exista, añadir teléfono del taxi y la familia del jugador).
4. **Taxi**: 12 entradas con el nombre de cada distrito, bucle 15..28.

Incógnitas: qué significan los 5 hashes del registro de nivel; los campos que cambian entre ObjM 0x5B y 0x61.

## Decisiones del usuario
- 27-nov: contenido **como en Urbz** (objetos y edificios originales; lo que falte, por un objeto portado o fuera).
- 27-nov: los **apartamentos** (98th Ave 3rd Floor, Blankwood Towers, Darius' Penthouse) son **casa solo para
  el jugador**: vive allí su familia y nadie más (sin compañeros ni vecinos de Urbz dentro).

## Hito 1, avance (27-nov)
- Cadena de lectura: `sub_000A66A0` (lee `[desplazamiento, tamaño]` del fichero, o de la imagen en memoria
  `0x3CF0A0` con `sub_000A4B80` si `sub_0008A280(ruta) < 0`) → `sub_000A67D0` (CRC y LZSS de la sección en
  `ebx`; tipo 2 usa `sub_000A9A90`). Lo llaman `sub_000A6A80`, `sub_000A6D00` y `sub_000A6F20`.
- Imagen: `sub_000A4B80` lee (eax tamaño, edx desplazamiento, pila: imagen, destino; ret 8),
  `sub_000A4C20` escribe (ebx imagen; pila: origen, desplazamiento, tamaño; ret 0xC; marca +8 = 1),
  `sub_000A48F0` la vacía, `sub_000A4740` pasa de desplazamiento a índice de bloque. Escriben en ella
  `sub_000A70F0`, `sub_000A7550` y `sub_000A7990`.
- **Log 118 (viaje 9 → 15 → 16 y guardado)**: al cargar, `sub_000A4CC0` copia **toda** la partida a la imagen
  (llamadores `0xA4D45` para 0 y 0x4000, `0xA4D1D` para el resto; solar N en `0x24000 + (N-1)*0x10000`, es decir,
  el solar 14 en `0xF4000`). Al salir de un solar se escriben en la imagen la sección global (0x6000), los Sims
  (0x8000) y el solar (llamador `0xA8408`); al entrar se lee el solar de la imagen (`0xA7FB2` lee 0x400 y
  `0xA7FF7` el resto). Guardar copia cada bloque de la imagen al fichero (`0xA51D4`, en orden). El fichero no se
  toca durante el juego.
- **Implementado (sin probar)**: `namespace vlots` en `hooks.cpp`. Los destinos 17..28 se convierten en el 14;
  la lectura del bloque `0xF4000` se sirve con el estado del solar virtual y su escritura se queda en
  `vlots` (la imagen y el fichero conservan siempre la casa Newbie). Al escribir el juego el solar 14 en el
  fichero (guardar) se guarda `SaveGame.vlots` junto a la partida (con `.prev`); al llenarse la imagen desde un
  `SaveGame` se vuelve a leer (desde `default.NGH`, partida nueva: vacío). Clave "house NN" propia para los
  lotes > 16 (`sub_0002E810` las recorta a "house 16"; cadenas en memoria del juego con `mem::AllocSystem`).
- Prueba del hito: solar 17 "Urbz (prueba)" = el solar 16 vacío de `default.NGH` con el nivel `lot_16`.
  Taxi instalado desde `out/taxi-vlot17-20261127` (15..17). Copia de la partida: `out/save-tests/backup-20261127c-vlots`
  (sha1 5e4cac85…; huella del solar 14: 3e203dd9f975, 0x29FA bytes).

## Hito 1, parte 1: la partida con 28 solares (27-nov, noche; **sin probar**)
- `namespace lots28` en `hooks.cpp` + 27 `[[hook]]` en `config/game_pal.toml`. La tabla `0x324E68` pasa a 28
  antes de `sub_000A4650` (envoltorio de `sub_0026F690`): 76 bloques, 0x1E6000 bytes.
- Las 28 tablas de trozos por solar del gestor de partida van en memoria del sistema (`lots28::Table`); las 16
  primeras se copian también en +0x138 por si queda algún lector sin ver. Lecturas: 0xA5C93 0xA5CA3 0xA5EDC 0xA637B
  0xA649C 0xA7E01 0xA8128 y `sub_000A8470` (envoltorio que cambia la base `edi`). Bucles con puntero: 0xA57CD/D7,
  0xA5FC0/C6, 0xA6217/1D, 0xA8E43.
- **Los ganchos sí pueden cambiar las banderas** (`X86_SAVE_FLAGS` antes, recarga después), así que los
  `cmp reg, 0x10` se arreglan con un gancho `after` que pone las banderas de `cmp reg, 28`: 0xA5F0A 0xA84F0 0xA8777
  0xA8E88 (0x11) 0xA8E95 0xA984D 0x6F05A 0x7AEE4 0xA71B4 0xA72B9 0xA6C3F 0xA654C 0xA2B15.
- **Sección de información de solares** (imagen 0x6000, hueco 0x2000, tipo 0, x2 = número de trozos): TATT y
  después SIMI (358 bytes) + HOUS (20/30) de cada solar, en orden y con id 1. La escribe `sub_000A70F0` y la lee
  `sub_000A6A80`, que coge las parejas sin mirar cuántas hay: una partida de 16 solares **no** vale con el motor de
  28. SIMI lleva el número del solar en +32. Con 28 solares ocupa 2.708 bytes comprimida.
- `savegame.py grow` también amplía esa sección (copia la pareja del solar 16 de `default.NGH`, con su número en
  SIMI) y nunca escribe a través de un enlace duro. Probado en copias (CRC, firma, datos viejos intactos).
- Siguiente: que el usuario cargue su partida convertida y viaje entre solares que ya existen (prueba de la
  parte 1); después la parte 2 (claves "house NN", tablas por solar, rangos 1..16, desbloqueos, taxi al 17).
- ~~Riesgo: la imagen crece 768 KB~~: no. `sub_000A4C20` reserva cada bloque a su tamaño escrito (sección
  comprimida), y la sección de información se lee (`sub_000A67D0`, búfer de us + cabecera) y se escribe
  (`sub_000A70F0`, tamaño sumado, compresión limitada a `[desc+0x3C]`) a su medida.
- **Prueba 119 (taxi a Acres de Rockwell)**: doble liberación en el grupo de 16 bytes del asignador pequeño
  (`[0x354044]`: 8 grupos de 0x28 desde +0x08; +4 primer bloque, +8 cabeza de libres, +0xC número, +0x10 tamaño,
  +0x18 cerrojo; liberar = marca `FREE` en +0 y siguiente en +4, en línea en 146 sitios y en `sub_001B6C40`).
  Ciclo en la lista de libres, cabeza = 1; el resto de grupos y las tablas por solar, sanos. Detector para la
  prueba 120 en `PROJECT_STATUS.md`.

## Hito 1, parte 2: el solar 17 alcanzable (prueba 121 compilada el 27-nov, **sin probar**)
Prueba 120 (usuario, 27-nov): partida de 28 solares, viaje en taxi sin cierre y sin ninguna doble liberación
(el detector `poolcheck` sigue puesto). Seguimos. Todo con `[[hook]]` como en la parte 1:
1. **Claves "house NN"** (`0x324440`, 16 punteros a "house 01".."house 16"): tabla nueva de 28 en memoria del
   sistema (0..15 = los originales, 16..27 = cadenas "house 17".."house 28" con `mem::AllocSystem`).
   - `sub_0002E810` (eax = solar 1..N → eax = clave; `ret` simple) y `sub_0002E830` (eax = objeto, solar en
     [eax+0x48]): sustituir enteros (el primero ya tiene envoltorio de travellog; `ctx.esp += 4` al volver).
   - 9 sitios en línea `cmp reg,0x0F / jle / mov eax,0x0F / mov dst,[eax*4+0x324440]`: gancho `after` en el
     `cmp` con las banderas de `cmp reg, 27` y gancho antes de la carga (dst = clave, `on_true` = siguiente):
     cmp 0x2EA7B → carga 0x2EA85 (edi, sig. 0x2EA8C); 0x4A1B4 → 0x4A1C1 (edi, 0x4A1C8); 0x152743 → 0x15274D
     (**eax**, 0x152754); 0x135098 → 0x1350A4 (edi, 0x1350AB); 0x146253 (**cmp esi**) → 0x14625D (edi,
     0x146264); 0x169598 → 0x1695A2 (edi, 0x1695A9); 0x132B50 → 0x132B5A (edi, 0x132B61); 0x134F90 → 0x134F9C
     (edi, 0x134FA3); 0x135363 → 0x13536D (edi, 0x135374).
2. **Tablas por solar sin recorte**: después de 0x2F79D (`mov eax,[eax+0x48]`, lee `0x324300`) eax = min(eax,16),
   como ya recorta el juego en 0x2EB63; antes de 0x7DC14 (cámara de intro `0x324A80`, índice desde 0): si eax ≥ 16,
   eax = 0 como los solares 13–16 y `on_true` = 0x7DC1B.
3. **Rangos 1..16**: `Lots28CmpEdi` después de 0x40809, 0x4083C (solar de inicio) y 0x47287 (mudar familia).
4. **`sub_000A1BD0`** (familia del solar): el original ya trata 13+ por "familia con house == N"; mi gancho del
   jugador que se muda a un solar vacío pasa de 13..16 a 13..28.
5. **Taxi**: `tools/ports/taxi_lot14.py` con `FIRST, LAST = 15, 17` y `HOUSE_NAMES[17] = {"es": "Urbz (prueba)"}`
   (la HouseData del juego ya tiene "house 17", entorno `freeplay_03`); copia antes de `assets/DATA` (la de 15/16
   está en `out/taxi-backup-20261126`). El solar 17 de la partida es ya el solar 16 vacío de `default.NGH`.
6. Sin tocar por ahora: desbloqueos (24 huecos, falla 25–28), listas `MMU_List` (0x145C24/0x145FCB), nombres
   `#freeplayN` (0x484AD: 17+ usa "house%02d") y el bucle de familias de 0xA0F30.
Prueba: viajar al 17 desde el 15/16, que aparezca la familia del jugador, construir, guardar, volver.
**Hecho (prueba 121)**: `namespace housekeys` en `hooks.cpp` (tabla de 28 claves en memoria del sistema;
`sub_0002E810` y `sub_0002E830` sustituidas enteras) y 23 `[[hook]]` en `config/game_pal.toml` (bloque "28 lots,
part 2"): en los 9 sitios, `HouseKeyCmpEax/Esi` después del `cmp` (banderas de `cmp reg, 27`; el `jle` generado
pasa a usar banderas) y `HouseKeyEdi/Eax` antes de la carga; `Lots28ClampLot16` después de 0x2F79D;
`Lots28CamIntro` antes de 0x7DC14; `Lots28CmpEdi` en 0x40809/0x4083C/0x47287; `sub_000A1BD0` 13..28. Taxi 15..17
instalado (idéntico a `out/taxi-vlot17-20261127`). Copia de la partida: `out/save-tests/backup-20261127f-part2`.
- **Log 121/123**: el viaje pide el 17 (evento tipo 5, arg 17) y la carga no acaba nunca (el bucle sigue: hilo de
  dibujo vivo, el resto esperando; F3 en el log 123). Causa: HouseData "house 17".."house 26" tiene +0x24 =
  `outer_lot_freeplay_03` (entorno exterior, sin registro de solar) y +0x28 = `terrain_freeplay_3`; las casas
  13–16 usan `lot_NN` (levels.arc/models.arc, con la parcela) y `floor_grass_green`. `taxi_lot14.py`
  (`HOUSE_LEVELS`) pone en la 17 los de la 16 hasta el hito 2 (prueba 121c). Para cada distrito hará falta su
  propio registro `lot_NN`, no solo el `outer_lot_*`.
- El volcado de F3 (`.guest`) no lleva las pilas de los hilos (0xD0xxxxxx) ni la memoria del sistema (0xB0xxxxxx).
- **Causa real (log 125 + volcado de F3)**: estados del juego en `[0x34A4C8]` ('SIMS', 'MUST', 'LdSc'). 'SIMS' está en
  su fase 19 'CHNG' (cambio de solar), fase 3 `sub_0007B5B0`, **paso 2** (`+0x10`): el paso 1 (`sub_0007A360`)
  pide al gestor de recursos `0x3D3910` el conjunto de datos `housepre%02d` del solar y el paso 2 espera a que esté
  cargado. El disco solo tiene `housepre01`..`housepre16` (`datasets.arc`, ~1,4 MB cada uno): con el 17 espera
  para siempre. `tools/ports/housepre.py` añade `housepre17` = copia de `housepre16` (el nombre va dos veces en la
  cabecera, +0x10 y +0x1F). Orden: `taxi_lot14.py` y luego `housepre.py` (los dos escriben `datasets.arc`).
  Cada distrito de Urbz necesitará su propio `housepreNN` con sus objetos.
- **Log 126**: con `housepre17` la fase llega al paso 8 y espera otra vez: el paso 7 pide `housepre%02d%s` con "b"
  (0x2F9C04) y el paso 9 con "c" (0x2F9C00); los dos faltaban. `housepre.py` copia ahora las tres variantes (el
  segundo nombre de la cabecera está en +0x10+len+5). Los pasos 10–24 no piden más recursos por número de solar.
- Herramienta de diagnóstico: con el volcado de F3 se leen los estados (vector `[0x34A4C8]`; cada estado: lista de
  fases en +0x2C/+0x30, fase actual +0x38, paso de la fase +0x10). Los rangos de modo libre 13..16 (0x47F62,
  0x92B88, 0xA0F60) ya están a 13..28 desde la prueba 121d, y la casa 17 usa el nivel `lot_16`.

## Hito 2: el entorno de Neon East en el solar 17 (28-nov, prueba 122, **sin probar**)
- `+0x24` de la HouseData nombra un `ERLevel` y el modelo del mismo nombre (lo de fuera de la parcela); `+0x28`
  es el sombreador del terreno. Los dos van **dentro de `housepreNN`** (secciones `Models` y `Levels`; la clave
  del nivel es el hash de su nombre, sin cabecera) y también en `levels.arc`/`models.arc`.
- Formato del nivel: cabecera `[u32 tamaño-8][u32 objetos]` y tabla de clases `(hash, u16 versión, u32 cuántos)`
  de `EInstance`, `EStorable`, `EResource`, `EIStaticSubModel` y `ERLevel` (nombres sacados con `arc.name_hash`);
  luego los objetos en ese orden. Urbz: `ERLevel` v5 y orden distinto; Los Sims 2: v6. El lector
  (`sub_001AF020`, vtable `0x3143F8`, clase registrada en `0x1AE450`) salta según la versión del archivo
  (`[0x353D2E]`, casos 0..6), así que **el registro de Urbz entra tal cual**. Los submodelos llevan el hash del
  nivel (`0x3993C77F` = `lot_16`).
- Urbz carga cada distrito con su `housepre01..12` (Neon East: `outer_lot_neon_east` + nivel + ~100 objetos del
  distrito, formato DTST v9 sin cabecera TSTD); de ahí saldrá el hito 3.
- `tools/ports/urbzlots.py` (después de `objport`, `taxi_lot14` y `housepre`): convierte `outer_lot_neon_east`
  (198 primitivas, 54 sombreadores, `Porter._model`), rehace `housepre17` desde `housepre16` cambiando
  `lot_16` por Neon East (modelo y nivel), lo añade a los `.arc` globales y pone en la casa 17 el nivel
  `0x1136A1CE` y el terreno de Urbz `floortile_global_sidewalk_grooves`. Copia de los datos anteriores:
  `out/urbzlots-backup-20261128`; partida: `out/save-tests/backup-20261128-lot17-built`.
- **Prueba 122 (usuario, 28-nov)**: carga; alrededor se ve Neon East (calles, letreros, edificios), pero los
  edificios "flotan" y el suelo de la parcela sale negro. Causa: la parcela es la del 16 (rejillas `Arry`
  0x29 x 0x2B = 41x43 casillas, con relieve), y el hueco de Neon East es para su solar de Urbz (36x36, plano a z = 0;
  los dos modelos tienen la calle a z = 0, eje z arriba). El negro es, casi seguro, el terreno del 16 con el
  sombreador de acera de Urbz. No se arregla a mano: **se arregla con el hito 3** (estado del solar de Urbz).
- `savegame.lot_offsets` acepta ya partidas de 28 solares (`lotstate.py show 17` funciona).

## Inventario de límites de 16 solares (27-nov, barrido del código generado)
Herramienta: `[[hook]] at/call/after` en `config/game_pal.toml` (como la tabla de suelos 72 → 256,
`FloorTableVector`/`FloorTableStore` en `hooks.cpp`): `void f(ctx, base)` después de la instrucción, `bool f`
antes (true = no la ejecuta). Los bucles con `cmp reg, 0x10` **sí** se pueden cambiar: un gancho `after` en el
`cmp` puede reescribir las banderas (ver la parte 1 arriba).

1. **Tabla de la partida**: `0x324E68` {0x10, 0x10000} → 0x1C antes de los constructores globales
   (`sub_0026F690` → `sub_000A4650(0x3CF0A0, 0x324DF0, 8)`; desplazamientos y totales se calculan al arrancar). Gancho
   del SDK: `app::kGame.loaded` (hoy `nullptr` en `src/common/game_info.cpp`). Tamaño nuevo 0x1E6000 (+4 +0x14 en
   el fichero). `sub_00180320` (0x180539) comprueba tamaño = total; 0xA87DA rellena hasta el total. Segunda tabla
   `0x324EC8`/`0x3CF0B8` (4 Sims, versión 7) solo para ficheros viejos (`sub_000A8FD0` en 0xA9121).
   Conversión: `savegame.py <fichero> grow <default.NGH> <salida>` (probado en copias: CRC y firma bien).
2. **Tablas de trozos por solar** en el objeto de 0x218 bytes (vtable `0x2FB900`, `sub_000A5550`, reservado en
   0x12C03): 16 punteros en +0x138..+0x177 (tablas de 0x18 para SIMI/HOUS/Arry/objt/ObjM/DUMP de `0x324DD0`); detrás
   van +0x178 (User/thmb), +0x17C, +0x184 y 36 Sims (+0x188..). **Es el cierre del solar 17** (`sub_000A3DA0` →
   `sub_000A5940` → `sub_000A6330`, 0xA637B `mov eax,[esi+edx*4+0x138]`, edx=16). Usos: índice desde 0 (+0x138)
   0xA5EDC, 0xA637B, 0xA649C; desde 1 (+0x134) 0xA5C93/0xA5CA3, 0xA7E01, 0xA8128, 0xA8470–0xA84D1; recorridos con
   puntero 0xA57CD (liberar, 0x10 en 0xA57D7), 0xA5FC0 (crear, 0xA5FC6), 0xA6217 (vaciar, 0xA621D), 0xA8E43.
   `cmp 0x10`: 0xA5F0A, 0xA84F0, 0xA984D, 0x6F05A, 0x7AEE4. Escribir todos los solares: 0xA8777 (`sub_000A8500`),
   0xA8E88 (`cmp esi,0x11`), 0xA8E95. Desplazamiento del solar = [desc+0x80] + (lot-1)*[desc+0x7C] en 0xA7DEA,
   0xA83BC, 0xA8731 (sale de la tabla: vale tal cual).
3. **Claves "house NN"** (`0x324440`, 16): `sub_0002E810`/`sub_0002E830` (llamadas en 0x111BD8/0x111BE8) y el mismo
   recorte en línea en 0x2EA85, 0x4A1C1, 0x15273A/0x15274D, 0x1350A4, 0x14625D ("MMU_List_N"), 0x1695A2 ("GOL_lot_name").
   Solo modo libre (+12): 0x132B5A, 0x134F9C, 0x13536D.
4. **Otras tablas por solar**: 0x2EB63..0x2EBA5 (recorte a 15) copia de `0x3243C0` (16×8), `0x324300` (16×12) y
   `0x3B97D0` (16 dwords, bss) a [world+0x2E430/434/438]; 0x2F7A0..0x2F83B lee `0x324300` **sin recorte**;
   `sub_0007DAE0` 0x7DC14 lee `0x324A80` ("cam_intro_lotNN_story_part01", 13–16 nulos) **sin recorte**: segundo
   cierre probable (se salta si [0x3BC430] != 0).
5. **Rangos 1..16**: 0x40809/0x4083C (solar de inicio), 0x47287 (`sub_00047260`, mudar familia), 0xA2B15
   (`sub_000A2B10`, info del solar); modo libre 13..16 en 0xA0F54/0xA0F60 y 0x484AD ("#freeplay1-4").
6. **Listas de la interfaz** "MMU_List_0..15": `cmp edi,0x10` en 0x145C24 (`sub_00145910`) y 0x145FCB (`sub_00145CD0`).
7. **Desbloqueos**: categoría 2 = número de solar (0x4081F), 0x18 huecos (`sub_00093DF0`, 0x93E10; empieza en la
   palabra 4, `sub_00093FF0`); 25–28 fallan. Búfer de 0x80 con sitio libre (familia+0xCD8, vtable 0x2FA9A4).
8. **Datos**: HouseData tiene casas 00..26 (0x2C; +0x24 nivel, +0x28 otro hash); faltan 27 y 28. Taxi: bucle a 28.

Sin mirar aún: todos los usuarios de `sub_00093DF0`, quién escribe `0x3B97D0`, el contenido por solar de las
secciones globales (NGBH/NBRS/TATT/FAMI) y cómo `sub_000A8FD0` coloca los bloques de versión 7.

## Hito 3, paso 1: la planta de Neon East en el solar 17 (28-nov, prueba 123, **sin probar**)
- Rejillas (iguales en los dos juegos: cabecera `[0][w][h][tamaño][1]` + RLE por bytes, `u16` con bit 15 =
  repetir el byte siguiente, si no literales; el lector acepta cualquier umbral):
  - Arry 11 = índice de `FloorTile` de `SimsTiles` (0 = sin suelo, 255 = casilla partida por pared diagonal).
    Comprobado con el solar 16: 133/154 = "Striped Macadam II" + "White Stripes H", la calzada del coche.
  - Arry 12, 8 bytes: byte 0 = segmentos de pared, guardados en **las dos** casillas que separa (1 norte,
    2 oeste, 4 sur, 8 este; bits altos = diagonal); bytes 4–7 = papeles (índice de `WallTile`); bytes 1–3
    se copian tal cual. Arry 8 = banderas por casilla (no son alturas), se copian.
  - Urbz → Sims 2 por el hash de textura (`FloorTile` +0xC, `WallTile` +0x8): Neon East se traduce entero;
    sin pareja quedan el suelo 11 (casas 2 y 6), el 59 (6, 9 y 12) y el papel 23 (casi todas).
- **Los objetos de Urbz no entran todavía.** El ObjM lleva una sola versión para todos sus objetos (Urbz 0x5B,
  Sims 2 0x61) y el taxi solo existe como instancia 0x61. El lector de Sims 2 sí ramifica por versión
  (comparaciones con 0x41/0x54/0x57/0x5C en 0xB03F9, 0xBD4A2, 0xC0E0A…; el escritor usa `[0x324C78]` = 0x61),
  pero las instancias 0x5B guardan el tipo en otro sitio (el ancla -3072 de `lotstate` falla en 153 de 311).
  Además, de los 138 tipos de Neon East solo 17 existen en la build: los objetos portados son clones con GUID
  nuevos (0x5A5A…), y el resto (escenario, máquinas, tráfico, controladores de Urbz) no está portado.
- La cabecera de sección se queda la de Sims 2: `sub_000A67D0` solo carga versiones 7 y 8 en +0x14 (Urbz pone 6).
  HOUS solo guarda el nombre de la casa.
- `tools/ports/urbzlotstate.py <SaveGame> <Urbz DEFAULT.NGH> <S2 DATA> <Urbz DATA> <salida> [17:1]`: rejillas de
  Urbz traducidas + los objetos del solar de la partida (coche, taxi, buzón, controladores). Los que Urbz también
  tiene (Destination, move-a-tron, marcador 0x81E6BEF9) van a la posición de Urbz; buzón, papelera y el segundo
  marcador, a la acera x = 2 (tabla `PLACE`). Comprueba que todos quedan en casillas exteriores (relleno desde
  la esquina respetando paredes) y fuera de las casillas de objetos de Urbz.
- Instalado en la partida del usuario (`b62644e8…`); copia anterior `out/save-tests/backup-20261128b-hito3`
  (`bc8dd012…`, la misma que `backup-20261127e`: las pruebas 121f/122 no guardaron). Mismo exe y datos que la 122.
- Paso 2: los objetos de Urbz (portar los que faltan por distrito y convertir instancias 0x5B → 0x61, o crear
  los objetos con el propio juego al cargar el solar).

## Hito 3, paso 2: convertir los objetos de Urbz (28-nov, en curso)
- **Prueba 123 (usuario, 28-nov)**: el 17 sale nivelado, con los edificios de Neon East, vacíos (esperado).
- **Decisión del usuario**: convertir las instancias de Urbz (0x5B → 0x61) y portar los objetos que falten, no
  crearlos desde el juego.
- La instancia guarda, además de la posición, datos del objeto, atributos y el estado de ejecución de su
  comportamiento (árboles de Urbz, que no valen en los clones de Sims 2). Hace falta el esquema completo.
- **Serialización simétrica**: cada clase tiene una función que lee o escribe según el modo del stream
  (`+0xC`: 0 leer, 1/2 escribir/medir; `+0x12` = codificado por campos, `+0x10` = orden de bytes). Ayudantes:
  `sub_000EA620` / `EA6E0` / `EA7D0` = N bytes / cortos / enteros (`eax` destino, `esi` stream, `[esp+4]` N),
  `sub_000EA450` = un campo (tabla de anchos en `0x3CF51C` cortos / `0x3CF53C` enteros, rellenas en ejecución),
  `sub_000EA510` = leer bits. ~430 llamadas en todo el juego. Lectura del ObjM: `sub_000C12B0` desde 0xBCEFD
  (funtor 0xEB0D0, `sub_000EB000` monta el stream y llama al manejador).
- **Prueba 124 (compilada, sin probar)**: `namespace objmtrace` + 7 `[[hook]]` (`SIMS2_OBJMTRACE=1`,
  `out/build/release/prueba124.bat`): mientras se lee un ObjM, cada llamada a los ayudantes con quién llama, N y
  el estado del stream (líneas `objm:`). Con eso salen las funciones de serialización de los objetos; las ramas
  0x5B/0x61 se leen después en esas funciones.
- **Prueba 124 (usuario, 28-nov, log 130)**: 3 lecturas de ObjM, 765 instancias, salida limpia. Tablas de anchos
  leídas del volcado (`.guest` 04.57.06): bytes 2/4/6/8, cortos 5/8/13/16, enteros 6/11/21/32 (con signo).
- **Esquema completo de la instancia** (camino de lectura) en `tools/ports/objm.py`, parametrizado por versión:
  prefijo `sub_000B01F0` (6 enteros + nivel + corto), `sub_000B0290` (locales `n`+cortos, 8 cortos, atributos
  `sub_000B3680` ≥0x57 = máscaras int,int,byte y popcount cortos, corto, pila `sub_000F65B0` = n marcos + tamaño,
  marco `sub_000F59A0` + corto de `sub_000B92A6`, listas `sub_000EB600/EB920/92E30`, ranuras `sub_000B06C0`,
  cola ≥0x1B), clases derivadas `sub_0009AB80` ('OTMX', +6 enteros +corto) y `sub_000E8150` (+lista de enteros), y
  el entero que añade el lector del ObjM tras la vcall +0x270 si versión ≥0x36 (0xBD783).
  `python -I tools/ports/objm.py save <SaveGame>` / `urbz <DEFAULT.NGH>`: cada instancia debe llenar su blob exacto.
- **Resultado**: en la partida (0x61) entran todas salvo 2–8 por solar (Sims y clases especiales); en Urbz (0x5B)
  305 de 311 en Neon East (≈98 % en los 12). **Entre 0x5B y 0x61 no hay ninguna rama de versión en estas clases:
  una instancia de Urbz ya es una instancia 0x61 válida bit a bit.** Fallan en Urbz: el Sim del jugador
  (`0x4DA247C8`, no hace falta) y 5 por solar de una clase derivada sin identificar (árbol 0x1000, 32 locales,
  ~500 bits más; en Neon East ids 3, 39, 194, 196, 202).
- **Pero los objetos portados son el modelo de Urbz sobre la conducta de un objeto base de Sims 2** (`base` en
  `urbz.json`): atributos, locales y pila de la instancia de Urbz no valen para el clon. Plan: por cada objeto de
  Urbz con clon, copiar una instancia de su base de algún solar de Sims 2 (plantilla) y ponerle la posición de
  Urbz. Hay plantilla para todas las bases menos `drinkbar_contemporary`, `electronics_vending_hotdog` y
  `seating_sofa_loveseat_groovy`. Los 17 tipos con el mismo GUID en los dos juegos: plantilla de Sims 2 también
  (los controladores ya los trae el 17).
- Neon East: 138 tipos; 54 por nombre tienen clon (`urbz.json`), 17 están tal cual. Sin portar: pachinko,
  dancemachine, ravetower, rejillas y alcantarillas, contenedores, máquina de periódicos, bocas de riego, escaleras
  del metro, `transition_cas_neon_east`, tráfico, caja registradora, puerta del portero, `job_sushi_whizz`, XAM,
  `unlock_system_*`, `efx_vip_neon_east` y 8 sin nombre. `tools/ports/objnames.py` = GUID → ResFile.
- Siguiente: (1) campos de orientación y de enlace entre piezas (multicasilla, puertas/ventanas en pared)
  comparando instancias; (2) GUID de Urbz → GUID del clon por pieza (el clon no lleva el nombre del modelo:
  buscar en `objport.py` cómo nombra el ResFile); (3) ids nuevos y escritor; prueba 125.

### Cierres de las pruebas por grupos (logs 154–160) y prueba 125
- Todos: `C0000005` escribiendo en `0xD01BFEB0` en el hilo 2C (cargador, pila de 0x10000 pedida en 0x1D775E;
  `sub_001E7250` arg 2 = tamaño), es decir, **desbordamiento de pila** (guarda en D01B0000..D01C0000), con
  comportamiento ejecutándose al cargar (marcos `sub_000F59A0`). Todos los grupos cerrados llevaban la mesa
  `table_neon_2x1` (base `table_desk_normal_2x1`); las sillas solas cargaban.
- Causa: el conversor tomaba solo el primer GUID de cada ResFile (`resfile_guid`), así que de un objeto
  multicasilla entraba solo la pieza principal, y la plantilla (de un solar jugado) traía ids de su solar:
  `fr*.a` = su propio id, `slot*.b` = lo que había encima de la mesa (otros objetos del solar 17 al copiarla).
- Campos multicasilla (otmx): la pieza secundaria lleva `ot_s` = id de la principal y `ot_a`/`ot_b` =
  desplazamiento en casillas respecto a ella (`ot_d[0]` = 1); la principal no apunta a las demás. La última
  ObjDefinition del ResFile (p. ej. `03954CF1`) no tiene instancia. Los clones numeran sus piezas seguidas
  (`5A5A06A1..06A3`), en el mismo orden que Urbz y que la base.
- Instancias sin jugar (`assets/default.NGH`): `fr.a` = 0, una pila de un marco, `objm_word` = 0x1FFFF/0x9FFFF.
- `urbzlotstate.py` paso 2 nuevo (`clone_piece`): plantillas primero de `default.NGH`; todas las piezas de cada
  objeto (o ninguna); `fr*.a` → id nuevo, ranuras vacías, `ot_*` de Urbz con `ot_s` traducido; comprueba que el
  clon se lee. Neon East: 121 instancias (67 objetos). Fuera: puertas, cuadros de pared y 3 sin plantilla.
- **Prueba 125 instalada, sin probar**: mismo exe; partida = `backup-20261128b-hito3` + paso 2 nuevo
  (`out/save-tests/backup-20261128ag-prueba125`, sha1 `8a1badd9bf43…`; la anterior en `pre-125-20261128`; salida
  del conversor en `out/save-tests/prueba125-urbzlotstate.txt`).

### Prueba 126 (29-nov): Neon East completo, **sin probar**
- **Datos del objeto** (`od{k}`, numeración SimAntics, comprobada en Neon East): `od1` dirección (0/2/4/6),
  `od5` adyacencia a pared, `od11` id del propio objeto, `od26` objeto que sostiene, `od29` habitación. El clon
  guardaba los de la plantilla: 77 de 121 piezas de la 125 miraban hacia otro lado y las 121 llevaban el id de la
  plantilla (probable causa de que los cuadros "flotaran"). `clone_piece` toma ahora 1/5/29 de Urbz, pone
  `od11` = id nuevo y `od26` = 0.
- **Plantillas de reserva**: (1) una hermana de la familia con las mismas piezas (`seating_sofa_loveseat_groovy`
  ← `_romantic`, `drinkbar_contemporary` ← `drinkbar_saloon`); los árboles semiglobales (0x2000+) tienen el
  mismo número en los dos juegos. (2) La propia instancia sin jugar de Urbz si cada árbol privado de su pila
  tiene en el BHAV de la base de Sims 2 los mismos argumentos, locales y versión (`fr.cb` = versión del BHAV):
  la expendedora de perritos (0x1000: 4 args, 1 local, v13 en los dos).
- **Cierre de las puertas** (logs 134, 144–146, volcado 06.20.35): `sub_00034380` (pieza de pared de
  `sub_00032D20`) busca el objeto de la casilla con componente de recorte y escribe el recorte en su dibujable
  (`[vbase+0x48]` = `sub_00099BB0`, luego `[eax+0xC]`); para el clon de puerta el dibujable es nulo. Causa sin
  aclarar (los recursos del clon están instalados; esqueletos distintos: `door_plain_door/_frame` frente a
  `door_neon01/02/_frame` y `door_japanese` sin articulaciones). `namespace wallcut` (2 ganchos en 0x34537 y
  0x34776 → 0x347A5): salta la escritura y lo anota (`wallcut:` en el log).
- Resultado: 169 piezas, 94 objetos, ninguno fuera (puertas 30 piezas, ventanas 44, 4 cuadros). Partida
  `out/save-tests/backup-20261129a-prueba126` (sha1 `26833c20ae27…`), la anterior en `pre-126-20261129`, salida
  en `out/save-tests/prueba126-urbzlotstate.txt`, `out/build/release/prueba126.bat`.

### Prueba 127 (29-nov): tanda 8 de Urbz, Neon East con 120 objetos, **sin probar** (sustituye a la 126)
- **Tanda 8** (`urbz.json`, GUID 0x5A5A1081…, `zzzzzf_`, ResFile 899–911): pachinko → `electronics_arcade_01`
  (`first_texture`: sombreado de 3 texturas), máquina de baile → `electronics_stereo_djbooth`, puerta del portero →
  `door_plain`, contenedor sin fondo → `trashcan_outdoor_bottomless` y boca de riego → `scenery_fire_hydrant`
  (`lead_only`), alcantarilla y rejillas → `scenery_sewer_grate`, rave tower / sushi / contenedor →
  `placeholder_box_3x3/2x3/1x2` (decorado que no se atraviesa), escaleras del metro → `scenery_wall_western_01`,
  periódicos y caja → `art_sculpture_contemporary`. Textos es/en propios. `objport --only` sobre `assets/DATA`
  (`out/objport-build41-urbz8`, log `.log`); copia previa de los 9 .arc en `out/data-backup-pre-build41`.
  **No usar `test.ps1 install`**: rehace como enlaces al PAL lo que no está en la carpeta (perdería los hitos 1–2).
- Fuera a propósito (sin sentido en Sims 2): `transition_cas_neon_east`, `efx_vip_neon_east`, `electronics_xam`,
  `xam_messenger`, `unlock_system_*`, `scenery_traffic_neon_east_cars` y los 6 sin nombre (uno es el Sim).
- `fr.cb` **no** es la versión del BHAV (cambia entre instancias del mismo objeto). El árbol de arranque de una
  instancia sin jugar va por familia: `scenery_*` 0x2001 (1 local), `art_*` 0x2005, `window_*` 0x2008, `rug_*`
  0x2006, estéreos 0x2018; `placeholder_box_*` su 0x1000 (4 args, 1 local).
- Conversor: `lead_only` (solo la pieza principal sobre base de 1 casilla, cualquier clase), `template` (donante
  sin jugar con las mismas piezas) + `start` [árbol, locales], emparejado de piezas principal↔principal y luego las
  que tienen instancia (la pieza sin instancia cae en otro sitio del ResFile en cada juego), e81 (Sims 2) ↔ otmx
  (Urbz) en puertas.
- 232 piezas, 120 objetos, ninguno fuera; `od11`/`od26` comprobados en las 232. Partida
  `out/save-tests/backup-20261129b-prueba127` (sha1 `933c72e06fbd…`), `prueba127.bat`, mismo exe que la 126.

### Prueba 128 (29-nov): Neon East con 149 objetos, **sin probar** (sustituye a la 127)
- **Prueba 127 (usuario)**: no se cuelga (log 161 limpio, ni un `wallcut:`), pero faltan objetos y texturas.
- Recuento de las 311 instancias de Urbz (script de auditoría: nombre por GUID + lista de colocadas del
  conversor): faltaban 79. El paso 2 solo convertía objetos con clon (`zzzz*_`), así que **los de igual GUID en
  los dos juegos no entraban nunca**: 14 `lamp_wall_japanese`, 6 `plumbing_toilet_stall` (12 piezas), 2
  `plumbing_sink_floor_public`, 3 `trashcan_interior_stainless`, 1 `electronics_vending_drink`. También faltaban
  `art_floor_ad_eyetoy_02` (3 piezas sobre base de 1) y el armario CAS `transition_cas_armoire_neon` (2x2, 5
  piezas, sobre `transition_cas_dresser_groovy` 2x1, 3).
- `urbz.json`: `same_guid` (lista de nombres: el propio objeto de Sims 2 con plantilla de Sims 2 en la posición de
  Urbz), `lead_only` en el anuncio, `pieces` {GUID de Urbz: índice de pieza de la base} en el armario (principal +
  la de (0,-1); las otras 2 casillas quedan fuera).
- `urbz_template_ok` ya no compara `fr.cb` (varía entre instancias sin jugar del mismo objeto en `default.NGH`):
  ahora árbol, args y locales iguales y `fr.i` = 0. Con eso entra la máquina de bebidas (sin plantilla en Sims 2).
- Siguen fuera: los 5 de clase derivada (ids 3, 39, 194, 196, 202) son **Sims NPC de Urbz** (GUID sin ResFile,
  32 locales), el Sim del jugador, los sistemas propios de Urbz, controladores (el 17 trae los suyos), las piezas
  secundarias de los `lead_only`. `stereo_speakers_music_controller` y `zz_move_a__tron` tampoco.
- Texturas: el entorno (37 sombreadores de Urbz) y las tandas convierten todo, sin avisos; sin pista estática.
- 268 instancias, 149 objetos. Partida `out/save-tests/backup-20261129c-prueba128` (desde `backup-20261128b-hito3`;
  la anterior, con el autoguardado del viaje de la 127, en `pre-128-20261129`), salida en
  `out/save-tests/prueba128-urbzlotstate.txt`, `prueba128.bat`, mismo exe y datos que la 127.

## Hito 4: los vecinos de cada distrito (29-nov, en curso)
**Decisión del usuario (29-nov):** después de los objetos, los Sims del distrito; nada de los sistemas propios de
Urbz (CAS, XAM, desbloqueos, tráfico, efectos VIP). Plan: la familia del distrito vive en su solar (Neon East = 17)
y la del jugador llega de visita, como en los solares de historia 1–12.

**Motor (compilado, sin probar):** `UrbzStoryLot` (tras `cmp eax, 0xD` en 0x7AA53 al cargar y 0x7B90D al viajar)
manda por el camino de historia los solares 17–28 que tengan familia propia (`ResidentFamily`: casa == solar e id
distinto del del jugador `[0x3BC294]`), y el gancho de `sub_000A1BD0` devuelve esa familia para el solar.

**Qué es un Sim en la partida** (sección global, tipo 1; mismo esquema en los dos juegos, versión 0x61 / 0x5B):
- `FAMI` (familia), `NBRS` (un registro por vecino), `User` (una ficha por GUID). En Urbz **ningún** Sim tiene
  conjunto `sim_XXXXXXXX` en `datasets.arc` (se montan con las piezas de Crear un Sim de su `User`); en Los Sims 2
  52 de 58 lo tienen, pero Edna, Jenn, Jeffery, Bill, Lance y Gunter no, así que no hace falta.
- Las secciones tipo 2 (0x80C bytes, una por Sim) solo las tienen los Sims de familias jugables (bit 0x4000).
- **Neon East = `FAMI 0x0008` de Urbz** "#house 01" (casa 1, 21.523 §): Mazuiko Jackson `4E29542A`, Professor
  Chewy `3FAAE00A`, Venus Moonflower `2B37C328`, Loop D. Loop `B5FFD72B`, Sara Tonin `B394A42F`. Cuatro GUID son
  en Los Sims 2 otros personajes (Billy Fantoche, Desdentado Julio, Leonardo Liu, Gilda Gelda): GUID nuevos.

**Formatos** (informe del agente, comprobado byte a byte en las dos partidas; todo LE, sin alinear; cabecera
`[u32 flags][u32 versión][etiqueta]`; cadena C = bytes + NUL y relleno a par; UTF-16 = relleno a par, `FE FF`,
caracteres, `00 00`, relleno a par):
- `NBRS` (lector `sub_00049010` → lista `sub_00049360`, registro `sub_0009DE30`, objeto 0x1B8): `u32` nº de huecos,
  y cada hueco `u32 presente` (0 = vacío, nada más); si está: `u32 subver` (4), cadena C nombre (`template_person`),
  `u32 0`, `u32 PersonMode` (8 en Sims 2, 7 en Urbz), `i16[80]` datos de persona si PersonMode ≠ 0 (personalidad en
  [2..7], habilidades en [9..18]), `f32[16]` + `f32[16]` (necesidades), `u16 id de vecino`, `u32 GUID`, `i32 -1`,
  `u32 n` relaciones × {`u32 presente`, `u32 id del otro`, `u32 k`, `i32[k]`}; **solo Sims 2 (v ≥ 0x5E)**: `u32 0`,
  20 × {`u16 árbol`, `u16 b`, `u16 c`, `i16 entrada`} (deseos/miedos, −1 = vacío) e `i32[7]` activos. Registro típico
  526 bytes en Sims 2, 334 en Urbz.
- `FAMI` (`sub_00092B00`; extendida `sub_000E7590` para las jugables): `i32 casa`, `u32 secuencial`, `i32 dinero`,
  `u32` +0x18, +0x1C, +0x30, `u32 n` + `GUID[n]`, nombre UTF-16 (`house01`, `freeplay1`; en Urbz `#house 01`). Las
  jugables añaden `INV` y bloques fijos (Urbz tiene otro diseño de esa parte).
- `User` (carga `sub_000B9430` → `sub_000BB060`, cuerpo `sub_00184710`; guarda `sub_000B97B0`, siempre en formato
  `FEED`; validador con nombres de campo `sub_00184C50`): GUID en +0x0C. **Sims 2**: `u16 0xFEED`, `u8 subver`
  (1 = PNJ de historia con `sim_XXXXXXXX`, 2 = familias jugables; la 2 añade un byte), nombre y apellido (32 × u16
  cada uno, 0x13 y 0x53), y en 0x93: sexo, tipo de cuerpo (0–2), piel (0–10), gafas + textura, cara, pelo +
  textura, variante de accesorio (0–3), pelo bajo sombrero, torso interior/medio/exterior (pieza, textura y estilos),
  parte de abajo (pieza, textura, estilo), zapatos + textura, caña de bota, maquillaje/barba, sombrero (pieza,
  textura, estilo), cinturón + textura, 2 banderas de accesorios, ranura 25, pulsera + textura, collar + textura,
  8 morfos f32 en 0xBF (torso, brazos, piernas 0–2 def. 1; cabeza 0–7 def. 3; ojos, nariz, labios, barbilla 0–3
  def. 1), 3 tatuajes, bandera +0x104 en 0xE2 (1 en los PNJ con conjunto precocinado: salta la textura de piel
  `{af|am}_sk_…`; 0 en los jugables), 5 rasgos de personalidad 0–10 (suman 25) y aspiración 0–11; con subver 2,
  estilo de pulsera. Los índices apuntan a `CreateASim:Sim::SimPartsS2C[sexo]` (+0x00 maquillaje/barba, +0x04
  tatuajes, +0x08/0x0C/0x10 torso interior/medio/exterior, +0x14 abajo, +0x18 zapatos, +0x1C caras, +0x20 pelo,
  +0x24 sombreros, +0x28 cinturones, +0x30 gafas, +0x38 collares, +0x3C pulseras); cada "textura" es el índice
  en la lista de colores de la pieza. **Urbz** (245 bytes): sin `FEED`, nombres en 0x10/0x50, y en 0x90 sexo,
  subcultura, tipo de cuerpo, 11 piezas (gafas, cara, pelo, torso, calcomanía, abajo, zapatos, barba, sombrero,
  aro de labio, cinturón), 11 colores (piel, pelo, torso, ?, abajo, zapatos, ?, ojos, ?, ?, sombrero), `u8 0`,
  13 morfos, 11 piercings/joyas y 12 tatuajes; índices en `Sim::SimParts[sexo]`. Sims 2 lee una ficha Urbz por
  su camino antiguo, pero solo guarda nombres y sexo (y el nombre empieza por U+FEED): hay que escribir `FEED`.
- Al cargar, si el GUID está en la tabla de nombres `0x3BC380`, el juego toma de ahí nombre y apellido.
- `urbzui:RelationshipTable` (`quickdat.arc`, 0x18 por personaje): GUID, hash de `npc_thumb_<nombre>`, hash de
  `npc_bigthumb_<nombre>` (`textures.arc`), y biografía, nombre y apellido (huecos de texto). Urbz tiene las 5 filas;
  las biografías hablan de sistemas de Urbz ("Enseña: …", "Participa en: …").

### Hito 4: aspecto de los 5 vecinos en el catálogo de Sims 2 (29-nov)
Todas sus piezas ya están en `CreateASim:Sim::SimPartsS2C` (port de CAS): pelo, zapatos, gafas y barbas por el hash
del nombre del modelo de Urbz; los torsos y las partes de abajo horneados por su textura `uzc_<nombre>_ti[_c0]` y
`uzc_<nombre>_<pants|skirt_sr|skirt_ln>[_c0]` (9 colores = los 9 tintes de Urbz, el color de la ficha Urbz es el
índice). Índices de Sims 2 (scripts en `out/hito4-re/`: `uzuser.py` decodifica las fichas Urbz, `s2map.py` busca):

| Vecino (sexo) | pelo | arriba (colores) | abajo (tipo, colores) | zapatos | gafas | barba |
| --- | --- | --- | --- | --- | --- | --- |
| Mazuiko Jackson (M) | 25 (`af_hh_npc_sushi`; su sombrero es el mismo modelo) | 22 (1) | 27 (falda corta, 9) | 28 | — | — |
| Venus Moonflower (M) | 24 | 21 (1) | 26 (pantalón, 9) | 27 | 34 | — |
| Sara Tonin (M) | 50 | 39 (9) | 42 (falda corta, 9; color 6) | 42 | 31 | — |
| Professor Chewy (H) | 57 | 38 (9) | 50 (pantalón, 9) | 53 | 26 | 34 |
| Loop D. Loop (H) | 58 | 37 (9; color 1) | 49 (pantalón, 9) | 52 | 27 | 35 |

- Piel de Sims 2 (`sub_00188430`): `char[11][16]` en 0x2F5078 = caucasian, asian, brown, darkbrown, pale, alien,
  y 6–10 otra vez las cinco con sufijo `0x313238` (¿`_old`?); tipo de cuerpo 2 añade `_buff` (0x313240). Piel de
  Urbz de los 5: 1, 0, 1, 1, 3 (falta el orden de la tabla de Urbz).
- Cuerpo Urbz (pecho, cintura, brazos, muslos, gemelos, 0–4, normal 1): Mazuiko 4, Venus 1, Sara 1, Chewy ~0,7,
  Loop 2,2 → morfos torso/brazos/piernas de Sims 2 (0–2, normal 1): tramo [0,1]→[0,1] y [1,4]→[1,2]. Cara:
  dejar los de Sims 2 por defecto o 1 + valor/2. Sin joyas, tatuajes ni cinturón (no portados).
- Ficha nueva: formato `FEED` subver 2, bandera +0x104 = 0 (no tienen conjunto precocinado), cara 0, personalidad
  de su `NBRS` de Urbz (normalizada a 25; comprobar el orden con un Sim jugable de Sims 2), aspiración por decidir.

**Quién crea a los Sims al cargar (informe del agente, 29-nov):** no lo hace el C++ sino el árbol
`scenario_sg` 0x2032 "Sub - Create and Place Players" (llamado desde "Function - Load" de `generator_scenario_sp`).
Su instrucción 1 (@0xAC99E en `edithtre.arc`, literal 0x0C en 0xAC9A4) mira `Global[0x0A]` (= número del solar,
puesto por `sub_000A2D50` en 0xA2F34; `Global[9]` = id de la familia del solar):
- **> 12 (libre):** recorre los vecinos y, si el dato 1 del vecino = 1 (miembro de la familia del solar,
  `sub_000A1980` caso 1 en 0xA1A3F), lo crea (primitiva 0x2A con 0x04, `sub_000C7100`) si no está (dato 0 = 0) y lo
  pone junto al objeto GUID 0xCED26913; los que no son de la familia pasan por 0x2049 "Sanity Check Neighbor".
- **≤ 12 (historia):** solo crea a los dos Sims del jugador (datos [4] y [0x13] del barrio) y a otro de su familia,
  junto al cartel del taxi (GUID 0xCD4ABF55); los residentes vienen del ObjM del solar.
- `cmp eax, 0xD` (0x7AA53/0x7B90D) solo da al jugador casa = solar (`sub_000A2400`); el árbol no lo ve.
- En los de historia `sub_000A2D50` (0xA2FD0–0xA3064) borra personas con dato 0x3D (id de familia) = 0 y dato
  0x43 ≠ solar.

**Consecuencias para el 17–28:** van siempre por la rama libre, así que **el motor crea a los residentes de Urbz**
sin ponerlos en el ObjM (hace falta su `NBRS` y que el GUID del `FAMI` sea el de su ficha). Pero **los viajeros del
jugador no aparecerían**: falta un gancho en `sub_000A1980` caso 1 (0xA1A3F) que devuelva 1 también para los miembros
de la familia del jugador `[0x3BC294]` en un solar 17–28 con familia propia (como hace `sub_00096680`); saldrán junto
al objeto 0xCED26913, no en el taxi. Dar a los residentes el dato de persona 0x3D = id de su familia. Comprobar que
el 17 tiene una instancia de `generator_scenario_sp` (viene del 16; la prueba 121f creó allí al Sim del jugador).

**Conversor implementado** (`tools/ports/urbzsims.py`): GUID nuevos `0x5A5C0001..5` para los 5; `FAMI` base id
libre (0x0011), casa 17, secuencial 63, dinero 21.523, nombre `house17`; 5 `NBRS` (ids nuevos tras el mayor, modo 8,
personalidad e intereses de Urbz, necesidades por defecto, sin trabajo ni relaciones); 5 `User` `FEED`.
Con `--data-out <dir>` también añade a `quickdat.arc` las cinco filas `RelationshipTable`, con textos de los 20
idiomas y la biografía narrativa (sin el segundo párrafo de actividades de Urbz), copia las 10 miniaturas desde
`textures.arc` y genera `index.ind`. Esta salida es separada de `assets/DATA` para no modificar los datos
instalados de forma implícita.

### Prueba 129 (29-nov): los vecinos de Neon East en el solar 17, **sin probar**
- **Motor:** gancho `UrbzTraveller` en 0xA1A57 (`sub_000A1980` caso 1, antes de `family->+0x24`): en un solar
  17–28 cuya familia no es la del jugador, un Sim de la familia del jugador cuenta como de la familia del solar,
  así que el árbol 0x2032 también crea a los viajeros (junto al objeto 0xCED26913; el 17 lo tiene, y el cartel
  0xCD4ABF55). Log: `urbzlot:`.
- **Datos:** `tools/ports/urbzsims.py <SaveGame> <Urbz DEFAULT.NGH> <salida> [distrito] [--data-out <dir>]`
  (tabla `DISTRICTS`). La opción `--data-out` escribe `quickdat.arc`, `textures.arc` e `index.ind` con las
  miniaturas y los datos de relación; hay que instalarlos aparte para la prueba en juego.
  Escribe `FAMI 0x0011` `house17` (casa 17, secuencial 63, 21.523 §, +0x18 de Urbz, +0x30 = 1), 5 `NBRS`
  (vecinos 75–79, plantilla Gilda Gelda / Desdentado Julio por sexo; dato 0x3D = 0x11, 0x41 = sexo, intereses
  [46..55] y [76..79] de Urbz × 100, sin trabajo ni relaciones) y 5 `User` 59–63 (FEED subver 2, GUID
  `0x5A5C0001..5`, plantilla Clarice / Winston). Índices de ropa buscados en el catálogo (salen los de la tabla).
- **Ficha FEED (desplazamientos en el archivo, lector `sub_00184710`):** 0x93 sexo (0 M, 1 H), 0x94 cuerpo,
  0x95 piel (mismo orden en Urbz: caucásica, asiática, morena, oscura, pálida; comprobado por los hash del
  código de Urbz), 0x96/97 gafas, 0x98 cara, 0x99/9A pelo, 0x9B variante, 0x9C pelo bajo sombrero, 0x9D–A0
  camiseta interior (pieza, color, 2 estilos; 0/2 = manga larga, como Felicidad con `af_ti_baseball_long`),
  0xA1–A5 media y 0xA6–AA exterior (0 0 0 0 3 = nada), 0xAB–AD abajo (pieza, color, hueco 0 pantalón,
  1 falda larga, 2 corta), 0xAE–B0 zapatos, 0xB1 barba/maquillaje, 0xB2–B4 sombrero, 0xB5–BE resto, 0xBF 8 morfos,
  0xDF tatuajes, 0xE2 bandera de conjunto, 0xE3 rasgos en orden [extrovertido, amable, juguetón, pulcro,
  activo] (comprobado con 15 Sims contra los datos 6, 2, 5, 7, 3), 0xE8 aspiración, 0xE9 estilo de pulsera.
- **Personalidad:** en Urbz solo Mazuiko tiene (normalizada a 25: 8 1 7 3 6). Las otras 4, sacadas de su
  biografía de Urbz (amable, activo, juguetón, extrovertido, pulcro): Venus 3 5 9 8 0, Sara 0 7 6 5 7,
  Chewy 2 10 8 4 1, Loop 4 6 5 9 1.
- `NBRS`: el nombre va con su relleno tal cual (el byte de relleno no siempre es 0). La sección global cabe en su
  bloque de 0xA000 (0x8004–0x12004); `slot_end` paraba en restos de una escritura anterior.
- Partida instalada; copia en `out/save-tests/backup-20261129d-prueba129`, salida en
  `out/save-tests/prueba129-urbzsims.txt`. Lanzar `out/build/release/prueba129.bat`.
- **Validación local del port de relaciones:** cinco GUID nuevos, nombres y biografías EN/ES, las diez miniaturas,
  CRC/firma de la partida y recuentos del índice comprobados; la segunda ejecución es byte-estable. La salida
  está instalada en `assets/DATA`; copia previa de los tres archivos en
  `out/save-tests/backup-20261129e-relationship-data` y salida reproducible en
  `out/save-tests/prueba129-relationships-20261129`.
- **Pendiente:** probar la 129 en juego (no se ha iniciado); confirmar que residentes, viajeros, nombres,
  biografías y miniaturas se ven correctamente.

### Solar 18, Cozmo Street (29-nov): pasos 1–2 preparados localmente
- El catálogo Urbz no tenía tres entradas que necesitan las rejillas de los distritos: suelos 11 y 59 y
  pared 23. `objport.py --tiles-only` ahora puede seleccionar índices concretos y conserva la fila de
  `SimsTiles` aunque el recurso gráfico ya exista; el manifiesto añade solo esos tres. Resultado:
  170 `FloorTile`, 248 `WallTile`; el papel 23 usa `wallpaper_wiseguy_brick_brown`, cuyo hash no es una
  textura, pero cuyo shader sí existe.
- `urbzlotstate.py` convirtió el solar 18 desde la casa 2 de Urbz: rejillas 26×52, manteniendo el CRC y
  la firma. Los marcadores de taxi 2 y 70 se recolocan en casillas exteriores libres. Paso 2 usa ahora las
  dimensiones reales del lote (antes asumía 36×36, válido solo para Neon East): añade 121 instancias
  (101 objetos) y todas las 155 instancias ObjM parsean. Se omiten siete grupos aún incompatibles
  (plantillas con listas de objetos o una clase Urbz distinta).
- `urbzlots.py` generó `outer_lot_cozmo_street`, `housepre18` y sus recursos. Las tablas de 21 bytes
  compartidas son idénticas entre juegos; las variantes del solar conservan su tabla e importan sus tres
  shaders hijos. Las tablas compuestas de 41 y 86 bytes conservan su estructura y convierten sus hashes
  de shaders hijos. Todas las referencias del modelo resuelven. **Pendiente validar estos formatos y el
  solar en el juego.**
- Salidas: `out/hito4-cozmo-tiles-stage`, `out/hito4-cozmo-env-stage`,
  `out/hito4-cozmo-final-stage` (catálogo y entorno integrados),
  `out/save-tests/prueba130-cozmo-grid` y `out/save-tests/prueba130-cozmo-step2`. La salida integrada
  se instaló en `assets/DATA` tras respaldar los siete archivos en
  `out/save-tests/backup-20261129f-pre-prueba130-data`.
- La partida activa del HDD sigue siendo la prueba 129; no se modificó. La 130 quedó en una copia
  independiente del HDD y se puede iniciar con `out/build/prueba130/prueba130.bat`.
- **Primera prueba manual de viaje:** al entrar en Neon East (solar 17), el Sim controlable pasó a ser una
  mujer con gorro rosa y otra identidad. El jugador guardado es Manuel Pérez (GUID `4DA247C8`); la partida
  aislada conservó el mismo hash que antes del viaje, así que el cambio no se persistió. En el log no aparece
  la traza de `UrbzTraveller` que confirma al jugador como viajero. Se añadió diagnóstico acotado y condicionado
  por `SIMS2_TRAVELLOG` a `UrbzStoryLot` y `UrbzTraveller`; el motor se recompiló y se copió solo a
  `out/build/prueba130`. Salida de la partida tras la prueba:
  `out/save-tests/prueba130-cozmo-after-play-20261129`. Pendiente repetir Neon East y analizar esas trazas;
  Cozmo 18 aún no se ha probado.
