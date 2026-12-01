# Estudio: cámara en primera persona (PAL)

Pedido por el usuario (21-nov): estilo shooter, se activa con R3 (Ctrl en el teclado), stick derecho
para mirar y stick izquierdo para andar hacia donde se mira; durante las acciones la cámara sigue en
los ojos del Sim. Solo en el modo vivir; en Comprar/Construir vuelve la cámara normal sola.

Código: `src/game_pal/hooks.cpp`, bloque `fp` (al final). **Compilado, sin probar en el juego.**
Trazas: la primera activación escribe en el log `first person: on (...)` y una línea de posiciones;
`SIMS2_FPLOG=1` repite la línea de posiciones cada 120 fotogramas.

## Mapa estático (subagente, 21-nov; direcciones PAL)

| Qué | Dónde | Seguro |
| --- | --- | --- |
| Cámara del jugador 1 / 2 | `[0x3BC2B0]` / `[0x3BC2C0]`; la que se dibuja `[0x3BC450]`; pantalla dividida `[0x3BC2A2]` | sí |
| Clase | vtable `0x2F5D50` {dtor `0x21570`, Update `0x22DE0` (ecx = cam)}; ctor `0x22730`, 0x558 bytes | sí |
| Parámetros `[cam+4]` | `0x3BB030 + p*0x19C`: +0x2C/+0x30 distancia 4/15, +0x3C/+0x40 inclinación 6/35, +0x64/+0x68 FOV 55/65, +0x6C lejano 2000, +0x70/+0x74 cercano 2/3, +0x90 altura del objetivo 1,25; +0xC0/+0xCC puntos de la dirección base | sí |
| Campos | +0x418 ojo, +0x424 arriba, +0x43C objetivo, +0x448 distancia, +0x44C giro (grados), +0x450 inclinación, +0x3CC 1 = sigue al Sim, +0x540 suavizador | sí |
| Update | `0x22DE0`: seguir (`0x23E20` Sim / `0x22C40` cursor), girar `0x22FD0` (eax = cam), zoom `0x23230`, y salta a `0x233F0` (proyección, vista, sala del ojo, recorte de paredes) | sí |
| Vista | `0x25450` (eax = cam, [esp+4] = vista, ret 4); LookAt `0x1C5CD0` (ecx = vista+0xE0, edx = &ojo, eax = &objetivo, esi = &arriba), inversa `0x1C5340` (edx = vista+0xA0), cierre `0x1CF150` (eax = vista). El render la vuelve a llamar por viewport (`0x7D773`) | sí |
| Plano cercano | `0x229D0` (esi = cam, sale en xmm0) | sí |
| Ejes | Z arriba, 1 unidad = 1 casilla | sí |
| Stick derecho | pad = `[0x3540B8+4*puerto]`; RX/RY = `[[pad+0x200]+0x30/+0x34]`. R3 y L3 no tienen función en la tabla de botones `0x324120` | sí |
| Sim seguido | `[0x3BC43C]`; modelo = `sim->vf[0xC0]()`; `modelo->vf[0x6C](i, &v)` (ret 8): i = 2 posición, i = 1 punto alto (¿cabeza?), i = 0 ¿dirección? | posición sí; el resto, por ver |
| Recorte de paredes | sale del ojo (+0x418) en `0x233F0`; también la niebla y el audio leen +0x418 | probable |

## Cómo funciona el hook

- `0x22DE0` (Update): lee el mando del anfitrión (`input::Poll(0)`), R3 conmuta. Al activar mide el
  rumbo de la vista actual y deduce cómo se pasa del giro de la cámara (+0x44C) al rumbo
  (`base + signo*giro + desfase`, 4 candidatos; el log avisa con `AMBIGUOUS` si no se distingue).
  Cada fotograma: stick derecho → rumbo e inclinación propios, escribe +0x44C para que la cámara
  orbital (y el andar, que va relativo a la cámara) siga el rumbo, FOV 72, y calcula el ojo con los
  puntos del Sim (alto − 0,10, o pies + 1,55 si el alto no cuadra), 0,15 por delante de la cara y
  suavizado 60 ms.
- Girar y zoom de la cámara orbital (`0x22FD0`, `0x23230`) no hacen nada mientras está activo.
- `0x25450`: tras la vista original, la rehace con LookAt desde el ojo. No se toca +0x418: el recorte
  de paredes sigue con la cámara orbital, que queda detrás del Sim, así que se cortan las paredes de
  detrás y se ven las de delante.
- `0x229D0`: plano cercano 0,08.

## Primera prueba (log 102, 21-nov)

- R3 conmuta bien; la calibración del giro sale limpia (`base 45 + giro = rumbo`, signo +1, error 0).
- Puntos del Sim: pies/posición z 0,98, punto alto z 1,63 (solo 0,65 por encima), p0 z 0,88.
  No está claro si el suelo está en 0 (entonces la posición es la cadera y el punto alto la cabeza)
  o en ~1.
- **Usuario: "al andar se ve el Sim, la primera persona no va en los ojos".** Causa probable: el ojo se
  calculaba en el Update (antes de que el Sim se moviera) y con suavizado de 60 ms, así que al
  andar se quedaba detrás de la cabeza. **Cambio (compilado, sin probar):** el ojo se calcula en
  cada construcción de la vista (la del render va después de mover al Sim), sin suavizado en
  horizontal, 0,28 por delante de la cara y a la altura del punto alto − 0,04.
- Si sigue viéndose la cabeza: hay que encontrar el hueso de la cabeza (la posición del esqueleto
  ya animado) u ocultar la cabeza del Sim al dibujarlo.

## Por comprobar en la primera prueba

1. Que el stick derecho gire hacia el lado correcto y que andar con el izquierdo vaya hacia donde se
   mira (si va al revés: el signo de `Begin`, ver la línea del log).
2. Altura del ojo y si el punto 1 sigue la cabeza al sentarse/tumbarse (línea `p0 | top | foot`).
3. Paredes, techo, niebla y que no se vea el interior de la cabeza o el pelo.
4. Que al salir a Comprar o en las escenas vuelva la cámara normal y al volver siga en primera persona.
