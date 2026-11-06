# Problemas conocidos

## Licencia (bloquea redistribución, no el uso local)

- El SDK (TGP482 y forks) y este repositorio PAL son MIT.
- El repositorio USA `abilliontokens/bustinout-recomp` **no tiene licencia** (API de GitHub, 6-nov-2026).
- Según el README PAL, la mayor parte de `src/` (hooks, trucos, teclado/ratón, overlay, pad de pruebas)
  procede del port USA con direcciones Europe. El permiso se pidió en
  `abilliontokens/bustinout-recomp#3` (25-oct-2026): abierto, **sin respuesta** a 6-nov-2026.
- Consecuencia: compilar y jugar localmente con datos propios es viable; **no publicar ni redistribuir**
  código derivado de `src/` hasta que haya permiso o se reescriban esas partes.

## Heredados del port PAL (sin reproducir aquí todavía)

- Gamma: la protección convierte cualquier rampa totalmente negra en identidad; un fundido a negro
  hecho con `SetGammaRamp` se vería brillante (el port PAL indica que este juego no llama a `SetGammaRamp`).
- `system.cnf` no se mapea (el juego lo abre por nombre relativo); igual que en consola.
- Nombres de Sim con teclado físico: no implementado (el teclado virtual del juego funciona con mando).
- Hor+ ultrapanorámico: roto también en el port USA; no se activa.
- Guardados firmados con clave nula (`XboxSignatureKey` sin contenido): las partidas de una Xbox real
  no serían compatibles, y viceversa.
