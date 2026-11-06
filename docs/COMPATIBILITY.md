# Compatibilidad de datos originales

## Disco soportado

| Campo | Valor (medido aquí, 6-nov-2026) |
| --- | --- |
| Imagen | `Sims, The - Bustin' Out (Europe) (En,Fr,De,Es,It,Nl).xiso.iso`, 2 054 225 920 bytes |
| Contenido | 59 archivos, 2 053 605 776 bytes, base de partición `0x0` |
| `default.xbe` | 3 211 264 bytes, SHA-1 `f7b7c864e1e8f08299068cd2b3063995a5cf16f1` |
| Title ID | `0x45410043` (EA-67), región `rest_of_world`, retail |
| XDK | 5558 en todas las bibliotecas (D3D8 qfe 4, resto qfe 1) |
| Entrada / base | `0x00100F8C` / `0x00010000` |

La imagen está fuera del repositorio (`sims-console-complete-collection-pc/isos/`). Se extrajo con
`usa/tools/xiso_extract.py` a `pal/assets/`, ignorado por git.

## XBE no soportados

- USA (`6feea04a12fb134253abe2b5662da634d0048232`): mismo Title ID, pero otras direcciones; tiene su
  propio port (`abilliontokens/bustinout-recomp`). Los hooks de este repositorio no son válidos para él.
- PS2: otra plataforma; no sirve.

No se debe parchear el identificador de un XBE de otra región.

## Vídeos regionales

El disco PAL incluye cada vídeo dos veces: corte PAL de 25 fps (`*_pal.xmv`) y corte NTSC de
29,97 fps (`sims_intro.xmv`, `rew_*_ntsc.xmv`…). El port elige NTSC por defecto (`ntsc_videos`),
porque 25 fps tiembla en pantallas de 60 Hz. Ambos proceden del propio disco del usuario.
También hay logos EA por idioma (`ea_games_sp.xmv` para español).
