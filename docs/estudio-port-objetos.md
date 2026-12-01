# Estudio: portar objetos de los otros Sims de consola a Los Sims 2

Fecha: 2026-11-16, actualizado el 17-nov (fases 1–4 superadas). Fuentes: inspección binaria de los
discos extraídos de los cuatro juegos (este repo y los tres ports terminados, solo lectura) y
documentación comunitaria (TCRF, QuickBMS).

## Conclusión

**Es viable, y la pareja Urbz → Sims 2 es la ruta de menor riesgo.** Los cuatro juegos son el
mismo motor de consola de Maxis en evolución, con los mismos archivos de datos (`.arc`), el mismo
sistema de comportamiento (árboles SimAntics/Edith serializados como IFF 2.5, el formato clásico
de Los Sims 1 de PC) y la misma plataforma (Xbox: texturas DXT swizzled idénticas). No es un
"copiar y pegar": los contenedores y los formatos de registro cambian de versión entre juegos, así
que hace falta una herramienta de conversión. Pero no hay ningún muro conceptual.

## Evidencia

### Mismo linaje de datos (verificado en binario)

| | Sims 1 (2003) | Bustin' Out (2003) | Urbz (2004) | Sims 2 (2005) |
| --- | --- | --- | --- | --- |
| Contenedor `.arc` | v0 (tamaño + ceros) | v0 | v1 (`0x00010000` + FILETIME) | v1 |
| Comportamiento | dentro de datasets | `scripts.arc` | `edithtre.arc` (IFF 2.5) | `edithtre.arc` (IFF 2.5) |
| Catálogo/datos | `datasets.arc` | `datasets.arc` | `datasets.arc` | `datasets.arc` |
| Modelos | `models.arc` | `models.arc` | `models.arc` | `models.arc` (fourCC `MODL`) |
| Índice | `index.ind` | `index.ind` | `index.ind` | `index.ind` |

- `edithtre.arc` de Urbz y de Sims 2 contienen blobs **`IFF FILE 2.5` con chunks `BHAV`**
  ("JAMIE DOORNBOS & MAXIS") — el formato SimAntics documentado por la comunidad de Sims 1 PC
  durante más de veinte años.
- **352 nombres de árboles/objetos comunes** entre los `edithtre.arc` de Urbz y Sims 2
  (`plant_floor_cactus`, `electronics_tv_plasma_1x3`, `npc_maid`, `seating_chair_sg`,
  `bookshelf_sg`, sufijo `_sg` = SimAntics global). Sims 2 es una iteración directa del motor de
  Urbz; TCRF documenta además restos de Urbz dentro de Sims 2 de consola.
- Las cabeceras de registro difieren: Sims 2 añade fourCC por registro (`MODL`, `EDTH`) y nombre
  con longitud-prefijo; Urbz usa otro layout (tamaño + nombre inline). El contenido (IFF, DXT)
  es el mismo linaje.

### Qué es un "objeto" completo en este motor

1. Modelo (`models.arc`) — formato de malla propio, versión distinta por juego.
2. Texturas (`textures.arc` / `rletextu.arc`) — DXT de Xbox, idénticas entre juegos.
3. Animaciones (`animatio.arc`) — dependen del rig; Urbz↔Sims 2 comparten tecnología de
   personajes, Sims 1/BO tienen rigs más antiguos.
4. Árbol de comportamiento (`edithtre.arc` / `scripts.arc` / datasets) — BHAV SimAntics; el
   conjunto de primitivas y los globals difieren por juego (los 352 nombres comunes ayudan).
5. Entrada de catálogo + datos (`datasets.arc`) — precio, anuncios de necesidades, bindings de
   animación (visto en binario: tablas `Animations` por objeto). **Clave (2026-11-16): cada
   registro de datasets incrusta sus propias texturas** (secciones `Textures` con registros
   `LFXT` serializados igual que en `textures.arc`: píxeles en payload+0x20, bpp en
   payload+0x1a, 4=DXT1 / 8=DXT3). Los objetos y casas (`housepre*`) cargan de ahí, no de
   `textures.arc`. El registro de datasets de un objeto es la unidad natural a clonar/importar.
6. Strings localizadas (`datasets.arc`/`quickdat.arc`, UTF-16 — ya sabemos por Urbz PAL que el
   idioma vive ahí).
7. `index.ind` — índice de offsets que habrá que regenerar o invalidar.

## Formato `.arc` (RE completado, 2026-11-16)

`tools/arc.py` implementa esto. Validado con round-trip **byte a byte en los 59 contenedores
reales de los cuatro juegos** (17-nov, con el modelo de directorio corregido; el resto son
stubs o, en Sims 1, formatos pre-contenedor: audiostr/movies/samples).

- Cabecera: v0 (Sims 1, BO) `[u32 dir_offset]` (4 bytes); v1 (Urbz, Sims 2)
  `[u32 dir_offset][u32 0x00010000][u64 FILETIME]` (16 bytes).
- Registros: rangos de bytes opacos localizados solo por el directorio. `datasets.arc` (v0 y
  v1) los alinea a 0x1000; el resto los empaqueta seguidos. En Sims 1 models/rletextu el orden del
  directorio no coincide con el orden físico.
- Directorio (corregido 2026-11-17): `[u32 count]` y por entrada
  `[u32 hash][u32 offset][u32 size][nombre cstr][u64 FILETIME]`. El hash es
  `crc32(nombre.upper())` (100 % en `datasets`, `edithtre` y `quickdat` de Sims 2) y **el
  directorio está ordenado por hash** en los cuatro juegos: el motor busca por hash, así que una
  entrada nueva va en su posición de hash. Lo que antes se leía como `unk` del directorio y
  `unk2` por entrada era este hash desplazado una posición. `audiostr.arc`/`movies.arc` ponen
  el directorio **delante** (dir_offset == fin de cabecera) con los registros detrás,
  alineados a 0x800, y lo cierran con un u32 0.
- Dentro de cada registro, cabecera propia por juego: Sims 2 `[u32 tipo][fourCC][u32 -1]
  [u32 lenNombre][nombre][u32 tamaño][payload]`; Urbz `[u32 tipo][12 bytes 0][u32 tamaño]
  [payload = nombre cstr + datos]`; v0 el payload empieza directamente con el nombre.
- `index.ind` / `index1.ind` (formato cerrado 2026-11-17): `[u32 n]`, `n` u32 = pares
  (offset del nombre, offset de los datos) de n/2 secciones, `[u32 tamaño del archivo]`; luego
  cada sección: nombre cstr alineado a 4 y `[u32 k][k hashes][k × (offset, tamaño)]`, **copia
  exacta del directorio** del `.arc` cuyo nombre son los 8 primeros caracteres de la sección
  (22 secciones verificadas). **El juego lee de aquí offset y tamaño** al menos de `quickdat`:
  con `SimsObjects` crecido solo por una cadena nueva y el índice viejo, excepción en el
  arranque (lectura de guest 0x8, dentro de una búsqueda de recurso 0x10C). `arc.py index` lo regenera (idéntico byte a byte desde los arcs originales).

## Plan propuesto (fases incrementales)

1. **Herramientas `.arc`** — **HECHO** (`tools/arc.py`: list / verify / extract / repack /
   put / index / roundtrip; `index.ind` cerrado el 17-nov).
2. **Prueba de humo** — **SUPERADA** (2026-11-16, con el usuario mirando). Relleno magenta de
   las 7951 texturas incrustadas en 563 registros de `datasets.arc` (edición del mismo tamaño,
   offsets preservados, `index.ind` intacto): el juego arranca, el globo del vecindario entero
   sale magenta y la fuente del título muestra el patrón; sin excepciones en el log y
   rendimiento normal según el usuario. El juego acepta archivos reempaquetados por
   `tools/arc.py`. Dos lecciones: (a) parchear solo `textures.arc` **no** cambia nada visible
   en solares/menú — esas copias no son las que carga el juego; (b) los hardlinks de `assets/`
   hay que romperlos antes de escribir (se restauraron al terminar; PAL verificado por SHA-1).
3. **Clon de catálogo** — **SUPERADA** (2026-11-17, partida del usuario, sin guardar):
   `zzz_counter_red_tiles`, clon de la encimera alicatada roja con GUID 0x5A5A0001 y textos
   propios, aparece en Comprar → Superficies como "Encimera alicatada (clon)" con su
   descripción, 210 §, icono y atributos; se coloca con su modelo y texturas, cobra 210 § y la
   simulación sigue sin errores con él en el solar. Herramientas: `tools/simsobjects.py`
   (formato abajo) y `tools/objclone.py`, que escribe los tres `.arc` y el `index.ind` nuevo.
   - Corrección al 16-nov: `index.ind` **sí** importa (ver formato `.arc`). Un `datasets.arc`
     desplazado funcionó, pero un `quickdat.arc` con otro tamaño sin índice regenerado falla
     al arrancar.
   - El clon de `datasets` del 16-nov (`counter_red_tiles2`, penúltimo) estaba fuera de orden de
     hash y no era localizable; ahora `arc.py put` inserta en orden.

### `SimsObjects` (quickdat.arc), formato cerrado 2026-11-17

- 21 descriptores `[u32 0x18][ofs][tam][ofs_fix][tam_fix][0]`: bloque 0 (la base de datos) y 20
  tablas de cadenas, una por idioma (1 inglés EE. UU., 2 inglés RU, 3 francés, 4 alemán,
  5 italiano, **6 español**, 7 neerlandés, 8 danés, 9 sueco, 10 noruego, 11 finés, 12–20
  vacías). Cada bloque va seguido de su tabla de reubicación; relleno de alineación `0xFA`.
- Reubicación: palabras u32; bits bajos 0/2/3 = 1/2/3 punteros seguidos en `palabra & ~3`;
  bits bajos 1 = `palabra >> 2` punteros a partir del offset de la palabra siguiente.
- Bloque 0: `[1][→"simsobjects"][18 tipos][u32 0x5C398, sin identificar][0][0]`, 18
  descriptores `[→nombre][→datos][→claves|0][cuenta][tamaño]` (claves = array de punteros a
  nombre, ordenado), arrays tipados, un heap de arrays `[cuenta][elementos]` (el puntero señala
  el primer elemento) y el pool de nombres. Tipos: `ObjDefinition` (1069 × 0xC4: el OBJD de
  SimAntics, versión 138 como Los Sims 1 PC; GUID en +0x1C, precio u16 en +0x24),
  `ResFile` (508 × 0x48, uno por objeto, mismo nombre que su registro de `edithtre`),
  `ObjDefinition::ResData`, `PropRef`, `AnimRef`, `ObjLightDef`, etc.
- `ResFile`: +0x00 lista de sus `ObjDefinition`; +0x0C `crc32(nombre.upper())`; +0x10 `STR#`
  (etiquetas en inglés); +0x14 textos de interacción localizados; **+0x1C CTSS (catálogo):
  `{0x7D0, →nombre, →descripción, →categoría}`**; +0x34 → `ResFile` semiglobal. El resto de
  campos (+0x04..+0x30) son tablas de recursos aún sin nombrar.
- Las cadenas: en ejecución la tabla del idioma va pegada tras el bloque 0, así que todos los
  punteros cuentan desde el inicio del bloque 0 y el bloque 0 apunta a la *ranura*
  (`tamaño_bloque0 + 4·índice`). 7001 ranuras, cada una referenciada una sola vez.
- `simsobjects.py` reconstruye el registro idéntico byte a byte; cada inserción desplaza
  posiciones y valores de puntero. Comprobado tras el clon: las 307 204 palabras del bloque
  original y sus 61 449 punteros caen en su posición desplazada; solo cambian las dos cuentas.
4. **Port de arte** — **SUPERADA** (2026-11-17): "Perros jugando al póker"
   (`art_wall_poker_dogs` de Los Urbz, que Sims 2 no tiene) sobre la conducta de
   `art_wall_painting_01`. Sale en Comprar → Decoración con nombre, descripción, icono y vista
   previa giratoria; se cuelga en la pared y se ve con marco y lienzo de Urbz. Herramienta:
   `tools/objport.py` (+ `tools/modl.py`). Detalles en "Arte de objetos" abajo.
   Plan original (cualquiera de los tres juegos → Sims 2): malla convertida al formato MODL
   de Sims 2 + texturas copiadas, montada sobre el comportamiento clonado de un objeto nativo
   equivalente (silla ajena sobre BHAV de silla nativa). Aquí ya hay contenido jugable.
5. **Port completo Urbz → Sims 2**: traer también el BHAV. Requiere mapear las primitivas y
   globals que difieran (los árboles comunes entre ambos juegos sirven de piedra Rosetta:
   comparar el mismo árbol en ambos para derivar el diff de opcodes). Con hooks del recomp se
   puede trazar la VM de SimAntics en ejecución, un lujo que ningún modder de consola ha tenido.
6. Sims 1 / Bustin' Out: solo arte por la vía 4; su comportamiento se reescribe en términos de
   Sims 2 (contenedor v0 y motor demasiado anteriores para un port directo de BHAV).

### Arte de objetos (2026-11-17)

- **Enlace objeto → arte**: `ObjDefinition`+0xC0 → `ObjDefinition::ResData`, cuyo +0x00 es la
  lista de hashes de modelo y +0x1C el hash del icono (textura y shader `<x>_action_queue`).
  Un port necesita su propio `ResData` (`simsobjects.clone_object(models=, icon=)`).
- **`DTST`** (registro de `datasets.arc`): `[nombre 0x40][u32 n]` y n entradas
  `{sección[0x20], crc32(nombre), tamaño, relleno, [relleno bytes], registro}`; el relleno
  alinea los registros anidados a 0x1000 absolutos. Los 591 registros se recorren exactos.
  Cada objeto lleva sus texturas, shaders y modelo; `mainmenu` precarga los árboles de 502
  objetos; `housepreNNb` anida los registros completos de los objetos de cada solar.
- **El catálogo de Comprar** carga icono y vista previa **por hash desde los `.arc` globales**
  (`textures/shaders/models.arc`); por eso el arte del port también va ahí (sin eso: icono en
  blanco hasta colocar el objeto).
- **`MODL`** (lector `sub_001E3AD0`, acepta v57–58; formato completo en `tools/modl.py`): los
  3631 modelos de Sims 2 y los 1993 de Urbz (v53) se analizan hasta el último byte. v53 → v58:
  normales de 3 bytes + `0x7F` y 4 ceros menos al final (lo que hizo Maxis: 66 de 645 parejas
  salen idénticas tras convertir, el resto difiere solo en valores reexportados).
- **`TXFL`**: Urbz v8 y Sims 2 v9 tienen el cuerpo idéntico (489 parejas byte a byte); solo
  cambia la cabecera del registro.
- **`SHDR`**: Sims 2 solo acepta v22 (Urbz v20). Los dos miden 228 bytes en 1477 de las 1531
  parejas con el mismo nombre. Conversión directa (`objport.py`, modo `direct`, 18-nov): de las
  parejas compartidas se toma la que tiene el cuerpo de Urbz más parecido (mismas palabras de
  flags +0 +4 +8 +112 +116 +132 +136 y luego más palabras iguales); cada palabra en la que esa
  pareja coincide con la nuestra toma su valor de Sims 2, el resto y los hashes de textura se
  quedan. Validado dejando fuera cada pareja: 1265/1477 salen idénticos al shader de Maxis (solo
  cambiar +12, como hacía la versión del 17-nov: 436). Cambios típicos que aprende: bit 0x4000
  en +4, color 1.0 → −1.0 en +48..+56 junto a +132=0 y +136=1, +120 0.01 → 0.0100001. Si el
  shader no mide 228 bytes, plantilla de Sims 2 con el hash de su textura cambiado (modo
  `template`, el que se probó en la fase 4 y en la tanda 1 del 17-nov).
- **Modelos articulados** (18-nov): el opcode 1 de las primitivas `MODL` lleva `[articulación,
  ranura, ?]`; las partes colgadas de articulaciones > 0 solo se dibujan si el objeto tiene
  **esqueleto** (`CHRC`, mismo nombre que el modelo) posado por una **animación**. Sin eso, de
  "Pellizquitos" solo se veía la rejilla de la base. En el `ResData`: lista de modelos
  `[modelo, 0, animación, …]` (patrón nativo, p. ej. `flies` → `flies_A_00`) y **+0x20 = hash
  del esqueleto o 0** (siempre una de las dos: 246/145 en Sims 2, 241/206 en Urbz).
  - `ANIM`: Urbz v16 → Sims 2 v18 = añadir un u32 0 al final (lista nueva de entradas de 80
    bytes, vacía). Formato completo sacado del lector `0x1F8D60` (acepta v17–18) en
    `tools/modl.py`; las 3221 animaciones de Urbz y las 3426 de Sims 2 se leen exactas.
  - `CHRC`: el registro de Urbz es `[nombre][cuerpo]` y el cuerpo es el v9 de Sims 2 tal cual
    (25 de los 61 nombres comunes idénticos byte a byte, 18 más solo con valores reexportados).
    El lector `0x216C35` solo acepta v9.
  - Luces de modelo: la lista de 28 bytes de la cabecera `MODL` son luces `{u16 tipo, u16,
    u32 articulación, color RGB, f32, radio}` (lámparas nativas; en Urbz los acuarios). Una luz
    en una articulación de un objeto sin esqueleto lee una tabla de poses nula: al comprar el
    acuario sin el +0x20 el juego cayó (lectura en guest 0x388 dentro de `0x1A9330`, llamada
    desde `0x5337D`). Con el +0x20 puesto, el acuario se compra, ilumina de azul lo que tiene al
    lado y los peces nadan.
  - Urbz no pone la animación en el `ResData` de estos objetos (la arranca su conducta); el port
    usa `o_<modelo>` de `animatio.arc` de Urbz, que existe para los seis.
- `arc.py put` conserva los offsets de todos los registros existentes (los nuevos van al final),
  así ninguna copia o caché de los originales queda invalidada.
- Bustin' Out usa `MODL` v1, un formato distinto: queda fuera de esta herramienta.

### Objetos funcionales (tanda 3, 18-nov)

Los Sims los usan porque la conducta, las casillas y los huecos de uso son los de una **base
nativa de la misma semiglobal** (`ResFile`+0x34: `bed_sg`, `seating_sofa_sg`, `table_sg`…), con
la misma disposición de casillas (`sub_index` = campo u16 11 del OBJD, igual en ambos juegos).
`objport.py` con `"full": true` (`art_full`):
- Toma de Urbz **todo** el `ResData` de cada casilla que dibuja, emparejadas por orden. La casilla
  no mueve el origen del modelo: `bed_single_brass` es el mismo modelo en los dos juegos y Urbz
  lo dibuja desde la casilla 3 y Sims 2 desde la 2.
- Lista del `ResData` = **un grupo de 32 bytes (8 palabras) por estado gráfico**: `[modelo, ?,
  animación, 0, 0, ?, clave, 0]`, y la cuenta que la precede es el número de **grupos**, no de
  palabras (comprobado en todos los `ResData` de Sims 2 y Urbz: cada grupo empieza por un
  modelo). El motor (`0x50A3C` → `0x53430`) busca el grupo cuya **palabra 6** es el estado
  pedido y dibuja su modelo con su animación. `bed_single_brass` tiene 14 estados (made, unmade,
  getin, getout, sleeping_restless, sleeping_still, make, getin_unmade, relax, sleep_to_relax,
  relax_to_sleep, read, read_to_relax, relax_to_read; claves 0–13) y cada lado de
  `bed_double_brass` 30 (además cuddle*, woohoo*, wake_up, woohoo_reject); las de Urbz, 8, con
  los mismos nombres y claves que los 8 primeros. **Así es como la conducta pide una animación de
  objeto: por el estado gráfico, no por nombre ni por posición en el `DTST`.**
  Hasta build12 la cuenta se leía y escribía en palabras: la cama copiada tenía 2 estados donde
  hacían falta 14, con una cuenta (16 «grupos») que hacía leer basura detrás de la lista. De ahí,
  según lo que hubiera detrás, el cierre al levantarse (modelo `book` dibujado; `[obj+0x118]`
  nulo en `0x519B0`), el Sim sin tapar, la manta sin animar y el Sim atascado en la cama
  individual (todo lo vio el usuario probando). Desde build13 cada estado de la base lleva la
  animación de su mismo sufijo en el esqueleto de Urbz (`o_bed_single_brass_relax` →
  `o_bed_single_futon_relax`), y los decorativos copian el grupo 0 de su base (palabra 5 = −1).
  `clone_object` sustituye varios `ResData` por objeto (camas dobles): al insertar la clave de
  la primera copia se desplazaba la tabla y el lado izquierdo se quedaba con el de la base.
  **Probado por el usuario (build13, 18-nov):** todas las camas de Urbz, individuales y dobles,
  con todas sus animaciones y el Sim tapado; los decorativos animados y se pueden admirar.
- Las animaciones que Urbz no tiene se crean con el nombre `o_<esqueleto Urbz>_<sufijo>`: la de
  la base tal cual si el esqueleto es igual (`_same_rig`: futón, punk, isabelina, industrial)
  o, si no, `sleeping_still` del mismo esqueleto de Urbz (tapado, el estado en que acaba
  `getin` y empieza `getout`). `_order_animations` deja la sección `Animations` del `DTST` en el
  orden de la base (no es lo que elige la animación). El hook de diagnóstico `SIMS2_HASHLOG=1`
  (`src/game_pal/hooks.cpp`, `sub_001DBEB0`, el hash de nombres que admite continuar un hash)
  mostró que no se compone ningún nombre de animación de objeto. Sofás, sillas, mesas,
  librerías y lámparas no tienen estados que falten.
- Bases: sofá 3×1 `seating_sofa_modern_3x1`, 2×1 `seating_sofa_loveseat_groovy`, sillón
  `seating_chair_comfy_modern`, silla `seating_chair_dining_plain`, camas `bed_single_brass` /
  `bed_double_brass`, mesas `table_end_modern_1x1` / `table_desk_normal_2x1` /
  `table_dining_cheap_red_2x2` / `table_modern_3x2`, librería `bookshelf_cheap`, lámparas
  `lamp_floor_modern` / `lamp_wall_modern`. 86 objetos; GUID 0x5A5A0301…0x5A5A0861.
- **Tanda 4 (build15, 18-nov, sin probar aún):** baño y equipos de música, 18 objetos, GUID
  0x5A5A0871…0x5A5A0991. Bases: inodoros `plumbing_toilet_industrial`, duchas
  `plumbing_shower_hitech`, bañeras `plumbing_bathtub_ornate_2x1`, jacuzzi 2×3
  `plumbing_hottub_japanese`, lavabos de encimera y fregaderos `plumbing_sink_counter_modern`, de
  pie `plumbing_sink_floor_porcelain`, boombox `electronics_stereo_boombox2`, equipo
  `electronics_stereo_expensive`, gramola `electronics_stereo_jukebox`. Las animaciones de
  inodoros, duchas y bañeras de Urbz no llevan `o_` (`plumbing_toilet_deco_up_clean`):
  `art_full` busca el sufijo con y sin prefijo, y los estados "atascado" del inodoro de Sims 2
  usan los de "sucio" (`SUFFIX_SUBST`; en Urbz no se atascan). La palabra 1 de los grupos (en
  Urbz un puntero, en Sims 2 un hash: chorro de agua, etc.) se queda la de la base. Fuera:
  los que Sims 2 ya tiene con el mismo modelo (inodoros `ornate`/`public`, ducha `hitech`,
  bañera `ornate`, lavabos `double_basin`/`retro`/`public`), el jacuzzi 3×3 (su base de
  10 casillas, `antigrav`, tiene otros estados y modo escultura) y las teles (las de Urbz
  ocupan 1 casilla, las de Sims 2 3).
  **Probado por el usuario (18-nov):** todos se usan sin cierres.
- **Tanda 5 (build16, 18-nov, sin probar aún):** 53 objetos, GUID 0x5A5A09A1…. Plantas de
  suelo (7, base `plant_floor_cactus`), puertas (12, `door_plain`), ventanas (12,
  `window_4panemix`), expendedoras (6, `electronics_vending_drink` / `_hotdog`; las de comida de
  Urbz valen 2 § y se ponen a 1200), recreativa scifi (`electronics_arcade_01`), barras (3,
  `drinkbar_contemporary`; sin nombre en Urbz, que solo las tiene en solares comunitarios: el
  manifiesto les da nombre en es/en), tele de pared dorada (`electronics_tv_plasma_1x3`),
  lámparas bidón y mechero (`lamp_floor_expensive` / `lamp_floor_boom`), alfombras 3×3
  (`rug_expensive`), papeleras (`trashcan_interior_stainless`), y cocina emparejada a mano
  (Urbz `appliances_*_sg`, Sims 2 `food_*_sg`): neveras → `refrigerator_modern`, cocinas →
  `stove_modern` (las de Urbz sin esqueleto: estáticas), lavavajillas → `counter_dishwasher`.
  `SUFFIX_SUBST` es ahora una lista de (regex sobre el sufijo de la base, sufijo de Urbz):
  plantas healthy/replant → normal/alive, wilted → dying; neveras open/open_loop → inuse,
  close → off; barras `*_nobottle` → bottle_off, el resto → bottle_on. Se buscan también las
  animaciones con prefijo `o2a_` y las que los estados de Urbz usan con nombre de otro objeto
  (`drinkbar_tapioca` reproduce `drinkbar_biker_bottle_on`). Una animación de Urbz con un nombre
  que Sims 2 ya tiene (las genéricas `o2a_electronics_vending_*`) se lleva la de Sims 2, como los
  shaders. Fuera: pachinko (un shader de Urbz con 3 texturas, que la conversión no admite),
  plantas de encimera y mesa (Sims 2 no tiene base), farola automática y puerta de ascensor
  (sin nombre de catálogo), fuentes, muro de grafiti, jacuzzi 3×3, cafeteras.
- **Tanda 6 (build31, 21-nov, sin probar aún):** 36 objetos, GUID 0x5A5A0CF1…, nombres
  `zzzz_` (van detrás de todos los `zzz_`: con `zzz_` caerían entre los ya portados y les
  cambiarían el índice, que las partidas guardan). Encimeras (9, base `counter_cheap1`:
  misma altura de 1,0; Sims 2 no tiene esquinas y sus 3 estados son limpia/sucia/sucia, así
  que todos llevan la pieza recta de Urbz; las piezas `<modelo>_sink_base`/`_sink_countertop`
  van como `extra_models`, porque el fregadero de encimera las busca por nombre; fuera
  `counter_commercial`, cuyo modelo ya existe en Sims 2 con ese nombre). Armarios y cómodas
  (9, `transition_cas_dresser_groovy`, 2 casillas; estados `[1, 0, 1, 2]`: Sims 2
  open/closed/opening/closing, Urbz closed/open/close). Alfombras (5: 2×1 y 4×2 sobre
  `rug_modern_2x2`, la 2×3 sobre `rug_heart_3x3`). Cafeteras `espresso_deco`/`_foundry`
  (`food_espresso_machine`, estáticas), nevera y cocina retro (como las de la tanda 5),
  palmera (`plant_floor_cactus`) y decorado de 1 casilla sobre `art_sculpture_japanese`
  (cono, respiraderos, parquímetro, 3 columnas, buzón). Opciones nuevas del manifiesto:
  `states` y `extra_models` (`art_full`). Fuera: lavaplatos tradicional y procesador (mismo
  nombre de modelo que en Sims 2), barbacoa de salchichas (3 casillas), boca de incendios
  (modelo descentrado), expendedora de periódicos (sin icono), helecho de mesa.
- **Tanda 7 (build33, 21-nov, sin probar aún):** 19 objetos, GUID 0x5A5A0F31…0x5A5A1071,
  nombres `zzzzz_` (detrás de los `zzzz_` de la tanda 6). Las casillas se comparan con el
  campo u16 11 (`sub_index`) de cada ObjDefinition; el OBJD sigue el orden de campos de Los
  Sims 1 (FreeSO `OBJD.cs`) desplazado 2 palabras (la versión ocupa 2).
  - Fuentes `plumbing_fountain_dh` y `_grinding` sobre `plumbing_fountain_love`: las tres son
    4×4 (17 ObjDefinition) y dibujan desde la casilla 0. La de Sims 2 tiene un solo estado
    (`water`, siempre encendida); las de Urbz, 6 (off/on × none/first/second). `SUFFIX_SUBST`
    nuevo: `water` → `on_none`. Precio 550 (el de la base; en Urbz valen 50 porque son de
    solar comunitario). La `_grinding` no tiene nombre en Urbz: el manifiesto le da uno.
    Llevan 17 GUID cada una, así que van separadas 0x20.
  - Teles `electronics_tv_milkcrate` y `electronics_tv_biker_1x3` sobre
    `electronics_tv_cheap_stand`. **Las teles de Sims 2 ocupan 1 casilla** (`0 ffff 0*`: 3
    ObjDefinition en la casilla 0; lo de "3 casillas" de antes era la cuenta de ObjDefinition).
    `cheap_stand` tiene la palabra 5 como Urbz (0 apagada, 1 encendida). Estados: Sims 2 tiene
    6 (0–5) y Urbz 5, así que `states` `[0,1,2,3,4,1]`. La pantalla usa `tv_screen_search`, un
    shader que tienen los dos juegos.
  - Cabina de inodoro `plumbing_stall_cozmo` sobre `plumbing_toilet_stall` (misma disposición y
    los 4 estados con los mismos sufijos), 400 §. Puerta de ascensor `door_elevator_ornate` sobre
    `door_plain` (5 estados iguales) y farola `lamp_auto_01` sobre `lamp_floor_modern` (off/on):
    las dos sin nombre en Urbz, que el manifiesto les da. Ventana `window_chainfence` sobre
    `window_4panemix`: el modelo y los shaders ya estaban en Sims 2 con ese nombre (se usan
    los suyos), pero no había objeto de catálogo.
  - Plantas de encimera (6) y helecho de mesa sobre `art_plant_wild` ("Florero victoriano").
    Son articuladas (hasta 17 huesos) y su estado `alive` posa los huesos; la base no tiene
    animación. **Cambio en `art_full`:** si el estado de la base no tiene animación y el de Urbz
    sí, se usa la de Urbz (sin ella las piezas quedarían en el origen). Ningún objeto anterior
    del manifiesto cae en este caso (comprobado antes del cambio), así que no cambia nada de lo
    ya portado. Categoría "Plantar" de Urbz PAL corregida a "Planta". **Sin comprobar** que la
    base se pueda poner sobre encimeras y mesas: en el OBJD no hay un campo que lo distinga
    claramente (el `SlotID`, campo 20, vale 0x81 en las lámparas de mesa y 0x80 en las de pie,
    pero 0 en los floreros). Lo decide la conducta clonada de la base.
  - Decorado de 1 casilla sobre `art_sculpture_japanese`: antena, tendedero, tablones (sin nombre
    en Urbz) y arco de neón.
  - Fuera: tapa de alcantarilla (sin icono, como la expendedora de periódicos), contenedores
    (2 casillas en x; la única base decorativa de 2 casillas, `scenery_shrub_2x1`, va en y),
    altavoces, diana, buffet y aparatos de habilidad (otras disposiciones de casillas).
- Pendiente: pachinko (shaders de 3 texturas), contenedores (girar el modelo 90° sobre
  `scenery_shrub_2x1`), lavaplatos tradicional y procesador (renombrar el modelo).

### Suelos y paredes (build17, 18-nov, sin probar aún)

- El catálogo de Construir es el registro `SimsTiles` de `quickdat.arc`, con el mismo formato
  que `SimsObjects` (bloques, tablas de texto en 20 idiomas, fixups) y tipos sin claves:
  `FloorTile` (0x18: +0 categoría, +4 nombre, +8 precio por baldosa, +0xC hash del
  shader/textura, +0x10, +0x14), `WallTile` (0x14: +0 categoría, +4 nombre, +8 hash, +0xC,
  +0x10) y `FloorSet`/`WallSet` (una instancia: array con cuenta de punteros a las piezas del
  catálogo; `FloorSet` tiene 67 de los 73 suelos).
- Categorías de Sims 2: 1–5 las del catálogo (no van con el precio, 4–13 §), 0 baldosas
  invisibles y terreno, 0x19 fuera del catálogo (ahí tiene Sims 2 8 suelos de Urbz). Urbz
  tiene casi todo en 0x19 (y paredes en 6/7). Las paredes de Sims 2 conservan en +0xC/+0x10 los
  valores de la pared de Urbz del mismo índice (95/95) y los suelos su +0x10 (64/69): se
  heredaron por posición, así que cada pieza de Urbz se queda con los suyos.
- `objport.py` (`port_tiles`, clave `"tiles"` del manifiesto): cada pieza de Urbz con nombre,
  con textura de su nombre (todas las nativas la tienen; la pared `wallpaper_wiseguy_brick_brown`
  no, combina dos) y sin textura ni shader de ese nombre en Sims 2 entra con categoría 1 y, si es
  suelo, 10 §; texto en los 20 idiomas desde Urbz; shader convertido como los de los objetos
  (`convert_shader`) y textura a los `.arc` globales; las listas del catálogo se rehacen con las
  nativas primero. 52 suelos y 90 paredes; las piezas nativas quedan idénticas.
  **Build17 se cerró al entrar en una casa** (lo vio el usuario: lectura nula, guest 0x4, en el
  hilo de carga, tras abrir `MODELS.ARC`): los materiales del catálogo de suelos no se buscan en
  los `.arc` globales sino en el `DTST` **`floortiles`** de `datasets.arc` (61 texturas y 60
  shaders de los suelos nativos), que se carga con el solar. Build18 añade ahí las texturas y
  shaders de los suelos nuevos (121 → 228 entradas). Las paredes no tienen un registro así (sus
  texturas solo aparecen dentro de los `housepre*` que las usan). **Build18 también se cerró**,
  en el mismo punto: `sub_0004C250` (base del exe sacada del minivolcado de `CrashDumps/`)
  recorre los suelos del catálogo con una tabla estática de 16 bytes por suelo en `0x3BF000` de
  **72 entradas** (constructor estático `0x26E770`: `push 0x48 / 0x10 / 0x3BF000`); el suelo 73
  caía en la tabla siguiente (`0x3BF480`). Sims 2 trae 67. Siete `[[hook]]` de
  `config/game_pal.toml` (`src/game_pal/hooks.cpp`, `FloorTable*`) la mueven a memoria del
  sistema con 256 entradas (un índice de suelo es un byte, `0x4AD9D`). Las paredes no tienen
  tabla fija. En el mismo cambio, el **medidor del código de incendios** (`sub_00059A60`,
  0x3BC1F4, la mayor de tres medidas del solar, una de ellas la memoria en uso) queda a 0
  (`SIMS2_FIRECODE=1` lo conserva). 4 suelos
  ("Roma monocroma", "Pelo chupao", "Yackie Brown", "Como rediós") llevan flags de shader que
  ningún suelo nativo usa.

### Crear un Sim: peinados y ropa (build19, 18-nov, sin probar aún)

- El catálogo es el registro `CreateASim` de `quickdat.arc` (formato `SimsObjects`). En Sims 2,
  `Sim::SimPartsS2C` (instancia 0 mujer, 1 hombre) tiene 16 punteros a arrays con cuenta, uno por
  categoría; en Urbz, `Sim::SimParts` tiene 23 (elementos de 24 bytes: modelo, nivel, precio,
  icono, 0, flags). Los esqueletos son los mismos (`female_adult`/`Male_adult` de `characte.arc`
  idénticos en las dos), así que los modelos de Urbz solo necesitan la conversión v53 → v58.
- Elementos de Sims 2 usados (hashes = crc32 del nombre en mayúsculas):
  pelo `+0x20` (40: arriba, abajo bajo sombrero, 3 accesorios, icono, colores, colores2, flags,
  desbloqueo f32), parte de abajo `+0x14` (60: modelo largo/remangado/corto, 0, icono, 8 listas
  en pares por estilo, 0, flags), zapatos `+0x18` (28: modelo, caña de bota, icono, colores,
  reflejos, 0, flags), vello facial (hombre) y gafas `+0x00`/`+0x30` (24: modelo, icono, flags,
  0, colores, colores2). La parte de arriba (`+0x08` capa interior: `ti`, mangas larga/remangada/
  corta, 8 listas, `ts` torso; capas media/exterior compuestas sobre la misma malla) **no se ha
  portado**: las de Urbz son una sola malla con brazos y otra disposición de UV.
- En el juego, los modelos se piden por hash continuado con `_LOD` y las texturas de color con
  `_GAME` (cadenas en `0x2F9684`/`0x2F967C`, uso en `0x6D741`): hay que dar `<modelo>_lod` y
  `<textura>_game`.
- **Color**: `sub_001ABC10(instancia, textura, hash, textura2)` clona cada shader de la instancia
  (`clone%i`) y le pone una sola textura (la de la lista de colores), salvo a las primitivas
  cuyo shader tiene el hash especial del hueco (`af/am_base_face` en los huecos 2–6, el pelo:
  reciben el compuesto de la cara; `af/am_hh_dummy` en 18–19; tabla de saltos `0x6D234`) y a los
  shaders con textura animada (palabra 1 bit 26, la copia del cuerpo empieza en `+4` del
  material, `0x1EBE10`). Las piezas de Urbz usan hasta 5 shaders (piel, tela, `_tint`, `_alpha`,
  cinturones), así que cada uno se convierte como shader animado de **un fotograma** (su
  textura; cuerpo de 228 + 4 + 1 bytes, una capa: el camino animado del cargador `0x1C0DB2` no
  enlaza las texturas de capa) y conserva su textura. Las 19 animadas nativas tienen una capa.
- Los shaders de piezas de Urbz son conmutadores de 16 bytes `[2, 0x01000200, <n>_game, <n>_cas]`;
  se convierte el `<n>_cas` de 228 bytes con el nombre `uzc_<n>`.
- **Piel**: en el pelo, las primitivas de piel de Urbz (`*skin*`, muestra 8x8) pasan a
  `af/am_base_face` con todas las UV en el punto de piel de la textura de cara que usan los `hb_`
  nativos (hombre 0.97,0.583; mujer 0.985,0.56): toman la piel del Sim. En los demás huecos se
  quedan con la muestra caucásica de Urbz (pendiente: la composición de piel de Sims 2).
- `tools/casport.py` (clave `"cas"` del manifiesto, llamada desde `objport.py`): pelo y
  sombreros de Urbz +50 mujer / +58 hombre, partes de abajo +47/+44, zapatos +35/+39 (1 de cada
  sexo omitido: el nombre existe en Sims 2), vello facial +20, gafas +19/+19. Los elementos
  nativos quedan idénticos (comprobado en la salida); 662 modelos, 399 shaders y 922 texturas
  nuevas en los `.arc` globales.

**Build20 (18-nov): pelos corregidos tras la prueba de build19** (el usuario vio los peinados de
Urbz invisibles y algunos cerraban el juego; el cierre fue un `free` del montón con la cabecera
del bloque rota, `sub_001F5ED0`, lectura de `0x5592C54C`). Diferencias con los nativos que se
han quitado:
- Las listas de color del pelo tenían 1 entrada. Las de Maxis tienen 5–7 (solo el calvo de mujer
  y los disfraces tienen 1), y el color de pelo del Sim es un índice en esa lista, así que un
  índice 3 leía fuera. Ahora llevan 5 copias de la textura (y `colours2` cinco ceros).
- El shader principal del pelo era animado de un fotograma, el tipo que el retexturizado del CAS
  se salta. Ahora es una copia del shader de pelo de Maxis (`af_hh_flippie` / `am_hh_spike`:
  una capa, `af_hh_dummy` en +100) con la textura de Urbz, y pasa por el camino nativo. El resto
  de shaders (el sombrero de las gorras, por ejemplo) siguen siendo animados.
- El modelo "abajo, bajo sombrero" era 0: ahora es el mismo modelo que el de arriba.
- Se dejan fuera los peinados de Urbz sin textura de pelo propia: los de solo `*_skin_caucasian`
  (hombre: `bald_skater`, `biker_dorag`, `generic_groomed(_parted)`, `generic_tied_ponytail`,
  `generic_visor`, `generic_cornrows`, `generic_mullet`; Urbz debe pintarlos por otro camino)
  y los de shader `default` (mujer: `generic_cornrows`, `generic_fedora`). Quedan 48 de mujer
  y 50 de hombre. Las texturas de Urbz son DXT3 (`0x8f`), las de pelo de Maxis P8 (`0x8d`);
  los dos formatos sirven en Sims 2.

**Build20 seguía igual** (invisibles y el mismo cierre: el bloque de 0x2018 bytes del montón
`0x3F16C0` en `0x8340A020` se desborda sobre la cabecera del siguiente). Diferencia de fondo:
las **rejillas de deformación** (lattices) de los modelos tienen nombre y medidas distintas en
cada juego. Sims 2: `head_10` 7x6x7x8 en pelo, vello facial y gafas (cabecera idéntica y forma
0, la de reposo, idéntica en todos); partes de abajo `torso_40` + `legs_50` (6x4xNx3); zapatos
sin rejilla. Urbz: `base_10` 5x5x5x6 (vello 9x6x7), `Midriff_50` + `L/RShin`, `L/RThigh` en
las de abajo, `L/RBoot` en botas. **Build21**: pelo, vello y gafas llevan la sección de rejillas
de una pieza de Maxis (`af_hh_short_lod`/`am_hh_fashion`, `am_fh_goatee`,
`af_gl_plastic_lod`/`am_gl_steel_lod`); zapatos sin rejilla. Partes de abajo sin tocar aún
(pasan de 5 rejillas a 2). **Build21 seguía igual** (prueba del usuario: los 3 primeros de
hombre invisibles, `am_hh_hat_cop`, gorra azul, cierra el juego).

**Build22: texturas de color como las de Maxis.** Las 556 texturas de las listas de color nativas
(pelo, partes de abajo, zapatos, gafas, vello) son **todas P8** (`8D 02 08 20`: índices con
swizzle de Xbox, paleta de 256 R,G,B,A al final, cabecera +8 = 0x4E3, +0x15 = 1) y de **un
tamaño fijo por categoría**: pelo, zapatos y vello 128x128 (5 niveles) con `_game` 64x64 (4);
partes de abajo 256 (6) / 128 (5); gafas 64 (4) / 32 (3). Las de Urbz eran DXT3/DXT1/P8 de
cualquier tamaño (el `_game` de la gorra, 256x256 DXT3). Además, en Urbz **el alfa de las
texturas es una máscara de brillo** salvo en los shaders `*_alpha` (la gorra: alfa 0 en la tela
azul y el pelo, 1 en la placa y la visera), y el shader de pelo de Sims 2 lo usa como
transparencia. `tools/txfl.py` decodifica (P8, DXT1, DXT3, 32 bits) y codifica P8;
`casport` crea `uzc_<textura>[_op]<tamaño>` y su `_game` (opaca salvo shader `_alpha`) para cada
lista de color, y el shader de pelo apunta a ella. El ejecutable guarda ahora, junto al
minivolcado de `CrashDumps/`, la RAM del invitado (`*.dmp.guest`: tramos u32 va, u32 tamaño,
bytes; imagen hasta 16 MB y los 64 MB contiguos). Build22: ya no cierra y el pelo se ve, pero
cortado o sin partes.

**Build24 (visto en el CAS del espejo, 18-nov):**
- **Rejillas**: el juego aplasta contra el borde de la rejilla los vértices que quedan fuera; la
  `head_10` de Maxis llega a z 1,86 y x ±0,16, y las crestas y rastas de Urbz suben a z ≈ 2,0 y
  salen a ±0,25: se veía solo el casquete. Ahora cada pieza lleva las rejillas de Maxis de su
  categoría (nombres y tamaños; partes de abajo `torso_40`/`legs_50` de `af_lb_armycargos_ln` /
  `am_lb_hawaiianshort_lod`) **rehechas como mallas uniformes rígidas que envuelven la pieza**
  (+0,05), con todas las formas iguales a la de reposo: la pieza no se deforma con la cara ni el
  cuerpo, pero no se corta. (Las formas de un pelo de Maxis aplicadas a otro tampoco servían.)
- **Vello facial**: la lista de color de ese hueco es una textura que se **pega sobre la cara**
  (las de Maxis están vacías salvo los disfraces, `af_ttft_yeti`...); con la textura de la barba
  ahí la cara salía entera marrón. Ahora van vacías.
- La cuadrícula del CAS va por columnas de 4. Los Sims guardan las piezas por posición en la
  lista: cambiar el orden les cambia el pelo (`"first": true` en `cas` pone lo portado delante,
  solo para pruebas).
- Visto bien en el juego: colador, casco del motorista, `wiseguy_long` (en Urbz es así de
  "bloque"), barba de perilla.

**Build25:**
- **Pelo con una sola textura, como los de Maxis** (`_hair_atlas`): las texturas de la pieza van
  en franjas verticales de una textura (u reubicado en su franja; v sigue repitiéndose), todas
  las primitivas con el shader de pelo nativo. Antes las secundarias (sombrero, cinta) iban por
  el shader animado de un fotograma y se veían mal. Quedan por el camino viejo 17 (varias
  texturas con u repetida: sobre todo sombreros con pelo).
- **Colores**: 6 variantes por peinado (Urbz, negro, castaño, rubio, pelirrojo, gris;
  `txfl.recolour`: solo los píxeles poco saturados, los colores vivos de sombreros se quedan).
- **Vello facial y gafas ajustados a la cara de Sims 2** (`HeadFit`): la cara de Urbz
  (`am/af_ft_base`) es un 10 % más ancha y 2 cm más alta que la de Sims 2 (`am_ft_base_s2c`,
  `af_ft_bases2c`); escala + desplazamiento por ejes de caja a caja y, a menos de 3 cm de la
  cara, el residuo hasta la cara de Sims 2. Distancia media barba-cara igual que en Urbz.

**Estado del pelo, barbas y gafas (18-nov, aparcado para pasar a la ropa).** El usuario lo da
por "pasable": la mayoría se ven, se puede cambiar el color, pero muchos tienen todavía
problemas de texturas. Hay que darle una vuelta antes de la versión final. Pendiente:
- (21-nov, build31) Ya todos los peinados van por el atlas del shader de pelo con 6 colores. Los
  de **una sola textura** (62) dejan las UV como están y la textura entera: el shader de pelo
  repite igual que el de Urbz. Antes, los 24 con la u repetida de 2 a 6 veces la tenían
  apretada en franjas de copias, y los 6 de más de 6 (`af_hh_celebrity_medium_sidetwists`,
  `generic_hair_wavy`, `punk_streaky_bangs`, `wiseguy_jersey_poof`, `am_hh_biker_flaming`,
  `musician_cap_canvas`) iban por el camino viejo con un solo color. Los de 2 o 3 texturas (36)
  siguen en franjas de copias; 18 repiten de 2 a 4 veces y pierden resolución. Sin probar en el juego.
- Calidad de textura: todo pasa a P8 128x128 (lo que pide el CAS); las de Urbz eran DXT de 256
  y pierden detalle. El alfa: se conserva solo en shaders `*_alpha`; en el resto es máscara
  de brillo y se quita, pero puede haber peinados de tarjetas que necesiten recorte.
- Las rejillas son rígidas: las piezas no siguen los cambios de cara ni de cuerpo.
- Los sombreros de Urbz están en la lista de pelo; Sims 2 tiene una categoría propia de
  sombreros en el CAS que no se usa.
- Barbas: ajustadas a la cara de Sims 2 (`HeadFit`) y con su propia textura por shader animado;
  las de Maxis usan `am_hh_dummy` (el juego les da textura por el hueco) y siguen el color del pelo.
- 10 peinados fuera (solo piel o shader `default`).
- Build26: las franjas admiten u repetida (la textura va copiada tantas veces como abarque, hasta
  6, `_strips`), así que los 17 peinados del camino viejo pasan también a textura única.
- Herramientas de prueba: `"first": true` en `cas` pone lo portado al principio del catálogo
  (los Sims guardan las piezas por posición: solo para probar); la cuadrícula del CAS va por
  columnas de 4.

### Ropa de arriba (build26, 18-nov, sin probar aún)

- Sims 2: capa interior `SimPartsS2C +0x08`, elementos de **68 bytes**: `[ti torso, manga larga,
  icono, 9 listas, flags, desbloqueo f32, ts torso, manga remangada, manga corta]`. Listas: colores
  del torso, 0, colores de manga larga, 0, remangada, 0, corta, 0, y un byte 1 por color. Capas
  media (+0x0C) y exterior (+0x10) usan otras mallas (`tm`, `to`, cuellos `cl`) y no se tocan.
  Cada pieza nativa usa **un shader y una textura** (256x256 P8, `_game` 128) que el CAS
  **compone encima de la piel del Sim** (cuartos `am_ul/ur/ll/lr_<tono>`): la textura es
  transparente donde se ve piel; la de desnudo (`am_ti_nude`) es transparente entera. Mangas a 0
  están permitidas (camisetas de tirantes).
- Urbz: `Sim::SimParts +0x00`, elementos de **28 bytes** `[modelo, nivel, flags, precio f32,
  icono, 0, flags]`; cada parte de arriba es **una malla con torso y brazos** (piel incluida,
  `*_skin_caucasian`) y rejillas `Midriff_50`, `Bust_40`, `LArm_30`, `RArm_20`. Mismo esqueleto
  y pose (las cajas coinciden con torso + mangas de Sims 2).
- Conversión (`CasPorter._top`): la malla entera va como `ti` y `ts`, sin mangas; rejillas con
  los nombres de un torso + mangas de Maxis (`head_10`, `torso_40`, `l_arm_30`, `r_Arm_20`),
  rígidas y envolventes; todo con el shader de torso de Maxis (`af_ti_camisolelong`,
  `am_ti_tank_roundneck`); textura única 256x256: telas en franjas (con copias si la u se
  repite) y una **franja transparente a la derecha** (1/16) a la que apuntan las primitivas de
  piel, para que el CAS ponga ahí la piel del Sim con su tono. Un solo color por pieza.
  48 de mujer y 44 de hombre (fuera solo `af/am_ub_nude`).
- **Build26 visto por el usuario: partes de arriba mal** (mangas, torso, texturas), pantalones
  que no llegan a la cintura y con agujeros transparentes. En el juego: la piel del tono del Sim
  sí sale en la franja; brazos y hombros son la malla tosca de Urbz.
- **Rejilla por vértice**: el byte 0 del color de vértice es el número del nombre de la rejilla
  / 2. Sims 2: `head_10` 5, `r_Arm_20` 10, `l_arm_30` 15, `torso_40` 20, `legs_50` 25. Urbz:
  `base_10` 5, `RArm_20` 10, `LArm_30` 15, `Bust_40` 20, `Midriff_50` 25 (la cintura),
  `RThigh_60` 30, `LThigh_70` 35, `RShin_80` 40, `LShin_90` 45. Un 25 de Urbz (cintura) en Sims 2
  es "piernas", y 30..45 no existen.
- **Build27**: partes de arriba y de abajo (`_body_part`) llevan las **rejillas de Maxis tal
  cual** (siguen la forma del cuerpo: `af_ti_baseball_long` + `af_sl_baseball_ln`,
  `am_ti_tighttee` + `am_sl_tighttee_ln`; abajo `af_lb_armycargos_ln`, `am_lb_hawaiianshort_lod`)
  y los vértices renumerados (cintura 25 → torso 20, muslos y espinillas → piernas 25). Las de
  abajo pasan al método de composición (un shader de Maxis, textura 256 en franjas con franja de
  piel): los agujeros enseñan la piel del Sim. Elemento de abajo (60 bytes): `[largo, remangado,
  corto, capri, icono, 8 listas (pares por estilo), desbloqueo, flags]`. Fuera: 5 de mujer y 9 de
  hombre (u repetida más de 6 veces o sin textura).
- **Build27 visto**: chaqueta algo más ajustada pero con piel asomando por las mangas y texturas
  raras; pantalón con escalón en los muslos. Comprobado que la reubicación de UV es correcta
  (diferencia media de color por vértice 4-6/255 frente a la textura original).
- **Build28**: (1) la piel de los brazos de Urbz lleva id 128 (o 0, rígida) mientras la manga
  se deforma: los ids que Sims 2 no tiene (y los 0 del tramo deformable del brazo, 0,17 < |x| <
  0,71) se asignan por posición como en Maxis (brazo izq. +x 15, der. 10, torso 20; abajo:
  torso por encima de z 0,87, piernas debajo). (2) **Colores de Urbz**: los shaders `*_tint`
  llevan 9 colores ARGB en +64 que tiñen una textura gris (los colores de la prenda en el CAS
  de Urbz); se generan 9 variantes (`txfl.tint`) en la lista de colores. 40 partes de arriba y
  30 de abajo tienen 9 colores.
- **Build28 visto**: camisa negra con piel a manchas en las zonas negras. Dos causas: (1) Urbz usa
  **una textura bajo varios shaders** (`_alpha` = transparencia, `_spec`/`_tint`/sin sufijo =
  el alfa es brillo); las franjas iban por textura y heredaban el alfa del `_alpha`; (2) la
  cuantización RGBA de Pillow juntaba negro opaco con el transparente de la franja de piel.
- **Build29**: franjas por **(textura, modo)** (`_part_key`: `alpha`, `tint` o `plain`), tinte
  solo en las `_tint`, alfa solo en las `_alpha` (también en el pelo); P8 de ropa con alfa
  binario (`txfl.encode_p8(binary_alpha=True)`: entrada 255 transparente, 255 colores opacos por
  corte medio). Tela transparente por error: de 49 texturas a 0; quedan 8 prendas con franjas
  `_alpha` de verdad (cadenas, flecos, correas: enseñan la piel del Sim donde no hay nada).
- Pendiente: brazos de Urbz toscos frente al cuerpo de Sims 2 (opción: mangas de Maxis desnudas
  y esconder la piel de los brazos de Urbz dentro); zapatos siguen con el método viejo.

**Estado de la ropa (18-nov, build29, aparcado; PEOR QUE EL PELO).** El usuario la da por mala:
"sigue mal" en todas las pruebas. Se deja así por ahora y el build29 queda como datos
principales del juego, pero **hay que rehacerla antes de la versión final**. Lo que sí funciona:
se cargan sin cerrar el juego, salen en el catálogo (arriba 48 f / 44 m, abajo 42 f / 35 m),
la piel con el tono del Sim aparece donde toca (franja de piel), las rejillas y los ids siguen
el cuerpo, hay 9 colores en las que tienen `_tint`, la reubicación de UV es exacta. Lo que falla
(visto o sospechado):
- **Brazos y hombros**: son la malla de Urbz entera metida como torso de Sims 2 sin mangas; más
  tosca que el cuerpo de Sims 2 y con el reparto de huesos y rejillas de otro juego. Camino
  probable: **partir la malla** (torso → `ti`/`ts`, brazos → mangas `sl_ln`/`sl_rl`/`sl_sr` con
  sus texturas y la piel de mangas `am/af_sl_nude`), o usar las mangas desnudas de Maxis y
  esconder la piel de Urbz.
- **Texturas**: toda la prenda en una 256x256 (Maxis usa 256 para el torso y otra para las
  mangas) con franjas y copias por repetición de u: poca resolución; sin los mapas de brillo
  (`_spec`, alfa de brillo) ni el entorno de Urbz; la composición con la piel se hace en la
  disposición UV de Sims 2, y las de Urbz son otras (solo la franja de piel es fiable).
- Partes `_alpha` (cadenas, flecos): enseñan piel donde Urbz dejaba ver a través.
- Pantalones: escalón en los muslos sin explicar (ids y rejillas cuadran con Maxis); 14 fuera
  por u repetida más de 6 veces.
- Zapatos: siguen con el método viejo (shaders animados de un fotograma, textura propia).
- Herramientas útiles para seguir: `"first": true` (lo portado delante en el catálogo, solo
  pruebas); comparar el color de cada vértice con la textura y UV originales de Urbz frente a la
  textura y UV convertidas (así se comprobó que la reubicación es exacta); el volcado de RAM del
  invitado junto a `CrashDumps/*.dmp.guest`.

### Ropa por proyección (build30, 20-nov): sustituye a todo lo anterior de la ropa

Cambio de método: **la malla de Urbz ya no entra en el juego**. Cada parte de arriba o de abajo
reutiliza modelos de Maxis (mismo esqueleto y pose) y lleva texturas nuevas: la prenda de Urbz
pintada sobre la disposición UV de esos modelos (`tools/clothbake.py`, llamado desde
`CasPorter._baked`). Así la prenda deforma, se parte en torso y mangas y compone la piel del Sim
exactamente como la ropa de Maxis.

- **Proyección**: por cada texel del modelo de Maxis (rasterizado en su UV: punto 3D y normal) se
  lanza un rayo por la normal, de 5 cm dentro a 12 cm fuera, contra la malla de Urbz; gana el
  triángulo **más exterior** que mira hacia el mismo lado (capas: chaqueta sobre camisa), y se
  muestrea su textura (bilineal) en el punto exacto del impacto. Piel de Urbz o sin impacto →
  transparente (el CAS pone la piel del Sim). Candidatos: árbol kd (scipy) de puntos cada 4 mm
  sobre los triángulos de Urbz, consultado cada 6 mm a lo largo del rayo. Probar solo los vecinos
  más cercanos (primer intento) dejaba agujeros en solapas y escotes; recortar con UV fuera del
  triángulo dejaba bordes oscuros en los dobladillos.
- **Mallas de las tiras**: los modelos de ropa no tienen índices; cada lote es una tira de
  triángulos (comprobado: longitudes de arista iguales que como lista, cuentas impares).
- **Bases** (`casport.BAKE`): hombre `am_ti_tighttee` + `am_ts_tighttee` + `am_sl_tighttee_ln`,
  `am_lb_jeans_long`; mujer `af_ti_baseball_long` + `af_ts_baseball` + `af_sl_baseball_ln`,
  `af_lb_tightbootcutpants_ln`, y para faldas `af_lb_tubeskirt_sr` (hueco 2) /
  `af_lb_tubeskirt_ln` (hueco 1), como las de Maxis. Faldas elegidas a ojo (`casport.SKIRTS`): la
  detección geométrica no distinguía minifaldas de pantalones con tiro bajo.
- `ti` y `ts` comparten disposición UV (distancia 3D mediana 1-2 mm en los texels comunes) y la
  lista de colores 0; las mangas usan la lista 2. Se omiten manga remangada y corta (0, como en
  los disfraces de Maxis): una camiseta de manga corta sale bien sobre la manga larga porque el
  antebrazo queda transparente.
- Texturas: torso y piernas 256x256 P8 (6 niveles) + `_game` 128; mangas 256x128 (5) + `_game`
  128x64, igual que las de Maxis. Alfa binario; colores sangrados 2 texels en la zona sin uso.
  9 variantes en las prendas con `_tint`.
- Lo que se pierde: lo que sale del cuerpo (faldones de abrigo bajo la cintura, capas,
  medallones grandes), porque la malla es la ceñida de Maxis, como su propia ropa.
- Comprobación fuera del juego: hojas de comparación (original de Urbz frente a la proyección,
  renderizador ortográfico en numpy) para unas 70 prendas; scripts en el directorio temporal de
  la sesión, no en el repo.
- Build30: arriba 67 f / 53 m (como build29: misma lista y orden); abajo 70 f / 65 m (antes 66 /
  58: entran las que se quedaban fuera por u repetida). Ojo: los Sims guardan la parte de abajo
  por posición, así que un Sim con una parte de abajo de Urbz posterior a las nuevas puede
  salir con otra.
- Instalado en `assets/DATA` desde `out/build30-full` (build30 + parche del taxi).
- Pendiente: probarlo en el juego. Los zapatos siguen con el método viejo.

**Opinión del usuario sobre build31 (21-nov, en el CAS del armario):** mejor que antes, pero
(1) borrosa, (2) plana, como pintada (sin cuellos, solapas, bolsillos ni faldones), (3) sin
brillo ni relieve y (4) puntos o rayas de piel. Datos medidos:
- El CAS compone a 512 (cuartos de piel `am_ul/ur/ll/lr_<tono>` de 256, `_game` 128): el torso
  de 256 llega entero. En el mundo se usa `_game` (128); Urbz también usa 128 en 132 de sus
  texturas `_game` de ropa (256 en 41).
- Densidad de la proyección: en el torso, de mediana entre 1,07 y 1,56 texeles de Urbz por cada
  texel de Maxis (p90 de 1,9 a 2,2); en mangas, de 0,5 a 1. La textura de Urbz, de 256 para
  toda la prenda, limita la nitidez.
- **Brillo:** las listas impares del catálogo son reflejos. Arriba: 1 torso, 3 manga larga.
  Abajo: `2*ranura+1`. Maxis las usa con texturas `<x>_rfl` (P8 256 de 6 niveles + `_game`;
  el alfa es la cantidad de reflejo y el color, magenta 244,0,243, no se usa). En Urbz, 35 partes
  de arriba y 35 de abajo tienen un shader con mapa `reflection_*` (cuero, vinilo), y el alfa de
  su textura es la máscara de brillo.

**Build32 (21-nov):** en `clothbake.py`:
- `bleed_source` extiende 4 texeles los bordes de las islas UV de la textura de Urbz. La muestra
  bilineal ya no coge el fondo, y desaparecen los puntos claros de las costuras.
- `_close_gaps` rellena por cierre morfológico (2 texeles) los huecos sin rayo dentro de la tela.
- `_sharpen` aplica una máscara de enfoque de 0,6 solo sobre la tela opaca.
- La proyección se calcula una sola vez por destino.

En `casport.py`, cada prenda con algún shader de reflejo lleva `uzc_<m>_<parte>_rfl` (alfa de
Urbz × `RFL_GAIN` 0,6) en su lista de reflejo (si algún texel llega a `RFL_MIN`).

**Usuario, 21-nov: build32 "muchísimo mejor"; se podría pulir algo más, pero no merece la pena.**
El volumen queda como idea opcional, no pendiente: Maxis tiene capa media (`tm`, camisas sueltas), capa exterior (`to`,
americanas abiertas `_op`, chaquetones cerrados `_cl`), cuellos y capuchas (`cl`) y muchas
mangas y pantalones distintos. Hay que estudiar cómo combina el CAS las capas (`+0x0C` media y
`+0x10` exterior). Después, elegir para cada prenda de Urbz la malla de Maxis más parecida
(distancia entre superficies) y proyectar sobre ella.

## Objetos portados (manifiesto `tools/ports/urbz.json`)

Cómo seguir (todo en el repo, nada en temporales):

1. Añadir el objeto a `tools/ports/urbz.json` (`model` de Urbz, `base` de Sims 2, `guid` libre;
   los textos de todos los idiomas, la categoría y el precio salen del objeto de Urbz; `texts`
   solo para corregir). GUID: `0x5A5A0101` + 0x10 por objeto, en orden.
2. `python tools/objport.py X:/projects/sims2-pc/pal/DATA X:/projects/urbz-pc/pal/DATA
   tools/ports/urbz.json -o out/objport-build` (siempre desde el PAL original, todo el
   manifiesto de una vez: es la instalación completa; `--only` para probar sueltos).
3. Prueba: `tools/ports/test.ps1 backup` (una vez), `test.ps1 install -Dir out/objport-build`,
   `test.ps1 step -Tokens START -Wait 4000`, `test.ps1 step -Tokens START -Wait 50000`,
   `test.ps1 step -Tokens RTx6,RIGHT,RIGHT,RIGHT,RIGHT -Shot out/c.png`… y al final
   `test.ps1 restore` (vuelve al PAL y compara la partida). Nunca guardar en el juego.
4. Apuntar aquí el resultado.

Bases: cuadro de 1 casilla → `art_wall_painting_01`; de 2 casillas (ObjDefinitions sub 0,
0x100 y maestra 0xFFFF, como en Urbz) → `art_wall_romantic_large`. Las dos usan la semiglobal
`art_painting_sg`, la misma que los originales de Urbz.

| Objeto de Urbz (DST = `zzz_` + nombre) | Base | GUID | Estado |
| --- | --- | --- | --- |
| `art_wall_poker_dogs` "Grabado «Faroleando»" | romantic_large | 0x5A5A0101 | fase 4 probado sobre painting_01; tanda 1: en catálogo |
| 17 cuadros/adornos de 1 casilla (`ad_eyetoy`, `ad_eyetoy_02`, `adbanner`, `band_poster`, `celebrity_photos`, `haight`, `japanese_painting`, `japanese_scroll`, `japanese_swords`, `llama_head`, `machine_blades`, `machine_eyetoy`, `machine_metalplate`, `painting_03`, `painting_eyetoy_02`, `poster_eyetoy`, `travelmap_1wide`, `vent_circular`) | painting_01 | 0x5A5A0111… | en catálogo; `machine_blades` (articulado) completo en la vista previa desde el 18-nov |
| 4 de 2 casillas (`haight_2wide`, `punk_flag`, `punk_vandal`, `travelmap_2wide`) | romantic_large | … | **`punk_flag` comprado y colgado** (18-nov, −50 §); el resto igual de base |
| tanda 2: `art_floor_machine_claw` "Pellizquitos" | art_sculpture_japanese | 0x5A5A02B1 | **comprado y colocado** (18-nov): brazo y garra articulados, se anima en modo vivir |
| tanda 2: `art_floor_aquarium_01` "Escuario" | art_sculpture_japanese | 0x5A5A0271 | **comprado y colocado** (18-nov): peces animados y luz azul; sin errores |
| tanda 2: resto (`aquarium_02`, `sculpture_aquarium_01`, `floor_ad_*`, `machine_jack`, `ad_subwaymap`, `wall_aquarium_01`) | ver abajo | … | en catálogo (los acuarios con vista previa); sin comprar |

Tanda 1 (23 objetos, 17-nov): el juego arranca y carga el solar con ella instalada. En
Comprar → Decoración aparecen **mezclados con los nativos** (no al final; p. ej. "NarciSim"
en la primera página) con icono, nombre, descripción, precio y ambiente de Urbz; el usuario,
mirando, confirmó que salen bien. **Falta comprobar la colocación**, sobre todo de los de 2
casillas sobre `romantic_large`. Ojo al probar: con el usuario usando el mando a la vez las
pulsaciones de `test.ps1 step` se cruzan; en el catálogo, cruceta izquierda/derecha cambia de
pestaña o de página según la casilla.

Pendientes y por qué:
- **Tanda 2** (18-nov, construida con todo el manifiesto; la versión probada es
  `out/objport-build6`, con esqueletos y animaciones; shaders `direct`): acuarios de suelo `aquarium_01/02` y `sculpture_aquarium_01`, expositores
  `floor_ad_eyetoy(_02)` y `machine_claw` sobre `art_sculpture_japanese` (1 casilla: medidas
  del modelo ≤ 1,06 de ancho); `floor_ad_subwaymap` y `machine_jack` sobre `scenery_shrub_2x1`
  (≈1,8 de ancho); `wall_aquarium_01` sobre `romantic_large`. Los `floor_ad_*` valen 0 en Urbz
  (decorado de solar comunitario): se quedan con el precio de la base (900 / 200 §).
- Plantas (`plant_*`, 15): su lista de "modelos" incluye una **animación** (`<x>_normal` en
  `animatio.arc`, en Sims 2 `o_plant_*_healthy`). La conversión de `ANIM`/`CHRC` ya existe
  (18-nov); falta que `objport.py` tome la animación de la lista del `ResData` de Urbz en vez de
  `o_<modelo>`, y una base de planta de Sims 2 (su conducta usa los estados sana/mustia).
- Acuarios: resuelto el 18-nov con esqueleto + animación (arriba); el cristal sale bien con los
  shaders convertidos en modo `direct`.
- Suelo de 2 casillas (`art_floor_ad_*`, `machine_claw`, `machine_jack`, `sculpture_aquarium_01`):
  no hay base de Sims 2 equivalente en `art_painting_sg`. `machine_jack` además usa un shader
  con 2 texturas (`vehicle_paint_red`), que `objport.py` aún no sabe convertir.
- `art_graffiti_wall`: 15 entradas de modelo por estado; necesita estudiar esa lista.
- Categoría de `vent_circular` corregida a "Respiradero" (Urbz PAL dice "Despotricar").

## Riesgos

- Formato de malla MODL de Sims 2 sin documentar: es el mayor trabajo de RE (fase 4).
- Clones con nombre `zzz_…`: así ningún `ResFile`/`ObjDefinition` existente cambia de índice
  (por si las partidas guardan índices). Insertar en mitad del orden alfabético está sin probar.
- Una partida guardada con un objeto portado colocado dependerá de esos datos: las pruebas se
  hacen sin guardar, con copia de la partida del usuario y los datos PAL restaurados después.
- Animaciones con esqueletos incompatibles (mitigado eligiendo objetos con animación simple o
  reutilizando animaciones nativas).
- Memoria del guest: la Xbox tenía 64 MB; añadir contenido infla `datasets.arc`/`textures.arc`.
  En el recomp se puede subir el tope de memoria si hiciera falta, pero con cuidado.

## Prior art

- QuickBMS tiene script comunitario que extrae los `.arc` desde Bustin' Out hasta Castaway
  (TCRF, notas de Bustin' Out). Solo extrae; el reempaquetado hay que escribirlo.
- TCRF: notas de formato de The Sims console y página de Sims 2 consola con la sección
  "The Urbz leftovers".
- Noesis se ha usado para convertir modelos extraídos de Bustin' Out a OBJ (Nexus Mods), útil
  como referencia del formato de malla antiguo.
