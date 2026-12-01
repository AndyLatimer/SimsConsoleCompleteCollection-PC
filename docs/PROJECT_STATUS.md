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
| Contenido de Urbz (muebles, suelos, paredes, Crear un Sim) | **Datos principales del juego** (build33 desde el 21-nov) | `docs/estudio-port-objetos.md`; muebles bien, pelo pasable; ropa por proyección **dada por buena por el usuario (build32, 21-nov)**; tandas 6 (36 objetos) y 7 (19) y pelo de una textura a resolución completa, **sin probar en el juego** |

## Retomar aquí (27-nov): los 12 distritos de Urbz como solares 17–28 reales
- Plan, decisiones del usuario e inventario de los límites de 16 solares: `docs/estudio-urbz-mapas.md`.
- El usuario **rechazó** los solares virtuales (compartir el hueco 14): tienen que ser entradas nuevas de verdad.
- **Parte 1 hecha, sin probar (27-nov, noche)**: la partida tiene 28 solares (`namespace lots28` en `hooks.cpp`,
  27 `[[hook]]` en `config/game_pal.toml`; detalle en el estudio). Compilado en `out/build/release`.
- **Partida del usuario convertida** con `savegame.py grow` (0x126018 → 0x1E6018 bytes, CRC y firma bien). Copia de
  la de 16 solares: `out/save-tests/backup-20261127d-lots28`. El motor nuevo no lee partidas de 16 solares ni el
  viejo las de 28.
- `assets/default.NGH` y `Test/Wren/Design/Temp/author.ngh` son ahora **copias de 28 solares** (ya no enlaces a
  `pal/`; el de `pal/` sigue siendo el del disco). Copias de 16 en `out/ngh-backup-20261127-16lots`. Si se vuelven a
  enlazar los archivos de `pal/`, hay que repetir el `grow`.
- **Prueba 119 (27-nov)**: la partida carga (log `lots28: save layout with 28 lots: 76 blocks, 0x1e6000 bytes`),
  pero **el juego se cierra al ir en taxi a Acres de Rockwell** (108,9 s): C0000005 leyendo la dirección invitada 0x5
  dentro del asignador, `sub_001B6C10` llamado desde `sub_00087F90` (0x87FB7; bucle de zonas de `[0x354044]`),
  con ebx = 0x3F4AD8 (zona 1 del gestor 0x3F4AA8) ← `sub_001EBE80` ← `sub_001DB6C0` ← `sub_001BF900`.
  **No es memoria agotada** (volcado `CrashDumps/Sims2.2026.11.27_03.41.43.dmp.guest`, analizado el 27-nov): la
  imagen guarda cada bloque a su tamaño real (no crece 768 KB) y la sección de información (11.608 bytes sin
  comprimir con 28 solares) se lee y se escribe con búferes a su medida. Lo roto es el grupo de bloques de 16 bytes
  del asignador pequeño (`[0x354044]` + 0x30: 7.000 bloques en `0x82F90040`): cabeza de la lista de libres = 1 y un
  **ciclo** `82F98EA0 → 82F9E9A0 → 82F97FA0 → 82F98EA0` = un bloque **liberado dos veces**. Los demás grupos están
  sanos, y también las 28 tablas por solar del gestor (SIMI + HOUS en cada una; el solar 9 con sus trozos). El
  cierre en sí es la cola de liberación diferida (`sub_001EBE80`, nodos de 16 bytes) al desmontar el solar 9.
- **Prueba 120 (compilada, sin probar)**: detector de dobles liberaciones. `tools/poolcheck_gen.py` pone un gancho
  antes de cada una de las 146 escrituras de la marca `FREE` (`src/game_pal/poolcheck_sites.inc` y un bloque
  marcado al final de `config/game_pal.toml`); `poolcheck::Check` en `hooks.cpp` registra
  `poolcheck: DOUBLE FREE ...` con el sitio y la cadena de llamadas y saca el bloque de la lista, así que el juego
  sigue en vez de cerrarse. También registra la creación y destrucción de cada gestor de partida
  (`lots28: manager ...`). Quitarlo después: `python tools/poolcheck_gen.py --remove` y borrar `namespace
  poolcheck` y el envoltorio de `sub_000A56E0`. Copia de la partida de 28 solares antes de la prueba:
  `out/save-tests/backup-20261127e-lots28-converted` (sha1 bc8dd012deb9…).
- **Prueba 120 (usuario, 27-nov)**: viaje en taxi sin cierre ni dobles liberaciones. El detector se queda puesto
  mientras dure el hito.
- **Parte 2 (solar 17 alcanzable) compilada: prueba 121, sin probar.** Detalle en `docs/estudio-urbz-mapas.md`
  ("Hito 1, parte 2"). Taxi 15..17 instalado (entrada 17 "Urbz (prueba)" = solar 16 vacío de `default.NGH`); el
  de 15/16 en `out/taxi-backup-20261126`. Copia de la partida: `out/save-tests/backup-20261127f-part2`.
  Buscar en el log: `housekeys:`, `newlot: lot 17`, `poolcheck: DOUBLE FREE`, `lot table index`.
- Prueba 121: la carga del 17 no acababa (nivel `outer_lot_freeplay_03` en la HouseData de la casa 17). Prueba 121c
  = mismo exe + `quickdat.arc` con la casa 17 en `lot_16`; lanzar con `out/build/release/prueba121.bat` (travellog).
- Prueba 121c (log 124): igual, el cargador (hilo 2C, cola de trabajos `sub_001D7030`) nunca recibe la carga del 17.
  Sospecha: el rango de **modo libre 13..16** (0x47F62 en `sub_00047EB0`, que llama `sub_0006EF30` al salir del
  solar; también 0x92B88 y 0xA0F60). Prueba 121d: los tres a 13..28 + traza `trace: >/<` (solo con travellog) de
  `sub_0007FEB0` (estados del viaje), `sub_0006EF30`, `sub_00047EB0`, `sub_000A8DB0`, `sub_000A7DE0`,
  `sub_00020B60`, `sub_0002E860`. 0x484B2 no se toca (tabla de saltos de 4).
- Log 125: la carga espera el conjunto de datos `housepre17`, que no existe (detalle en el estudio). Prueba 121e = mismo
  exe + `datasets.arc` con `housepre17` (`tools/ports/housepre.py`). Copia anterior de datos: `out/taxi-vlot17-20261127`.
- Log 126 (121e, 28-nov): igual, pero el cambio de solar ya pasa del paso 2 al **paso 8**: los pasos 7 y 9 piden
  `housepre17b` y `housepre17c` (los solares 1–16 tienen tres conjuntos: `housepreNN`, `NNb`, `NNc`).
  **Prueba 121f** = mismo exe + `datasets.arc` con los tres (`housepre.py` ya copia las tres variantes). Copia anterior:
  `out/housepre-backup-20261128`.
- **Prueba 121f (usuario, 28-nov, log 127): funciona.** El taxi llega al 17 (copia vacía del 16, entra la familia del
  jugador: `newlot: lot 17 has no family`), se construye, se vuelve y lo construido sigue ahí. Sin dobles
  liberaciones. **Hito 1 (solar 17 real) hecho.**
- **Hito 2 (28-nov): prueba 122 probada**: el 17 carga con el entorno de Neon East (`tools/ports/urbzlots.py`),
  pero la parcela es la del 16 (41x43, con relieve) y no casa con el hueco de Urbz (36x36): edificios que
  flotan y suelo negro. **Siguiente: hito 3**, convertir el solar de Neon East de `DEFAULT.NGH` de Urbz
  (rejillas `Arry`, objt/ObjM 0x5B→0x61) al solar 17 de la partida; empezar por terreno, suelos y paredes.
- Si la 121 va bien: hito 2 (modelos exteriores de Urbz) o completar desbloqueos/HouseData 27–28.
- **Hito 3, paso 1 (28-nov): prueba 123 instalada, sin probar.** El solar 17 de la partida tiene ya la planta de
  Neon East (36x36, suelos, paredes y banderas de Urbz traducidos) con los objetos de Sims 2 del solar (coche, taxi,
  buzón) recolocados en la acera; los objetos de Urbz llegan en el paso 2. `tools/ports/urbzlotstate.py`; detalle en
  el estudio. Copia de la partida: `out/save-tests/backup-20261128b-hito3`.
- **28-nov, verificación local del paso 1:** `urbzlotstate.py` convirtió una copia temporal del solar 17 a la
  rejilla Neon East 36x36, mantuvo el CRC y la firma del `SaveGame` y dejó sus 34 instancias `ObjM` válidas según
  `tools/ports/objm.py` (`0x61`). Los cambios siguen **sin probar dentro del juego**.
- **28-nov, paso 2 implementado en `urbzlotstate.py` pero sin probar en juego:** acepta `[step2]` y añade objetos
  portados de Urbz usando plantillas reales de sus bases de Los Sims 2. Sobre una copia temporal añadió 64
  instancias, dejó una sola fuera (`electronics_vending_hotdog`, sin plantilla) y el lote siguió con CRC y firma
  válidos; `objm.py` encontró 98 instancias y las clasificó todas en las clases conocidas. Falta comprobar
  enlaces de piezas multicasilla dentro del juego.
- **28-nov, paso 2 reforzado:** el clon copia los siete campos del prefijo Urbz (huella, X/Y y nivel), conserva
  el comportamiento y los datos de una instancia real de la base Sims 2 y rechaza huellas fuera de la rejilla
  36x36. Copia persistente validada: `out/save-tests/backup-20261128c-hito3-step2` (`SaveGame`,
  98 objetos, CRC/firma válidos). Los enlaces entre piezas multicasilla siguen pendientes de comprobación.
- **28-nov, pruebas incrementales en juego:** cargaron el boombox, dos farolas y la lámpara de neón en la
  combinación probada; la instancia Urbz 38 (`art_sculpture_japanese` → `zzzzz_scenery_neon_walkway`) también
  cargó sola. `door_neon` (Urbz 213) y `door_japanese` (Urbz 211) cerraron el juego incluso probadas por separado,
  con el mismo `C0000005` al escribir en `0xC`; ambas usan `door_plain`, posible causa común pendiente de
  investigar. La escultura sola y la combinación de los cuatro objetos confirmados más la escultura cargaron y
  terminaron normalmente (logs 147–148, `Exit (0)`). La prueba acumulada con una segunda instancia de
  `zzzzz_scenery_neon_walkway` también cargó (log 151, `Exit (0)`). La silla futón Urbz 201 cargó (log 152,
  `Exit (0)`); la segunda silla se cerró normalmente (log 153, `Exit (0)`). El conversor ahora omite las
  instancias con base `door_plain`, que fallaron aisladas; también mantiene fuera los carteles murales (flotaban)
  y la expendedora sin plantilla. Preparada y abierta la prueba con los 40 objetos no excluidos:
  `out/save-tests/backup-20261128x-step2-all-non-door` (74 instancias ObjM en el solar 17, CRC/firma válidos);
  el usuario reportó cierre. El log 154 muestra otra violación de acceso, distinta a la de `door_plain`
  (escritura en guest `0xD01BFEB0`). La mitad A también cerró (log 155, misma escritura); subdividida en grupos
  de 10. A1 cargó; A2 cerró con la misma escritura (log 157). A2 se dividió en grupos de cinco. A2a y A2b
  también cerraron (logs 158–159). Guardados previos a reemplazo:
  `out/save-tests/pre-a2a-crash-20261128` y `out/save-tests/pre-a2b-crash-20261128`. A2b se dividió en
  subconjuntos de dos y tres objetos, ambos con CRC/firma válidos. El de dos objetos,
  `out/save-tests/backup-20261128ae-step2-a2b-first-two` (Urbz 185 y 164), también cerró al entrar al solar
  (log 160, escritura en guest `0xD01BFEB0`). El juego está cerrado. Pendiente probar Urbz 185 y 164 por
  separado; el subconjunto de tres, `out/save-tests/backup-20261128af-step2-a2b-last-three` (Urbz 163, 162 y 160),
  aún no se ha probado.
- **28-nov, causa de los cierres por grupos (logs 154–160)**: desbordamiento de pila del hilo de carga por la mesa
  2x1 portada sin su segunda pieza y con ids del solar de la plantilla. `urbzlotstate.py` ahora porta todas las piezas
  y traduce los ids (detalle en el estudio). **Prueba 125 instalada, sin probar**: 67 objetos de Neon East (121
  instancias) en el solar 17, sin puertas. Copia anterior: `out/save-tests/pre-125-20261128`.
- **29-nov, prueba 126 instalada, sin probar (sustituye a la 125, que no se llegó a probar)**: el usuario pidió
  todo junto. Neon East entero (94 objetos, 169 piezas: puertas, cuadros y los 3 sin plantilla), los clones
  con la dirección/pared/habitación de Urbz y su propio id (antes los de la plantilla), y el gancho `wallcut`
  contra el cierre de las puertas. Exe nuevo; `prueba126.bat`. Detalle en el estudio, "Prueba 126".
- **29-nov, prueba 127 instalada, sin probar (sustituye a la 126)**: + tanda 8 de Urbz (13 objetos de Neon East que
  faltaban: pachinko, máquina de baile, rave tower, metro, bocas de riego, contenedores…); 120 objetos en el 17.
  Mismo exe, `prueba127.bat`. Detalle en el estudio, "Prueba 127".
- **Prueba 127 (usuario, 29-nov)**: no se cuelga (log 161 limpio, sin `wallcut:`), pero faltaban objetos y texturas.
  La auditoría encontró 79 instancias ausentes; se corrigió el paso 2 para admitir objetos con GUID compartido y
  piezas múltiples, además del armario CAS y el anuncio.
- **Prueba 128 instalada, sin probar (29-nov; sustituye a la 127)**: Neon East queda con 149 objetos y 268
  instancias en el solar 17. Copia de la partida: `out/save-tests/backup-20261129c-prueba128`;
  ejecutar `prueba128.bat`. No se detectaron recursos de textura faltantes al convertir. Detalle y exclusiones
  conocidas en `docs/estudio-urbz-mapas.md`, "Prueba 128". Siguiente: resultado de la prueba 128; después,
  continuar con los solares 18–28.
- **29-nov, hito 4 (vecinos de Neon East) en curso:** motor (`UrbzStoryLot`, `ResidentFamily`,
  `UrbzTraveller`) y `tools/ports/urbzsims.py` implementados; prueba 129 preparada, sin probar en juego.
  Los formatos de `FAMI`, `NBRS`, `User` y `RelationshipTable` están descifrados y el aspecto de los 5 está
  traducido a índices del catálogo de Sims 2 (estudio, "Hito 4"). `urbzsims.py --data-out` también porta los
  textos localizados y las 10 miniaturas a `quickdat.arc`/`textures.arc` y reconstruye `index.ind`; validación
  local de CRC, firma, referencias y recuentos correcta. Instalado en `assets/DATA` con copia previa en
  `out/save-tests/backup-20261129e-relationship-data`; la partida activa de prueba coincide byte a byte con la
  regenerada. La prueba 130 de Cozmo Street (solar 18) está preparada en `out/build/prueba130/` con un HDD
  independiente; sus datos están instalados en `assets/DATA` y respaldados en
  `out/save-tests/backup-20261129f-pre-prueba130-data`. El guardado activo sigue siendo el de la 129. No se
  ha modificado el guardado activo.
  **Primera prueba manual de viaje:** al ir a Neon East (solar 17), el Sim controlable cambió a una mujer con
  gorro rosa y otra identidad. El log no registra que `UrbzTraveller` reconociera al Sim del jugador. La
  partida aislada no se guardó ni cambió; su copia diagnóstica está en
  `out/save-tests/prueba130-cozmo-after-play-20261129`. Se recompiló el motor con trazas de diagnóstico
  limitadas a `SIMS2_TRAVELLOG` y se instaló solo en la copia aislada. **Siguiente:** repetir el viaje a
  Neon East con `out/build/prueba130/prueba130.bat` y revisar las nuevas trazas; después probar Cozmo 18.
  Detalle en `docs/estudio-urbz-mapas.md`; salida 129 en `out/save-tests/prueba129-relationships-20261129`;
  scripts de análisis en `out/hito4-re/`.
- **28-nov, petición del usuario: Comprar/Construir en todos los solares y editar objetos portados.** Añadido
  un hook global para activar solo `enable_build_buy` (sin activar `enable_free_items`, así que se conservan
  los precios). Las definiciones portadas heredan del objeto base sus reglas de colocación y edición. Release
  compilado. Confirmado por el usuario en el solar 17: pudo abrir Comprar/Construir y mover un objeto portado;
  también pudo abrir Comprar/Construir en otro solar. La prueba del solar 17 se cerró sin guardar (la partida
  sigue intacta); queda pendiente comprobar guardar/cargar un objeto editado.

## Retomar aquí (22-nov)

Prueba del usuario del 22-nov (log 103, build34 instalado):
- **Primera persona: dada por buena.** Calibración limpia (signo +1, error 0,12 frente a 1,28).
  Sin comprobar aún: paredes/techo/cabeza y volver de Comprar en primera persona.
- **Tandas 6 y 7 de Urbz: se ven en el catálogo** (el usuario vio la tanda 7).
- **Iconos copiados: arreglados en build37** (ver la marca, abajo): los 51 se dibujan del modelo.
- **Bustin' Out (log 104, 22-nov): el usuario ya ve muebles de BO, pero "se ven mal, una silla
  atraviesa el suelo".** El log no dice nada de objetos. Causa encontrada: `seating_chair_dining_heart`
  tiene los vértices alrededor de su junta y aquí lleva las animaciones de la base de Sims 2, que no
  la suben (detalle en `docs/estudio-port-bustinout.md`). Arreglado en `bo.place_in_object_space`
  (11 modelos movidos en las tandas 1 y 2: sillas de comedor, una escultura y una farola).
  **Falta saber qué más "se ve mal"**: preguntar al usuario qué objetos y cómo.
- **Tanda 2 de BO construida e instalada: `out/build35-full`** (= build33 + `out/objport-build35-bo` +
  taxi `out/lots15-16-build7`). 94 objetos de BO: la tanda 1 (13, `zzzzzb_`, mismos índices
  753–765) y la tanda 2 (81, `zzzzzc_`: 73 fáciles y 8 ventanas). Fuera de la tanda 2: la bañera
  `plumbing_bathtub_c_white` y el inodoro `plumbing_toilet_c` (sus bases tienen estados animados y BO
  no tiene conversor de `ANIM`). `objport --keep-going` salta los que fallan y los lista. Totales:
  ResFile 847, ObjDefinition 1827. Partida de antes en `out/save-before-build35`; build34-full sigue
  ahí para volver atrás. **Sin probar en el juego.**
- **Cierre con el primer build35 (log 105, 44 s, cargando):** lectura nula en `sub_001E3DA0`, que
  llama el lector de modelos `sub_001E3AD0`. Dos modelos de BO pedían un shader con un hash que no
  estaba en `shaders.arc` (`Hydronomic_Kitchen_Sink-01`, `Deckchair_By-Survival`); el 0x79AA6203 sale
  tal cual en la RAM del volcado. El motor calcula el hash cambiando por `_` todo lo que no sea A-Z,
  0-9 o `_`. Nuestras herramientas usaban `crc32(nombre.upper())` y lo hacían mal cuando el nombre
  lleva `-`, `(` o espacio. Arreglado en `arc.name_hash`, `simsobjects.name_hash` y `objport.h`. La
  regla cuadra con 24 171 de 24 261 entradas del PAL: las 90 que no son iconos del interfaz cuyo
  nombre empieza por cifra. **Reconstruido e instalado**: ningún modelo pide un shader que falte y
  todos los modelos, iconos y esqueletos de los 94 objetos de BO existen. Pendiente menor: 4 iconos de
  ropa de Urbz con punto en el nombre (`am_*_punk_*._action_queue`) siguen con el hash viejo; se
  corrigen en la próxima construcción completa.
- **Marca e iconos del catálogo: `out/build37-full` instalado el 22-nov** (= build35-full +
  `out/badges-build2`, logs `out/icons-build1.log` y `out/badges-build2.log`, hoja
  `out/badges-build2.png`). **Sin probar en el juego.** build36 (primera marca) salió en el juego
  arriba a la derecha y con la U del revés: **los iconos se guardan boca abajo** (un sofá decodificado
  tiene las patas arriba) y el catálogo los voltea al dibujarlos; ahora la marca se pinta sobre la
  imagen volteada. Disco con letra blanca, "U" sobre morado (Urbz) y "B" sobre naranja (BO).
  - `tools/ports/badge_icons.py <dir completo> <salida> [--icons DIR] [--sheet png]`, que se aplica
    después del parche del taxi y sobre una carpeta sin marcas (build35-full). 289 iconos propios se
    pintan en el sitio. 51 se copian como `<clave ResData>_action_queue` (textura + shader
    `icon_template`, en los globales y en el DTST antes del primer modelo) y se cambia
    `ResData`+0x1C: los 49 compartidos con Sims 2, la Red Bull y el lavavajillas.
  - **Esos 51 ya no son el icono de otro mueble**: `tools/ports/render_icons.py <dir> <png dir>`
    dibuja el modelo (pngs en `out/icons-build1`) y `badge_icons --icons` los usa. Es un rasterizador
    por software con cámara ortográfica de yaw 220° y pitch 35° (calibrada con 7 iconos nativos,
    coincidencia media 0,86) y el lado mayor a 56 px. Monta el esqueleto: `CHRC` = por junta
    `{padre, hijos, t[3], q[4] x,y,z,w, u8, 2 matrices 4x4, nombre}`; la pista i del `ANIM` (8
    índices a los floats de claves, 0 = nada) trae la rotación en [0] y la traslación en [2]. Cada
    vértice lleva 4 pesos de ranura (ranura i = junta i salvo opcode 1 `[junta, ranura, ?]`). Skinning
    = pose(animación) · pose(reposo)⁻¹: neveras y camas nativas salen como su icono. Si la pose
    animada estira la malla más de un 2 % (los futones de Urbz, cuya colcha se rasga), usa la de reposo.
  - Ninguna textura del PAL ni ResData nativo cambia y el número de ResFile y ObjDefinition es el
    mismo: la partida no se mueve (copia en `out/save-before-build37`). build35-full sigue para
    volver atrás.
  - Fuera de alcance: suelos y paredes de Urbz en Construir, y la ropa en Crear un Sim.
- **Taxi: el solar 15 se llama "Mi casa"** (petición del usuario): `HOUSE_NAMES` en
  `tools/ports/taxi_lot14.py`, que ahora también escribe `quickdat.arc`. Va en build35. Sin probar.
- Herramienta: **F3** vuelca la RAM de la Xbox en `CrashDumps/*.guest` sin cerrar el juego, y
  `python tools/guestscan.py <volcado> <quickdat.arc>` dice qué `ObjDefinition` tiene registradas el
  motor. Sirve si algún objeto no sale en el catálogo.
- **Suelos y paredes de BO: `out/build38-full` instalado el 22-nov** (= build37-full +
  `out/objport-build38-tiles`, log `out/objport-build38-tiles.log`, hoja `out/bo-tiles-build38.png`;
  partida copiada en `out/save-before-build38`). **Sin probar en el juego.** 43 suelos y 62 paredes,
  todos con el shader de BO convertido (ninguno por plantilla), categoría 1, suelos a 10 §. Se hizo
  con `objport.py out/build37-full BO_DATA tools/ports/bo.json --tiles-only`; la clave `tiles` de
  `bo.json` sirve igual en una construcción completa. Nativos y de Urbz quedan idénticos y en su
  sitio: suelos 125 → 168, paredes 185 → 247.
  - **Límite: 255 suelos y 255 paredes.** El solar guarda en la partida el suelo y los 4 papeles de
    cada casilla en **un byte** (Arry 11 y 12, detalle en `docs/estudio-port-bustinout.md`).
    Quedan 8 huecos de pared; `port_tiles` se para si se pasa.
- **Tanda 3 de BO, objetos con estados: `out/build39-full` instalado el 23-nov** (= build38-full +
  `out/objport-build39-bo` + `out/badges-build39`; logs `out/objport-build39-bo.log`,
  `out/badges-build39.log`, hoja `out/badges-build39.png`; partida en `out/save-before-build39`).
  **Sin probar en el juego.** 24 objetos `zzzzzd_` (GUID 0x5A5B0701…0x5A5B0881): cafeteras, hornos,
  microondas, papeleras, matamosquitos, detector de humos, recreativa, casco VR, micro, jacuzzi
  termal, cisterna, caballete, reloj de pie, 2 espejos, 3 lámparas, 2 plantas de mesa, silla de
  despacho. Todos con icono propio de BO y marca "B". ResFile 847 → 871, ObjDefinition 1827 → 1860;
  los índices anteriores no cambian. Fuera: el botiquín (la puerta y el espejo quedan descolocados
  sin su animación; vuelve con el conversor de `ANIM` y otro prefijo).
  - Nuevas opciones del manifiesto: **`hide`** (por estado de la base, juntas del personaje de BO
    cuyas piezas no se ven: hojas muertas, pantalla encendida/apagada, basura; `bo.hide_joints`
    aplasta esos vértices y el modelo se escribe como `<modelo>_h<juntas>`) y **`static`** (si BO no
    puede dar la animación de un estado, se queda sin ella en vez de fallar). Las poses de reposo de
    los `CHRC` de BO son todas identidad, así que sin animación las piezas quedan donde las dibuja
    el modelo.
  - Para la próxima construcción completa: `plumbing_sink_c_kitchen` (tanda 2) ya lleva
    `"hide": ["Water"]` en `bo.json` (hoy enseña el chorro siempre).
- **26-nov: el usuario probó los objetos portados (builds 37–39) y están bien.**
- **Tanda 3b de BO, otra disposición: `out/build40-full` instalado el 26-nov** (= build39-full +
  `out/objport-build40-bo` + `out/badges-build40`; log `out/objport-build40-bo.log`; partida en
  `out/save-before-build40`). **Sin probar en el juego.** 28 objetos `zzzzze_` (ResFile 871–898):
  7 cuadros de 2 casillas, 4 escritorios, 3 estéreos, 2 teles, la llama de jardín, 2 alfombras,
  3 sofás, 5 mesas (4 de 2×3 giradas) y el banco de carpintería. Opciones nuevas del manifiesto:
  `turn` (girar el modelo 90°) y `shader_swap`. Detalle y los 26 que quedan fuera en
  `docs/estudio-port-bustinout.md`.
  - Siguiente en BO: tanda 4 (gafas y joyas, `casport` con fuente BO) o el conversor de `ANIM`
    (95 articulados). Lo que más falta en la prueba: que la tele monocromo enseñe canales y que las
    mesas giradas tengan bien las sillas.
- Lo de abajo describe build33, la base de build34 y build35:
- **build33** (`out/build33-full` = `out/objport-build33` + taxi
  `out/lots15-16-build6`; build32-full queda para volver atrás). Lleva la tanda 6 (36, `zzzz_`) y
  la **tanda 7** (19, `zzzzz_`: 2 fuentes, 2 teles de 1 casilla, cabina de inodoro, puerta de
  ascensor, alambrada, farola, 7 plantas de encimera y mesa, 4 decorados), la ropa de Urbz por
  proyección con brillo `_rfl` (**dada por buena por el usuario**) y los peinados de una textura.
  Los objetos anteriores conservan sus índices (comparado en los logs de build32 y build33).
  Construir todo tarda unos 23 minutos (la ropa por proyección se recalcula entera). Montaje:
  `python tools/ports/assemble_full.py 33 6` (build + enlaces al PAL + parche del taxi); luego
  se copian los 9 archivos a `assets/DATA` con el juego cerrado.
- Partida activa: la de **Manuel**, la que se guardó tras ir en taxi al solar 16
  (`out/save-tests/backup-20261122-lot16`). La de la prueba de partida nueva (la chica) está en
  `out/save-tests/live-aside-20261121-chica`.
- Nuevas opciones del manifiesto: `states`, `extra_models` y `dst`. Una tanda nueva tiene que
  ordenarse detrás de todas las anteriores; si no, cambia los índices de la partida.
- Siguiente: el usuario prueba las tandas 6 y 7 (comprar, colocar, usar) y se arregla lo que
  falle. Lo más dudoso: si las plantas de encimera se pueden poner sobre encimeras y mesas (base
  `art_plant_wild`), que las teles cambien de canal y que las fuentes echen agua. Después, a
  elegir: zapatos por proyección; guardar, cerrar y cargar.

## Pendiente

**Por probar jugando** (ya está hecho en código o datos):
- Tanda 6 (build31): encimeras, armarios y cómodas, alfombras, cafeteras, nevera y cocina retro,
  palmera y decorado urbano de Urbz; comprarlos, colocarlos y usarlos (`docs/estudio-port-objetos.md`).
- Tanda 7 (build33): fuentes, teles, cabina de inodoro, puerta de ascensor, alambrada, farola,
  plantas de encimera y de mesa, antena, tendedero, tablones y arco de neón.
- Peinados de una textura (colores y resolución).
- Iconos nuevos (B, Y, L1/R1, L2/R2): verlos en el modo vivir (cámara) o en las pestañas de comprar.
- Partida nueva desde cero → taxi al 15 o al 16: tiene que haber Sim y teléfono, y poder construir.
- X → □ y el cierre por llamada indirecta a `0x20BF0` (tabla de arriba).

**Mejoras, por prioridad** (propuesta del 20-nov; el usuario elige):
1. Guardar, cerrar y cargar: matriz real de pruebas, incluidos los solares 15/16, partidas nuevas
   y precios normales. Lo más delicado (perder la partida).
2. Ropa de Urbz en Crear un Sim: rehecha por proyección en build30 (20-nov), falta verla en el juego;
   zapatos con el método viejo (`docs/estudio-port-objetos.md`, "Ropa por proyección").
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

Desde el 21-nov `assets/DATA` lleva **copias** de `out/build33-full` (= `out/objport-build33` + parche
del taxi `out/lots15-16-build6`; antes build32 + `lots15-16-build5`) (quickdat, edithtre,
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

- Menú del taxi: `tools/ports/taxi_lot14.py` (15–16); hay que volver a aplicarlo tras cada objport
  (reescribe edithtre/datasets). Ahora `out/lots15-16-build3` sobre build30; el índice se rehace contra
  un directorio completo (`out/build30-full`: build30 + enlaces al PAL).
- Llegada del Sim: hook de `sub_000A1BD0` en `hooks.cpp` (tu familia pasa a vivir en el solar).
- Teléfono del taxi: injertado en la plantilla de partida nueva `assets/default.NGH`
  (original en `../pal/default.NGH`).
- Sin cambios temporales: precios normales; trazas solo con `SIMS2_LEVELLOG=1` / `SIMS2_TRAVELLOG=1`.

## Volcado de texturas

`SIMS2_TEXDUMP=X:\projects\sims2-pc\texdump`: el usuario juega y cierra el juego; luego se revisan las
texturas que no son vídeo (los 640x480 lineales son fotogramas de vídeo).
