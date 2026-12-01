# Estudio: portar contenido de Los Sims Toman la Calle (Bustin' Out) a Los Sims 2

Estudio de viabilidad e inventario (21-nov); el estado del port está justo debajo. Misma vía que Los Urbz (`objport.py`: conducta y casillas de una base de Sims 2, arte del
otro juego); el pipeline está en `estudio-port-objetos.md`.

## Estado (21-nov)

- **Tanda 0 hecha.** `tools/bo.py` (lector de `SimsObjects`, registros, `MODL` v37→v58, `TXFL` v7→v9,
  idiomas, shaders) y `objport.py` con varias fuentes: `objport.py S2 URBZ urbz.json BO bo.json -o OUT`
  (el manifiesto lleva `"source": "bo"` y `"prefix": "zzzzzb_"`). Con solo Urbz, la salida de objetos
  es byte a byte la de antes (9 `.arc` + `index.ind`).
- **Tanda 1 instalada en `assets/DATA`, sin lanzar el juego; falta que el usuario la pruebe.** Son 13 objetos de `tools/ports/bo.json`, todos
  `full`: cuadro, esqueleto, tulipanes, hibisco, lavabo, alfombra 3×3, silla de comedor, sillón, sofá
  3×1, confidente, mesa 2×2 de cristal, mesita y ventana. Build incremental: `objport` sobre
  `out/build33-full` → `out/objport-build34-bo`, montada con `tools/ports/assemble_overlay.py` en
  `out/build34-full` (Urbz y taxi ya dentro). `build33-full` se guarda para volver atrás. Copia de la partida en
  `out/save-before-build34`.
- **Prueba del usuario (22-nov, log 104): "los muebles se ven mal, una silla atraviesa el suelo".**
  `seating_chair_dining_heart` tiene los vértices alrededor de su junta (z −0,675…0,675). La cola del
  modelo lleva dos cajas: la de colocación (z −0,02…1,33) y la de los vértices. En BO, sus animaciones
  suben la junta 0,66. Aquí la silla usa las animaciones de la base de Sims 2 (mismo esqueleto), y
  Maxis modela sus sillas de pie sobre la junta, así que se quedaba hundida a medias. Arreglo:
  `bo.place_in_object_space` mueve los vértices la diferencia de centros cuando las dos cajas miden
  lo mismo y el modelo no usa más juntas que la 0. Afecta a 26 de los 1843 modelos de BO (sillas de
  comedor, cómodas, una tele, farolas) y en la tanda 1 solo a esa silla. El log de `objport` lo
  avisa (`vertices moved by`). Los demás de la tanda 1 tienen tamaño y orientación como su base.
- **Tanda 2 (22-nov):** los 75 fáciles que faltan (sin los 4 con nombre repetido en castellano:
  `rug_c_leopard`, `rug_x_persian`, `plumbing_sink_x_kitchen` y `plant_shrub_rosebush`) y 8 ventanas
  sobre `window_4panemix` (mismas casillas `ffff 1* 0`; `window_white_stormwindow` las tiene en otro
  orden y queda fuera). Prefijo **`zzzzzc_`** (campo `dst`), para que se ordenen detrás de la tanda 1
  y no cambien los índices de la partida; GUID 0x5A5B01D1…0x5A5B06F1. **Construida e instalada como
  `out/build35-full`, sin probar: 81 objetos (73 fáciles y 8 ventanas).** Fuera, porque sus bases
  tienen estados animados y BO no tiene conversor de `ANIM`: `plumbing_bathtub_c_white` (borrada del
  manifiesto) y `plumbing_toilet_c` (saltado por `objport --keep-going` y luego borrado; si vuelven, que sea con
  un prefijo nuevo, o cambiarían los índices de los `zzzzzc_`). Al ser
  "fáciles", se marcaron por las casillas y no por las animaciones de estado: pasan a la tanda 3.
  Suelos y paredes: 43 + 62 en build38 (22-nov), sin probar (ver "Construir").
- **Tanda 3a (23-nov), los de estados: 24 de 25 en `out/build39-full`, sin probar.** Prefijo
  `zzzzzd_`. Casi todos traen personaje y animaciones de BO (`*_A_00`…) que no se convierten. Con
  el mismo esqueleto que la base (silla de despacho, papelera) se usan las de la base; si no,
  `"static": true` deja esos estados sin animación. Las piezas que BO enseña u oculta por animación
  (juntas `Leaves_Dead`, `lightpart_on`, `BulbsOff`, `Trash`, `turds`…) se eligen por estado con
  `"hide"`. Comprobado fuera del juego con `render_icons` (dos estados de cada uno). El botiquín
  queda fuera (la puerta sin su pose). **El usuario dio por buenas las builds 37–39 el 26-nov.**
- **Tanda 3b (26-nov), otra disposición: 28 de 54 en `out/build40-full`, instalada, sin probar.**
  Prefijo `zzzzze_`, GUID 0x5A5B0891…0x5A5B0A41, ResFile 871–898. Hallazgo: los dos juegos
  centran el modelo de un objeto de varias casillas en toda su huella, no en la casilla que dibuja
  (un sofá 3×1 va de x −1,42 a 1,42 dibuje en la 0 o en la 0x200). Así que "dibuja en otra casilla"
  no pide mover nada; lo que cuenta es la huella. `sub_index` = 0xXXYY (byte alto ↔ x del modelo).
  - Misma huella: 4 escritorios ← `table_desk_alien_2x1`, 3 sofás ← `seating_sofa_expensive_3x1`,
    2 alfombras ← `rug_heart_3x3` (la de vaca dibuja en 2 casillas), 2 teles ←
    `electronics_tv_cheap_stand` (`states` `[0,1,2,3,8,4]` y `[0,1,2,3,0,4]`), banco de
    carpintería ← `skill_mechanical_invention_bench` (`static`: siempre el mismo modelo).
  - Otra base con su huella: 7 cuadros de 2 casillas ← `art_wall_romantic_large`, 3 estéreos ←
    `electronics_stereo_expensive`, mesa carrete ← `table_end_groovy_1x1`.
  - Huella traspuesta, **`"turn": 1`** (nuevo, `bo.turn_model`: gira posiciones, normales y cola
    90° sobre z; el modelo se escribe `<modelo>_t1`): 4 mesas 2×3 ← `table_modern_3x2` y la llama ←
    `scenery_shrub_2x1`.
  - **`"shader_swap"`** (nuevo): la tele monocromo dibuja la pantalla con `tv_screen_search` (el de
    los canales) en vez de `tv_screen_search_monochrome`. La de color ya usa `tv_screen_search`.
  - Fuera: `art_painting_x_map_battle` (tablero de pie, 0,56 de fondo: se metería en la pared),
    `art_painting_record_gold` y `seating_sofa_couch_stainedplaid` (nombre repetido en castellano),
    `piano_standing` (mismo nombre que el piano de Sims 2). Sin base con su huella (18):
    estanterías 1×1, cómodas 2×2, reclinable 1×2, cuadros de 3, escultura de 2, losa, fogones 2×2,
    compactador 1×2, bañera 2×2, AbDominador, cinta de andar, telescopio 1×2, mesa 1×3, árbol 2×2.
    Sin `ResData` que dibuje en BO (4): `seating_sofa_couch_c`, `trashcan_inside_elephantfoot`,
    `electronics_phone_table`, `stereo_speakers`.
  - Comprobado fuera del juego (hoja de `render_icons` frente a la base, `out/badges-build40.png`) y
    que todo modelo, shader y textura nuevos están en los `.arc` globales.
- Shaders: ni plantilla ni conversión palabra a palabra. Se toma el cuerpo de Sims 2 del par de mismo nombre
  más parecido (539 pares de 129 B y 27 de 152 B; los bytes de flags pesan 10) y se le ponen nuestras
  texturas. 152 B = color + reflejo (`reflection_dull`…), en el mismo orden en los 27 pares.
- Animaciones: sin conversor, `bo.Format.anims = False`. Los estados del objeto toman las animaciones de la
  base si el esqueleto de BO coincide con el de la base (`_same_rig`; las sillas de comedor in/out). Si no
  coincide, el objeto da error.
- Precio: el de la primera `ObjDefinition` (la alfombra 210 §; las otras casillas traen 2900 de resto).
  Categoría: la de la base (el tercer texto de BO es un nombre corto).

## Veredicto

**Viable para objetos estáticos, construir y gafas/joyas; el resto pide dos piezas de RE nuevas.**
Modelos, texturas, shaders y esqueletos ya se convierten (prototipos validados con los 1843 modelos y
las 2032 texturas de BO). Faltan el formato `ANIM` de BO (articulados: camas, lámparas, neveras,
puertas) y las texturas RLE de `rletextu.arc` (ropa, pelo, zapatos). De 294 objetos de Comprar
candidatos: **91 fáciles**, 79 con trabajo sin RE nuevo, 95 esperan al conversor de `ANIM` y 29 no
tienen base en Sims 2.

Datos: Xbox PAL ya extraído en `X:/projects/bustinout-pc/upstream/pal/assets/` (18 `.arc` v0 que
`arc.py` lee; `scripts`/`sounds` son stubs; `default.xbe` para el RE; `usa/` no trae datos). No hay
`edithtre.arc` (da igual: la conducta es la de la base) ni `lattices.arc`.

## Formatos frente a Urbz y Sims 2

| Registro | Sims 2 | Urbz | Bustin' Out | Qué hace falta |
|---|---|---|---|---|
| `SimsObjects` | 21 bloques, `[1][→nombre][n]`, descriptores en +0x18 | igual | 22 bloques (21 idiomas); palabra 5 del descriptor = **base de punteros 0x500000**; `[→nombre][n]`, descriptores en +8; 26 tipos | adaptador de lectura (hecho) |
| `MODL` | v58 (0x3A) | v53 | registro `[u32 1][u16 0][nombre][cuerpo]`, cuerpo **v37 (0x25)** | conversor nuevo (prototipo OK) |
| `SHDR` | v22, 228 B | v20, 228 B | v13, 129 o 152 B | modo `template`; textura en +78 (2129/2132) |
| `TXFL` | v9, cabecera 32 B | v8 | v7, cabecera 20 B, **mismos datos** | reescribir cabecera (prototipo OK) |
| `ANIM` | v18 | v16 | `[nombre][cuerpo]` sin versión; pista de 28 B (32 en Urbz), otras claves | **RE del lector de BO** |
| `CHRC` | v9 | `[nombre][cuerpo v9]` | igual que Urbz | tal cual (23/34 idénticos a Urbz, 12/23 a Sims 2) |
| `DTST` | `[nombre 0x40][n]…` | ídem | `[nombre][u32 n][secciones "Textures"…]` | no se lee: `objport` crea el suyo |
| Texturas CAS | TXFL P8 | TXFL P8 | `rletextu.arc`, 817 registros RLE | **RE del formato** |

- `simsobjects.SimsObjects` falla con `DBError: unexpected block descriptor`. Con el adaptador: 559
  `ResFile` (0x48, `CTSS` en +0x1C), 1778 `ObjDefinition` (0xC4, v138, campos en su sitio),
  `ResData` de **0x30** (Sims 2 0x38: icono +0x14 y esqueleto +0x18 en vez de +0x1C/+0x20), grupos
  de estado iguales. Idiomas: 1 en-us, 2 pseudo, 3 en-gb … **7 es** … 12 fi (Sims 2 i ← BO i+1 salvo
  en-us). El tercer texto del `CTSS` es un nombre corto, no la categoría (se toma de la base).
- `modl.parse` falla en los 1843 (`cm_hh_skinhead`, v0x35 y v0x3A: `read of 67129280 bytes past
  the end at 0x39`): espera `u32, 48 bytes, u8` y huesos. Cuerpo v37: `u32 0x25`, 3 listas vacías,
  luces (n×28), `u8`, escala y mallas con primitivas **idénticas** a v53 (normales de 3 bytes), cola
  de 72 B. Conversión: cabecera de Sims 2 a ceros + 4 listas vacías + luces, normales +`0x7F`, cola
  −4. Prototipo: **1843/1843** se reanalizan como v58; de 250 nombres comunes con Sims 2, **47 salen
  byte a byte iguales** a los de Maxis y 131 más con la misma longitud (Urbz: 66/645).
- `TXFL`: tipos `0x90/0x8E/0x8D/0x8C` = DXT3/DXT1/P8/32 bits, flags = Sims 2 + 0x10, niveles en +14.
  **2032/2032** se decodifican con `txfl.decode`; de 219 parejas con datos iguales, 207 cabeceras
  salen idénticas a las de Maxis.
- `ANIM`: mismos fotogramas en 140/153 parejas con Urbz (157 con Sims 2) pero otra pista y otras
  claves. Sin conversor solo queda hornear la pose en la junta 0 (sin animación; pide el `CHRC`).
- El arte de los 294 candidatos está entero en los `.arc` globales; hay 400 iconos `*_action_queue`.

## Inventario de Comprar

559 `ResFile` → 372 con nombre y precio → menos 19 que Sims 2 tiene por nombre, 17 con todos los
modelos en Sims 2 y 1 ya portado de Urbz → 335 → menos 24 que no son de catálogo (vehículos, NPC,
`*_sg`, sin nombre, `zz_*`) → 311 → menos 16 de construir y `plate_debug` = **294**.

Clases: **fácil** = base con las mismas casillas (`tiles2.py`) y los mismos estados (o uno solo en
ambos), modelo estático (todo en la junta 0); **estados** = mismas casillas, otras claves; **otra
disp.** = estático con casillas distintas; **articulado** = juntas > 0 (trae `CHRC` y animaciones);
**sin base** = Sims 2 no tiene esa conducta.

| Tipo | Total | Fácil | Estados | Otra disp. | Articulado | Sin base |
|---|---|---|---|---|---|---|
| Asientos (35) y camas (11) | 46 | 25 | 1 | 6 | 14 | 0 |
| Mesas y escritorios | 24 | 11 | 0 | 10 | 3 | 0 |
| Iluminación | 24 | 3 | 3 | 0 | 18 | 0 |
| Decoración (cuadros, esculturas, espejos, alfombras) | 60 | 31 | 4 | 15 | 10 | 0 |
| Plantas | 24 | 11 | 2 | 2 | 9 | 0 |
| Fontanería | 16 | 6 | 2 | 1 | 7 | 0 |
| Electrónica | 24 | 2 | 5 | 7 | 10 | 0 |
| Electrodomésticos | 19 | 0 | 7 | 4 | 8 | 0 |
| Almacenaje y chimeneas | 14 | 2 | 0 | 4 | 8 | 0 |
| Habilidad/carrera | 11 | 0 | 1 | 5 | 5 | 0 |
| Juegos, juguetes y otros | 32 | 0 | 0 | 0 | 3 | 29 |
| **Total** | **294** | **91** | **25** | **54** | **95** | **29** |

**Fáciles (91), base ← `ResFile` de BO:** `seating_chair_comfy_egg` ← 8 sillones
(`seating_chair_livingroom_*`, `_tornleather_brown`); `seating_chair_dining_expensive` ← 6 sillas;
`seating_chair_dining_saloon` ← 3; `seating_sofa_loveseat_groovy` ← 6 confidentes y bancos;
`seating_sofa_expensive_3x1` ← 2 sofás; `art_painting_x_landscape_1wide` ← 17 cuadros de una
casilla; `art_sculpture_brain` ← 10 esculturas; `art_sculpture_birdbath` ← `art_fountain`;
`rug_heart_3x3` ← 3 alfombras; `table_end_groovy_1x1` ← 7 mesitas; `table_dining_cheap_red_2x2` ← 4
mesas; `bookshelf_cheap` ← 2; `plant_floor_lobby`/`_alien` ← 5 flores; `scenery_tree_boxwood` ← 6
arbustos; `plumbing_sink_floor_ornate` ← 2 lavabos; `plumbing_sink_counter_double_basin` ← 2
fregaderos; `plumbing_toilet_alien` ← 1; `plumbing_bathtub_oriental_2x1` ← 1;
`electronics_stereo_boombox2` ← 2; `lamp_floor_expensive` ← 2; `lamp_table_central_asian1` ← 1.

**Con trabajo sin RE nuevo (79):** 25 de estados (claves −1 de BO frente a 0..n: lámparas,
cafeteras, microondas, papeleras, espejos, caballete) y 54 de otra disposición: 28 con las mismas
casillas pero dibujando en otra (cuadros anchos, escritorios 2×1, sofás 3×1: mover el modelo), 5
traspuestas (girar) y 21 con otra forma (estanterías y teles de una casilla, mesa 1×3…).

**Articulados (95):** 11 camas, 18 lámparas (encender = pose), neveras, chimeneas, reclinables,
bañeras, duchas, ordenadores, máquinas de habilidad, acuarios. 43 ya tienen base con las mismas
casillas (14 también con los mismos estados).

**Sin base (29):** piscinas prefabricadas (5), juguetes, deportes, billares, objetos de carrera de
BO (Bobina Tesla, incubadora, Señora Girótica), aspersor, lápida. Como mucho, decoración sin función.

**Duplicados por nombre en español (10, poco valor):** 5 ya portados de Urbz (`bed_double_e`,
`rug_x_persian`…) y 5 que Sims 2 tiene con otro modelo (`plant_tree_pine`, `electronics_computer_c`…).

## Construir

- `SimsTiles` con los mismos tipos: `FloorTile` 110 (0x18), `WallTile` 126 (0x14), `FenceData` 3
  (0x10; Sims 2 0x14). El bloque 0 mide 0x1746: las tablas de textos empiezan alineadas a 4
  (`bo.BODB` rellena). **Portados en build38 (22-nov): 43 suelos y 62 paredes.** La cuenta vieja
  (98 + 118) incluía 39 suelos y 24 paredes que BO tiene fuera de su catálogo (`FloorSet` 54,
  `WallSet` 67), todos con una textura de relleno (`final-floor-tile-01`, `sims_wall_paper_000`):
  restos heredados. `port_tiles` toma con `catalog_only` solo los del catálogo y, con
  `skip_existing: globals`, salta los que ya tienen textura en los datos (el mármol negro de un
  objeto, 3 paredes de Urbz), así que sobre build37 o desde el PAL salen los mismos.
- Última palabra (+0x14 suelo, +0x10 pared): Sims 2/Urbz `[u8 1][u8 0xFA][u16 máscara]` (0xFFFF en
  los del catálogo inicial, un bit en otros; no se ha mirado quién la lee); BO tiene 1. Los de BO
  llevan `0xFFFFFA01` (`tail`).
- **Límite de 255.** En la partida, cada solar guarda `Arry` 11 (suelo, 1 byte por casilla),
  12 (pared, 8 bytes: segmentos, flags 0/0x0F, 2 estilos y **4 papeles de un byte**) y 8 (1 byte).
  RLE por bytes: `u16` con bit 15 = repetir `n` veces el byte siguiente (relleno a 2), si no `n`
  bytes literales (relleno a par). Así que ni suelos ni paredes pueden pasar de 255 entradas:
  quedan 87 de suelo y 8 de pared.
- Puertas 12 (5 nuevas: 1 estática y 1 articulada con base de casillas iguales; 3 con casillas que
  no usa ninguna puerta de Sims 2, 2 de ellas articuladas). Ventanas 13 (10 nuevas, 9 fáciles con
  `ffff 1* 0` como 11 de Sims 2). Valla 1. **No hay escaleras.**

## Crear un Sim

- Catálogo distinto (`Sim::Table` ×12, 34 `Sim::CostumeSet`, 136 `Sim::Costume`); da igual,
  `casport` escribe el de Sims 2. Modelos de adulto: **pelo 112, arriba 96, abajo 94, zapatos 51,
  gafas 33, joyas 30**, vello facial 6 (+10 texturas RLE pintadas en la cara). Aparte: 32–53 por
  familia de personajes de la historia (`*_j_*`), piezas de cara (~50 por tipo) sin equivalente y
  niños (11–24 por familia), inútiles: Sims 2 solo tiene `SimPartsS2C` de adultos. Casi nada
  coincide por nombre con Sims 2 o Urbz.
- Texturas de ropa, pelo y zapatos: **RLE en `rletextu.arc`** (j 241, ub 92, lb 85, hh 71, sh 49,
  mu 12, fh 10), no P8. Gafas y joyas usan `TXFL` en `textures.arc`: **se pueden portar ya**.
- `female_adult`/`male_adult`: 10632 B como en Sims 2, con 462 de 2658 palabras distintas: comprobar
  la pose antes de proyectar con `clothbake.py` (malla de BO convertida + textura RLE descodificada).

## Plan por tandas (valor/esfuerzo)

| Tanda | Contenido | Requisito |
|---|---|---|
| 0 | `tools/bo.py` (adaptador, `MODL` v37→v58, `TXFL` v7→v9, idiomas), `objport` con fuente BO, `tools/ports/bo.json` | pasar los prototipos al repo |
| 1 | Prueba de ~12, una por base: cuadro, escultura, silla, sillón, confidente, mesita, mesa 2×2, flor, arbusto, alfombra, lavabo, ventana | partida del usuario |
| 2 | Resto de fáciles (~80), 9 ventanas (build35); 43 suelos y 62 paredes (build38) | tanda 1 bien |
| 3 | 25 de estados (24 hechos, build39) + otra disposición (28 de 54 hechos, build40) | mapear claves, girar |
| 4 | Gafas 33 + joyas 30 | `casport` con fuente BO |
| 5 | Conversor `ANIM` → 95 articulados + puertas | RE del lector en `default.xbe` de BO |
| 6 | Ropa, pelo y zapatos | RE de RLE + proyección |
| — | 29 sin base, niños, caras | no previsto |

## Nombres y GUID

- `simsobjects.add_instance` exige que cada clave nueva vaya detrás de la última (bytes latin1), y
  `objport` añade los clones ordenados por `dst` desde los datos originales. La última de Urbz es
  `zzzzz_window_chainfence`; **`zzzzzb_`** va detrás (`'b'` 0x62 > `'_'` 0x5F). Cada tanda nueva, de
  cualquier juego, toma la letra siguiente (`zzzzzc_`…) para no mover los objetos de las partidas.
  `objport` tendrá que aceptar los dos manifiestos en una pasada.
- GUID: `clone_object` usa `guid + k` por `ObjDefinition`; Urbz va de 0x5A5A0101 en pasos de 0x10.
  Para BO, **0x5A5B0101 + 0x10·n**: ningún `ObjDefinition` de los tres juegos usa 0x5A5Bxxxx y 16
  por objeto bastan (el candidato más grande tiene 13).

## Riesgos

- Sin `ANIM` ni RLE se quedan fuera un tercio de Comprar y casi todo el CAS.
- Claves −1 de BO: confirmar que el motor elige esos estados por posición. Shaders por plantilla:
  se pierden flags propios (cristal, neón, alfa). 59 modelos con luces: el +0x20 del `ResData` es obligatorio.
- Límites de catálogo desconocidos con unos 540 objetos añadidos (Urbz + BO). Estética de 2003.

## Prototipos

`tools/bustinout/`: `inventory.py` e `inventario_bo.tsv` (los 294 con nombre, precio, casillas, estados,
junta máxima, base y clase; `inventory.py` usa `bodb.py`). `bodb.py`, `bomodl.py` y `botxfl.py` ya están en
`tools/bo.py`.
