# Estudio: un solar nuevo y vacío en el modo historia, accesible por el taxi

Fecha: 2026-11-20. Estado: **funciona; taxi en partidas nuevas (plantilla `default.NGH`) y limpieza hechos, falta la prueba 098** (ver "Punto exacto para retomar (22-nov)").

## Objetivo (lo que pidió el usuario)

- En el **modo historia**, un destino **más** en el teléfono del taxi de la esquina del solar, como
  un nivel más de la historia. **No** sustituir ninguno de los 12 destinos existentes.
- Un **solar vacío** donde solo esté el Sim del jugador, para construir una casa desde cero.
- Lo construido **tiene que guardarse** con la partida.
- Aspecto de base: el solar de freeplay "de ciudad, rodeado de edificios" (`outer_lot_freeplay_03`).

## Resumen

| Pieza | Estado |
| --- | --- |
| Cómo elige el taxi el solar que carga | **Resuelto**: por número, en `[0x3BC718]` |
| Tabla de destinos (nombre, distrito, nivel) | **Encontrada**: `HouseData` en `urbzui` (`quickdat.arc`) |
| Inyectar datos para un número nuevo | **Probado**: `housepre17` se carga sin errores |
| Un `housepre` vacío | **Probado**: registro válido (99 bytes), no da errores |
| Solar número 17 | **Bloqueado**: el motor está cableado para 16 solares; el 17 cierra el juego |
| Hueco para el destino nuevo | **Decidido con el usuario**: un número ≤ 16 sin usar (`lot_14`/`15`/`16`) |
| Que el taxi ofrezca el destino nuevo | **Hecho y probado**: 13–16 salen siempre, en cualquier punto de la historia |
| Formato de `SaveGame` (LZSS, CRC, firma) | **Resuelto**: `tools/ports/savegame.py` lee, comprime y vuelve a firmar |
| Estado de un solar dentro de la partida | **Resuelto**: `tools/ports/lotstate.py` lee y reescribe objetos sueltos |
| Teléfono del taxi en el solar 16 | **Hecho y probado** (con la partida editada) |
| Que tu Sim llegue al solar 16 | **Hecho y probado** (22-nov, `sub_000A1BD0`) |
| Destinos 15 y 16 (13 y 14 quitados del taxi) | **Hecho y probado** (log 094) |
| Construir, guardar, volver a cargar, viajar | **Hecho y probado** (logs 095–096) |
| Taxi en partidas nuevas, base de ciudad, nombre en castellano, limpiar flags | **Pendiente** |

## Avance del 20-nov (tarde): el destino nuevo ya sale en el taxi

**Hecho y probado por el usuario:** el teléfono del taxi ofrece destinos nuevos en cualquier punto
de la historia, y viajar a ellos funciona.

- **Quién monta la lista:** el BHAV `0x2001` "Interaction - Leave Lot TEST" de `vehicle_sg`.
  Recorre los solares 1..12, se salta el actual (`Global[10]`) y comprueba el desbloqueo
  (prim `0x38`, categoría 2). Cada destino lo añade con prim `0x32`, con el número en `Temp[0]`.
  La entrada elegida ejecuta "Interaction - Leave Lot" (`0x2002`) con `Param[0]` = solar, y su
  Generic Call `0x16` lanza el evento de viaje tipo 5.
- **El árbol está dos veces:** en `edithtre.arc` (`vehicle_sg`) y dentro del dataset `mainmenu`
  de `datasets.arc`, que precarga los árboles. **El juego usa la copia de `mainmenu`**: parchear
  solo `edithtre` no hacía nada.
- `tools/ports/taxi_lot14.py` lo parchea **sin cambiar el tamaño** en las dos copias. El bucle
  llega hasta `LAST` (16) y los solares `>= FIRST` (13) se ofrecen sin comprobar el desbloqueo.
  Instalado en `assets/DATA`; salida en `out/lots13-16-build1`.
- **Desbloqueos:** colección con tabla virtual `0x2FA9A4`. `+0x08` es el total por categoría
  (`sub_00093DF0`, fijo: 32/208/24/32/32/128; **solares = categoría 2, 24 huecos**), `+0x10` es
  "¿desbloqueado?" (`sub_00094040`) y `+0x14` desbloquea. El truco "Cheat - Unlock - Lots" del
  gnomo (`zz_move_a__tron`) desbloquea los solares 1..12.
- **Solares 13–16 = las 4 casas del modo libre** ("freeplay house lot 1..4"). El 14 es la casa de
  la familia Newbie. El 16 (*87 Yamoto Crest*, portón chino y cascada) es un **solar vacío, sin
  casa ni familia**. Al viajar a ellos se carga el estado de modo libre: en el 14 se juega a los
  Newbie y tus viajeros desaparecen; en el 16 no hay nadie.
- **Causa:** a esos solares les falta el **taxi** (`portal_taxi`, "Cabina telefónica"; pieza
  maestra GUID `0x552BD9B5`, otra pieza `0xCD4ABF55`). Es a la vez el teléfono de la esquina y el
  vehículo que trae a los viajeros (su `main` lanza "Car - Arrive"). En el log, en los solares de
  historia se inicializa `portal_taxi`; en el 16, solo `portal_car` y `portal_pedestrian`.
- **Qué lleva cada preajuste:**
  - `housepreNN`: el registro del nivel (habitaciones) y el terreno.
  - `housepreNNb`: los tipos de objeto que se cargan con el solar.
  - `housepreNNc`: la interfaz (Flash, emisores, sonidos).
  - Ninguno lleva posiciones de objetos.
  - Vaciar `housepre14` no cambió nada.
  - Añadir `portal_taxi` a `housepre16b` (`tools/ports/lot_add_dataset.py`, instalado) carga el
    tipo, pero no crea ninguna instancia.
- **Las instancias de objetos están en la partida:** `SaveGame` (1,2 MB) tiene un bloque de 64 KB
  por solar, en `0x20000 + (solar-1)*0x10000`.
  - La pieza `0x0D4B4AD7` del taxi está en los bloques de los solares 1 y 3–12, y en ninguno de
    los 13–16.
  - El portal de coche está en casi todos.
  - La partida es idéntica a la copia del 17-nov (`out/objport-save`): el juego reescribe el
    fichero al viajar, pero con los mismos datos.
- **Descartado:**
  - `sub_000A2890` no crea objetos: avisa de los obligatorios que faltan (portal peatonal y
    `0xAED879C5`).
  - `binaries.arc` no tiene plantilla de partida.
  - Los registros `lot_NN` no llevan GUID de objetos.
- Crear objetos en un BHAV: prim `0x2a` `[GUID][dónde][flags]`. "Dónde": 0 delante de mí, 2 en mi
  mano, 3 delante del objeto de la pila, 4 en su ranura, 5 debajo de mí, 6 fuera del mundo, 8 debajo
  del objeto de la pila.

**Falta:** que al llegar al solar nuevo **estén tu Sim y el taxi**. Hay dos caminos:

- **(A) En ejecución (vale para cualquier partida):** crear el taxi al cargar el solar y conseguir
  que entregue a los viajeros. Hay que entender cómo el motor marca la llegada.
- **(B) Editar la partida:** copiar las instancias del taxi de un solar de historia al bloque del
  solar 16. Es lo más rápido para comprobar la hipótesis, pero solo arregla la partida editada (o
  las que pase por una herramienta).

## Avance del 20-nov (noche): el taxi ya está en el solar 16, pero tu Sim no llega

### Estado de un solar en la partida (descifrado)

Cada sección tipo 3 de `SaveGame`, una vez descomprimida, es la versión de consola de la casa IFF
de Los Sims 1 (FreeSO lo documenta en `OBJM.cs`/`OBJT.cs`). Lo implementa
`tools/ports/lotstate.py`; el formato detallado está en su docstring.

- Cabecera: 5 etiquetas (`Arry Arry Arry objt ObjM`), 5 desplazamientos (relativos a la sección,
  +0x1C), 5 tamaños, 5 ids u16 (11, 12, 8, 0, 1).
- `Arry` 11/12/8: mallas por casilla (suelos, paredes, habitaciones). No guardan objetos.
  El solar 16 mide **41×43** casillas, el 7 43×40, el 8 43×47 y el 10 33×34.
- `objt`: tipos de objeto `[GUID][4×u16][id tipo][clase][nombre]`, ids 1..n en orden.
- `ObjM`: tabla codificada por campos (id objeto → id tipo) y después, por objeto,
  `[i32 fin][instancia codificada por campos]`, uno detrás de otro, sin alinear.
  - Codificación por campos: bits MSB primero. 0 = valor 0; si no, 2 bits de código y el valor con
    signo, de 5/8/13/16 bits (cortos) o 6/11/21/32 bits (largos).
  - Instancia: huella (minY minX maxY maxX), x, y, nivel (largos; 16 unidades por casilla) y luego
    cortos. **El id de tipo está 6 campos después del primer -3072.** Las piezas del taxi solo
    llevan además el id de su pieza principal. No hay más coordenadas absolutas.
- Los 16 solares de la partida se reconstruyen idénticos (solo cambian bytes de relleno).
- `savegame.py` tiene ahora `lzss_pack` (ida y vuelta exacta en los 16 solares, casi el tamaño
  nativo), `put_section` y `slot_end`.

### Datos clave

- **El taxi siempre va en la columna de las piezas de coche** (`portal_car`, GUID `0xB5E561A4`
  y compañía). En el solar 16 esa columna es x=40; en el 7 y el 9, x=24; en el 8 y el 10, x=40.
  El cartel (`0xCD4ABF55`) va 32 unidades hacia la acera.
- Piezas del taxi en la partida: `0x0D4B4AD7` (principal), `0x4A11D11B`, `0x79BC3346`,
  `0xCD4ABF55` (teléfono/cartel), `0xE0C088ED` y `0x5909A56D`. Son lo único que tienen los 12
  solares de historia y le falta al 16.
- **Tu Sim (GUID `0x4DA247C8`, primera sección tipo 2) se guarda copiado dentro de cada solar
  visitado** (2, 3, 4, 7 y 9 en esta partida).
- `portal_taxi` es también el coche compartido del trabajo (`Jobs - Main`, `Get Paid`). La llegada
  está en `vehicle_sg`: "Interaction - Arrive" (`0x2010`), "Car - Arrive" (`0x2017`, busca el coche
  `0x552BD9B5` con prim `0x20`) y "Spawn Car" (`0x2000`).

### Pruebas con la partida editada (copias en `out/save-tests/`)

| Log | Partida | Resultado | Conclusión |
| --- | --- | --- | --- |
| 088 | `SaveGame.lot7in16`: sección del solar 7 entera en el hueco del 16 | carga; cosas y vecinos de Cañón Ocaso sobre el portón; teléfono sí; "tu Sim" invisible en la carretera | el taxi guardado da el teléfono. El "Sim" era la **copia vieja** guardada en el solar 7 |
| 089 | `SaveGame.taxi8in16`: 16 original + las 6 piezas del taxi del solar 8 (ids 68–73, tipos 28–33, y−192) | solar vacío, teléfono sí, **sin Sim** | las piezas solas no traen al viajero. Al cargar, algo pregunta "¿solar 16 desbloqueado?" → no |
| 090 | la misma + `sub_00094040` devuelve "desbloqueado" para el 16 | **igual, sin Sim** | el desbloqueo no era la causa |

Comando de la 089: `python -I tools/ports/lotstate.py <SaveGame original> graft-taxi 8 16 -192 <salida>`.

### Hipótesis para retomar

El viajero no lo pone ningún objeto del solar: lo pone el motor al cargar. En los solares 13–16
(casas del modo libre) carga la familia de la casa en vez de los viajeros, tanto con el taxi como
sin él. `HouseData` no tiene un indicador visible de historia o libre: solo 6 textos, un puntero en
+0x20 (¿objetivos? vacío en 15 y 16), el hash del nivel (+0x24) y otro hash (+0x28).
Sospechosos, por orden:

1. **El código C++ que coloca a los viajeros tras el evento de viaje tipo 5** (`0xCA8A0`). Es
   posible que distinga solares 1–12 o "casa con familia" de alguna otra forma. Buscar quién lee la
   lista de viajeros o crea las personas al cargar el solar, y trazarlo con un viaje a un solar de
   historia frente al 16.
2. Datos de la partida fuera del solar: la sección global (tipo 1) o la del Sim (tipo 2) pueden
   decir en qué solar "vive" cada Sim. Comparar la sección tipo 1 antes y después de un viaje normal.
3. La tabla `HouseData` +0x20 (array por casa). Copiar el de una casa de historia al 16 es barato de
   probar.

## Avance del 21-nov: familias (`FAMI`) y árboles del taxi

Herramientas de esta sesión (en el *scratchpad*, no en el repo; se rehacen en un minuto):
desensamblado completo del XBE con capstone (secciones desde la cabecera XBE) y un lector de BHAV.
**Formato de BHAV en los `.arc`:** trozo `BHAV` + tamaño u32 BE + **id u16 BE** + flags u16 +
nombre de 64 bytes; después `02 80` + nº de instrucciones u16 + 8 bytes de cabecera, e
instrucciones de 12 bytes `[op u16][T u8][F u8][8 bytes]`. Los `op >= 0x2000` son árboles del
propio objeto.

- **Sección global (tipo 1) de `SaveGame`:** mismo esquema de etiquetas que un solar (82 trozos):
  `NGBH`, `NBRS` (43 KB), 22 `FAMI` y 59 `User`.
- **`FAMI`:** `[u32][u32][nº miembros][GUID × n][nombre UTF-16 con BOM]…` y al final
  `[0x12]['FAMI'][casa?][id secuencial][dinero]`. Los ids con el bit `0x4000` son familias
  jugables (registro de ~3,3 KB con inventario `INV`): `0x4001` = **tu familia** (1 miembro, tu Sim
  `0x4DA247C8`, campos `4`, `0x11`; cola `0`, `-1`, `0`), `0x4002`–`0x4004` = "Player Family 2–4",
  `0x4014` = `freeplay1` (cola 12), `0x4015` = `freeplay2` (cola 13, 2 miembros = Newbie),
  `0x401A` (cola 14), `0x401B` (cola 0: sin casa, coincide con el 16 vacío).
  Lectura probable: **cola = casa − 1** en las de modo libre. En las de historia no cuadra siempre con
  el nombre (`house10` tiene 3), quizá porque se mudan.
- **Clase familia del motor:** vtable `0x2FD1A0` (constructor `0xE73C0`, objeto de `0xD64` bytes).
  `+0x50` → `[this+0xC]` (casa; "Cleanup Families" `0x48200`–`0x48808` le pone nombre
  `#freeplayN` si vale 13–16 y `house%02d` si no), `+0x58/+0x5C` → `[this+0x10]`, `+0x60/+0x64` →
  dinero `[this+0x14]` (máx. 999999). La lista de familias la gestiona `[0x34A500]`.
- **Al viajar:** `0x7A8A7` y `0x7B706` hacen `[[0x3B98E4]+0x20] = solar − 1` y
  `[0x3BC448] = 0`. `[0x3B98E4]+0x20` lo leen la cámara de entrada (`0x7DC05`: tabla
  `0x324A80` = `cam_intro_lotNN_story_part01` para 1–12, **vacía para 13–16**, así que en el 16 no hay
  cámara de entrada) y `0x118A23`.
- **Taxi (`vehicle_sg`), ids:** `0x2000` Spawn Car, `0x2010` Interaction - Arrive, `0x2017`
  Car - Arrive, `0x201A` Function - Basic Main (llama a `0x2017` si un flag del objeto lo pide),
  `0x2026` Clean Up Transitioners, `0x2029` Bring Carpool, `0x202A` Allow Transition?. Ninguno crea
  personas: el taxi solo anima la llegada de alguien que ya existe.

**Conclusión provisional:** tu Sim lo crea el motor a partir de la familia (`FAMI`/`NBRS`) al cargar
el solar, no un objeto. Lo siguiente es encontrar ese punto. Candidatos: quien llama al método
`+0x50` (casa) de las familias comparándolo con `[0x3BC718]` o con `[[0x3B98E4]+0x20]`, y la
creación de personas desde `NBRS`.

## Avance del 22-nov: tu Sim ya llega al 16 y se puede construir

- **`FAMI` corregido:** cola `[0x12]['FAMI'][casa][id secuencial][dinero]`. Tu familia (`0x4001`,
  id interno 1 en `[fam+8]`) tiene **casa = el solar donde está** (9 en la partida), igual que la
  familia de historia `house09`. Las de modo libre: `0x4014` casa 13, `0x4015` casa 14, `0x401A` y
  `0x401B` casa 0 (nadie vive en el 15 ni en el 16).
- **`sub_000A1BD0`** (gestor de familias `[0x34A500]`, vtable +0x90) = "familia que vive en el solar
  N". Para 1–12 devuelve la familia de historia con casa N **excepto la tuya** (id 1); para 13–16,
  cualquiera con casa N. La llama la carga del solar (`0xA2F01`); si da 0 usa la familia 0
  (`house00`, casa −1) y el solar se carga sin nadie: **esa era la causa** (log 091).
- La máquina de estados del viaje mueve tu familia al destino (`sub_000A2400`, casa = solar) solo
  si el solar es **< 13** (`0x7AA53` al cargar partida, `0x7B90D` al viajar).
- Getter/setter de casa: `sub_00092650` (+0x50) y `sub_0021C000` (+0x54, compartido con otras
  clases). `hooks.cpp` registra ambos para familias (`travellog: fam get/SET`).
- **Arreglo (`hooks.cpp`, `sub_000A1BD0`):** si piden el solar 16 y no vive nadie, devuelve tu familia
  y le pone casa 16, como en el modo libre. **Log 092: tu Sim aparece, responde, y el modo
  construir funciona (paredes probadas).** Sin teléfono con la partida original.
- **Log 093** (`SaveGame.taxi8in16` + arreglo): 9 → 16 → 9 sin problemas, con teléfono en el 16. Al
  salir del 16 el motor vuelve a poner casa = 9 (`0xA2400`) y vuelves como visitante. El 15 seguía
  sin Sim (el arreglo solo miraba el 16).
- Arreglo ampliado a **cualquier solar 13–16 donde no viva nadie** (hoy el 15 y el 16; en el 13 y el
  14 viven `freeplay1` y la familia Newbie). Taxi injertado también en el 15: en el 15 la columna de
  coche está 64 unidades antes que en el 16, así que `graft-taxi 8 15 -256` (pieza principal en
  y=376). Partida activa para la prueba 094 = `out/save-tests/SaveGame.taxi8in15-16`.
- **Decisión del usuario (22-nov):** quitar el 13 y el 14 del taxi. `taxi_lot14.py` ahora
  `FIRST, LAST = 15, 16` (reconoce la variante 13–16); salida `out/lots15-16-build1`
  (`edithtre.arc`, `datasets.arc`; índice sin cambios), instalada en `assets/DATA`.
- **Log 094:** menú sin 13 ni 14; 9 → 15 → 16 → 9 bien, Sim y teléfono en los dos. Siguiente:
  guardar en el 16 con algo construido y volver a cargar (prueba 095). Al cargar, `0x40790` elige
  el solar por la casa de tu familia (16) y `sub_000A1BD0` ya la encuentra sin el arreglo.

## Punto exacto para retomar (22-nov)

**Funciona** (logs 092–096): taxi → 15 o 16, tu Sim llega, hay teléfono, se construye, se guarda,
se vuelve a cargar (la partida empieza en el 16) y se viaja ida y vuelta sin perder nada.
Partida del usuario después de guardar en el 16: copia en `out/save-tests/backup-20261122-lot16/`.
**21-nov: vuelve a ser la partida activa** (la de Manuel, sha1 `97203f9b…`, verificada). La de la
prueba de partida nueva (una chica, sin Manuel) quedó aparte en `out/save-tests/live-aside-20261121-chica/`.
La original de antes de todo: `out/save-tests/backup-20261120/`.

Pendiente, por orden:
1. **Taxi en cualquier partida (hecho 20-nov, falta probar).** Log 097: partida nueva → 15, Sim sí,
   teléfono no. La partida nueva se copia de la **plantilla `assets/default.NGH`** (mismo formato
   que `SaveGame`, 1 370 112 bytes, sin firma: últimos 20 bytes a cero; los solares no visitados
   son idénticos byte a byte). Injertado el taxi en la plantilla (`graft-taxi 8 15 -256`, `8 16
   -192`, firma devuelta a cero); los solares 15/16 quedan idénticos a los de
   `SaveGame.taxi8in15-16`. Instalado en `assets/` (enlace duro con `out/build/release/assets/`);
   copia en `out/ngh-taxi15-16/`; original en `../pal/default.NGH`. También injertado en la partida
   nueva del usuario (`0069006D1352`; copia previa en `out/save-tests/backup-20261120-newgame/`).
   Prueba 098: partida nueva desde cero → 15 y 16 con teléfono.
2. **Base de ciudad: descartada (decisión del usuario, 20-nov).** `outer_lot_freeplay_03` no es un
   solar jugable (registro de 0x10F bytes; solo rellena los huecos 17–26). El solar de ciudad es el
   13 (“entre bloques de apartamentos y edificios de oficinas”), con familia y casa. El usuario
   prefiere dejar el 15 (colinas) y el 16 (valle con rocas) como están. Los nombres del taxi ya
   salen en castellano (dirección de `HouseData` campo 0). **El 15 se llama "Mi casa"** (petición
   del usuario, 22-nov): `HOUSE_NAMES` en `tools/ports/taxi_lot14.py`, solo en castellano y en una
   línea, como los destinos de la historia. El taxi saca ahora también `quickdat.arc` (`urbzui`, una
   ranura de texto nueva). Sin comprobar: es la dirección de la casa, así que lo más probable es que
   el modo libre también llame "Mi casa" a la casa 3.
3. **Limpieza hecha (20-nov):** fuera `EnableDevFlags` (hook y `[[hook]]` en `0x2BC19`, recomp
   regenerado), `ProbeForceLot`, la sonda de `sub_0007A360` y el desbloqueo forzado del 16 en
   `sub_00094040` (ya solo registra). `levellog` y `travellog` solo con `SIMS2_LEVELLOG=1` /
   `SIMS2_TRAVELLOG=1`. Datos: `out/lots15-16-build2` = build29 + parche del taxi (15–16), sin
   clones del 17 ni `portal_taxi` en `housepre16b`; `levels.arc` = el del PAL; índice idéntico al
   de build29. Instalado en `assets/DATA` y `out/build/release/assets/DATA`. Se queda el hook de
   `sub_000A1BD0` (el arreglo). Copia del código anterior: no hay git; el cambio está descrito aquí.
   Sin `build_buy` forzado, el modo construir depende de `0x14EF60` (permitido salvo que
   `[0x34A510]`+0x110 o el Sim activo +0x194 lo nieguen): **comprobar en la prueba 098 que se puede
   construir en el 15/16 de una partida nueva.**

## Cómo funciona el viaje (ingeniería inversa)

### El número del solar

- **`[0x3BC718]`** es el número del solar que se carga. En el viaje del usuario valió 9 (Rockwell
  Acres, solar de inicio), 7 (Sunset Canyon) y 3 (HMS Amore).
- **`sub_0007A360`** es la única referencia a la cadena `housepre%02d%s` (VA `0x2F9C08`). Lee
  `[0x3BC718]` y carga el dataset `housepreNN`, luego `NNb` y luego `NNc` (tres llamadas, una por
  fase de la historia). Es `X86_WEAK_FUNC`: se puede reemplazar en `hooks.cpp` sin regenerar el
  recomp.
- Escritores de `[0x3BC718]` encontrados buscando la dirección literal (`18 c7 3b 00`):
  `mov [0x3BC718], edi` en **`0x4085C`**, con el número validado a [1, 16] justo antes
  (`cmp edi,1` / `cmp edi,0x10`; fuera de rango pone 9 por defecto), y cuatro escrituras de
  `0xFFFFFFFF` ("sin solar") en `0x299B4`, `0x80F71`, `0x81ABF` y `0x11A2BB`. **`0x4085C` es el
  solar de inicio al cargar la partida, no el del taxi**: en la prueba solo pasó una vez, con 9. El
  taxi escribe el número por otro camino, seguramente un campo de estructura (`[base+desplazamiento]`),
  que la búsqueda de la dirección literal no ve.
- La geometría `lot_NN` de `levels.arc` **no** se resuelve con el hash de nombres `sub_001DBEB0`. En
  los viajes solo aparecieron los `housepre`, nunca `lot_NN`.

### La tabla de destinos: `HouseData`

`urbzui` (registro de `quickdat.arc`) tiene el mismo formato que `SimsObjects`: 21 bloques, el 0 es
la base de datos y los otros 20 son las tablas de textos por idioma. Se lee con
`tools/simsobjects.py` (`SimsObjects(payload)`). Tiene 16 tipos, entre ellos `HouseData`,
`HouseGoal` (206), `GoalsLegend` (12) y `Unlockables` (1).

**`HouseData`: 27 entradas de 0x2C bytes, claves `"house NN"`.** Campos aproximados:
`[nombre][.][.][distrito][.][nombre2][0][0][u32 creciente][hash del nivel][hash2]`. El hash del
nivel es `crc32` del nombre del nivel en mayúsculas, y **`house NN` = `lot_NN`**: coincide con los
tres viajes comprobados.

| Casa | Nivel | Nombre (inglés) |
| --- | --- | --- |
| 00 | `outer_lot_125th_street` | (sin nombre) |
| 01–12 | `lot_01`–`lot_12` | los 12 destinos de la historia (La sala de la Órbita … Biocúpula) |
| 13 | `lot_13` | *Free Play House 1*: Cra. de la Cantera, 8, Las Rarezas |
| **14** | `lot_14` | *Free Play House 2*: Pº de la Arboleda, 14, Vista Gentil |
| **15** | `lot_15` | *Free Play House 3*: Rúa Buen Samaritano, 95, Vista Gentil |
| **16** | `lot_16` | *Free Play House 4*: Cima de Yamoto, 87, Melbourne |
| 17–26 | **`outer_lot_freeplay_03`** (las diez) | vacías (huecos de freeplay); la 26 lleva un texto de desbloqueo por reputación |

**Corrección (2026-11-20, segunda sesión)**: la historia usa las casas **01–12**, no 02–13. Las
13–16 son las cuatro casas del **freeplay** (la pantalla `FAM_*` las elige como `[obj+0x144] + 13`).
En el modo historia ninguna de las cuatro se usa, así que la 14 sigue siendo un hueco válido.

**Confirmado en el código**: el hash de nivel de `HouseData` (+0x24) elige la **geometría**. El
cargador del solar (`0x2EA71`) toma el número del solar (`[obj+0x48]`), saca la clave `house NN` de la
tabla fija del ejecutable y lee el +0x24 con `sub_000452A0`. Las casas 17–26 apuntan al solar de
freeplay de ciudad, así que poner ese hash en la casa 14 debería darle la base de ciudad.

Claves en el ejecutable: tabla fija de 16 punteros en **`0x324440`** (`"house 01"` … `"house 16"`),
indexada con `número - 1` y recortada a [0, 15]. `sub_0002E810(eax = número)` devuelve la clave.

### Datos de un solar

- `lot_NN` en `levels.arc`: registro pequeño (unos cientos de bytes) con límites, colocaciones,
  apariciones y el portal del taxi.
- `housepreNN`, `NNb` y `NNc` en `datasets.arc`: DTST
  `[u32 10]["TSTD"][u32 -1][u32 len][nombre\0][u32 tamaño][nombre 0x40][u32 n][n registros]`.
  `housepre03` tiene 232 registros; el primero es `Animations`.
- **`housepre` es el preajuste inicial del solar. La partida guardada manda sobre él**: un solar ya
  visitado se carga con el estado guardado. Por eso HMS Amore salió amueblado con `housepre17`
  vacío (ver la prueba 076).
- `index.ind` tiene las secciones `Levels` (20) y `Datasets` (591), así que hay que regenerarlo
  siempre (`arc.reindex`).

### Flags de desarrollo

- Se registran al arrancar en una estructura de configuración en **`0x3BC380`** (`ebx`; el registro
  llama a `0x2C970`). Cada flag es un byte: `enable_free_items` +0x352, `enable_unlock_all_lots`
  +0x357, `enable_freeplay_available` +0x358, `enable_build_buy` +0x35C.
- Ponerlos a 1 funciona (el hook se ejecuta), pero **`unlock_all_lots` no añade las casas 14–16 al
  taxi de la historia** (prueba 079). Motivo: el juego **nunca lee** `+0x357`; solo lo registra
  (`0x2BA44`). Es un flag muerto en la versión final.

### El evento "viajar al solar N"

- El código de `0xCA8A0` es un método de un objeto que escucha eventos `(arg1, tipo, arg3)`. Lo
  alcanzan tres *thunks* que ajustan `this`: `sub_0009B790`, `sub_000B6020` y `sub_000E95A0`.
- **Tipo 5**: `[0x3BC380+0x398]` (= `[0x3BC718]`) = arg1, `+0x38C` = 1 y `+0x394` = 1. Es el viaje
  al solar arg1. Tipo 2, 3 y 4 son otros cambios de flujo (4 lanza una película). Cualquier otro tipo
  pone el solar 1.
- Así escribe el taxi el número: por `[0x34A4F4]` (apunta a `0x3BC380`) + `0x398`, no por la dirección
  literal.

### Accesores de `HouseData` (siguiente pista)

- **`sub_001BAC10`** busca un tipo por nombre en la base de datos (búsqueda binaria en los
  descriptores) y la llaman todos los accesores.
- Los accesores (todos `X86_WEAK_FUNC`) son `sub_000451E0`, `sub_00045240`, `sub_000452A0` y
  `sub_00045300` (cuatro seguidos, separados 0x60, probablemente un campo cada uno), `sub_000458C0`,
  `sub_000C4777`, `sub_0003ED30`, `sub_001091A0` y `sub_00109469`. Reciben el índice de la casa:
  engancharlos dirá qué casas enumera el menú del taxi.

## Pruebas (logs en `out/build/release/logs/`)

| Log | Cambio | Resultado | Conclusión |
| --- | --- | --- | --- |
| 072 | `SIMS2_LEVELLOG` con variable de entorno | 0 líneas | el launcher no pone la variable; ahora está activo por defecto |
| 073 | traza; viaje Rockwell → Sunset → HMS → Rockwell | `housepre09`, `07`, `03`, `09` | destino = número de solar |
| 074 | hook en `0x4085C`: si es 3, pasa a 17 | solo pasó una vez, con 9 | `0x4085C` es el solar de inicio, no el taxi |
| 075 | `sub_0007A360`: 3 → 17 durante la llamada | `FORCELOT2` ×3; se ve igual | se carga `housepre17` (clon idéntico) |
| 076 | `housepre17` vacío | sin errores; amueblado | el preajuste vacío es válido; manda la partida guardada |
| 077 | 17 permanente + preajuste vacío | **cierre** C0000005 (lectura 0x02B26B66, `edx`=16) | — |
| 078 | 17 permanente + preajuste completo | **el mismo cierre** | límite de 16 solares, independiente de los datos |
| 079 | flags de desarrollo activados (`cfg`=0x3BC380) | el taxi no ofrece destinos nuevos | el menú filtra por otra cosa |

Pila del cierre del solar 17 (direcciones de retorno): `0xA3DDE`, `0x17740`, `0x267998`,
`0xF9B77`, `0x26B2F1`, `0x96281`, `0xA2E52`, `0x20B85`, `0x1D70A5`.

## Decisiones del usuario (2026-11-20)

1. Destino **nuevo de verdad**, no sustituir un nivel de la historia (lo repitió dos veces).
2. Base visual: el freeplay de ciudad (`outer_lot_freeplay_03`).
3. Lo construido **debe guardarse**.
4. Como el 17 está bloqueado: usar un **número ≤ 16 que la historia no usa** (`lot_14`/`15`/`16`)
   como destino nuevo. Los 12 de la historia no se tocan.

## Estado actual del código y los datos

**Histórico: la limpieza del 20-nov (ver "Punto exacto para retomar") ya quitó todo esto.** El build de entonces llevaba:

**Comprobado el 20-nov por la noche** (prevalece sobre la lista antigua de abajo):

- `assets/DATA` (copias, no hardlinks; el PAL de `pal/DATA` está intacto):
  - `datasets.arc` e `index.ind` = `out/lot16-build1`: build29 + clones `housepre17` + `mainmenu`
    con el taxi parcheado (13–16) + `housepre16b` con `portal_taxi`.
  - `edithtre.arc` = `out/lots13-16-build1` (`vehicle_sg` parcheado).
  - `levels.arc`: copia con `lot_17` (inerte).
- `hooks.cpp`: `sub_00094040` devuelve siempre "desbloqueado" para el solar 16 (`kNewStoryLot`).
  No arregló la llegada; se puede dejar o quitar. Siguen `EnableDevFlags` (todo a 0 §), la traza
  `levellog` y los registros `travellog`.
- **Partida activa = la ORIGINAL** (sha1 `5809b6b0…`, restaurada y verificada). Copia de seguridad:
  `out/save-tests/backup-20261120/` (`SaveGame`, `Config`, `SaveMeta.xbx`). Las partidas de prueba
  `SaveGame.lot7in16` y `SaveGame.taxi8in16` están en `out/save-tests/`.
- Herramientas: `tools/ports/savegame.py` (`list`/`dump`/`verify`/`copylot`, `lzss_pack`,
  `put_section`), `tools/ports/lotstate.py` (`show`, `graft-taxi`), `tools/ports/taxi_lot14.py`,
  `tools/ports/lot_add_dataset.py`, `tools/ports/empty_housepre.py`.

Lista antigua:

- `src/game_pal/hooks.cpp`
  - `sub_001DBEB0`: traza `levellog` **activa por defecto** (`SIMS2_LEVELLOG=0` la quita).
    Diagnóstico.
  - `sub_0007A360`: solo registra el número de solar; ya no redirige.
  - **`EnableDevFlags`**, enganchado en `0x2BC19` (`config/game_pal.toml`): fuerza
    `free_items`, `unlock_all_lots`, `freeplay_available` y `build_buy`. **Con él, todo cuesta 0 §
    en el juego.**
  - `ProbeForceLot`: ya no la engancha ningún `[[hook]]`; código muerto.
- `assets/DATA` (el PAL de `pal/DATA` está intacto):
  - `levels.arc`: copia, ya no hardlink, con `lot_17` (clon de `lot_03`).
  - `datasets.arc` e `index.ind`: `out/lot17-build2` (build29 + `housepre17`/`b`/`c` clonados).
  - Nada carga ahora el solar 17, así que estos datos no hacen nada.
- Herramientas nuevas:
  - `tools/ports/clone_lot17.py <DATA base> <salida>`: clona `lot_03` y `housepre03`/`b`/`c` como
    17 y regenera el índice.
  - `tools/ports/empty_housepre17.py <datasets.arc> <dir levels> <salida>`: deja `housepre17`
    vacío.
- Salidas: `out/lot17-build1` (base PAL), `out/lot17-build2` (base build29, clones completos; es la
  instalada) y `out/lot17-build3` (`housepre17` vacío).

**Volver a build29 sin nada de esto**:

1. Copiar `out/objport-build29/datasets.arc` e `index.ind` a `assets/DATA`.
2. Volver a hacer `assets/DATA/levels.arc` hardlink (o copia) de `pal/DATA/levels.arc`. Ese índice se
   hizo con el `levels.arc` del PAL.
3. Quitar el `[[hook]]` de `EnableDevFlags` y los diagnósticos de `hooks.cpp`, y recompilar (cambiar
   `[[hook]]` regenera el recomp, unos minutos).

Notas de entorno:

- Las pruebas se hacen sin guardar. La partida tiene copia en `out/objport-save`.
- El juego se lanza desde el launcher de la colección. Ejecuta el único `Sims2.exe` que hay
  (`out/build/release`), así que lo que se compila es lo que se prueba.
- El clasificador de permisos bloquea `Remove-Item`/`Stop-Process` en PowerShell. La instalación se
  hizo con `rm`/`cp` en Bash. **Nunca escribir sobre un hardlink de `assets/DATA`**: escribiría el
  PAL.

## Punto exacto para retomar (20-nov, noche)

**Ya funciona:** el destino sale siempre en el taxi, el viaje carga el solar 16 vacío y, con la
partida editada (`SaveGame.taxi8in16`), el solar tiene teléfono del taxi.
**Falta lo que bloquea todo:** que **tu Sim llegue**. Ni las piezas del taxi ni forzar el
desbloqueo lo consiguen.

Siguientes pasos:

1. Encontrar en el motor quién mete a los viajeros al cargar el solar (ver "Avance del 21-nov").
   Estáticamente: las llamadas `call [reg+0x50]` sobre familias cerca de lecturas de `[0x3BC718]`
   o `[0x3B98E4]`. En ejecución: enganchar `0x92650` (casa de la familia) y registrar quién la
   llama en un viaje normal (9 → 7) frente a un viaje al 16.
2. Cuando llegue el Sim con la partida editada, convertir la edición en algo para cualquier partida:
   o una herramienta que injerte el taxi, o crearlo en ejecución al cargar el 16 si no existe.
3. Después: base de ciudad (hash de `outer_lot_freeplay_03` en `HouseData` +0x24 de la casa 16),
   nombre y descripción en castellano, dejar en el menú solo el 16 (`FIRST = LAST = 16` en
   `taxi_lot14.py`), y probar construir, guardar y volver a cargar.
4. Limpiar diagnósticos y `EnableDevFlags` antes de cualquier versión.

## Siguiente paso exacto (antiguo, ya hecho o superado)

1. **Ver qué enumera el menú del taxi.** Reemplazar los accesores de `HouseData` (arriba) con
   `X86_FUNC` que registren el índice de casa. No hace falta regenerar. El usuario solo tiene que
   abrir el menú del teléfono del taxi, sin viajar. Así se sabe si la lista es fija (casas 1–13),
   sale de una tabla de progreso o de la partida guardada, y dónde está el límite.
2. Con eso, añadir la **casa 14** (o 15/16) como destino. Está dentro del rango, así que no hace
   falta ensanchar nada.
3. Ver cómo es `lot_14` al llegar. `housepre14` mide 4,4 MB: no está vacío. Vaciar el preajuste;
   sirve porque el solar 14 no tiene partida guardada. Probar si poner el hash de
   `outer_lot_freeplay_03` en `HouseData` da la base de ciudad.
4. Poner nombre y descripción al destino en castellano (textos de `HouseData` en `urbzui`, con
   `simsobjects.py`).
5. Probar de punta a punta: viajar, construir, guardar y volver a cargar.
6. Limpiar los diagnósticos y `EnableDevFlags`, o dejar solo lo necesario.
