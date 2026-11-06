# Arquitectura y reutilización — Los Sims: Toman la Calle (Xbox PAL)

## Disposición local

```text
X:\projects\bustinout-pc\upstream\
  pal\                 este port (JoniNykanen/SimsBustinOut-Recomp), rama collection/bustinout-windows
  XboxXBE-Recomp\      SDK (JoniNykanen/XboxXBERecomp sims-5558), rama collection/bustinout
  usa\                 referencia de solo lectura (abilliontokens/bustinout-recomp + SDK bustinout-port)
```

`CMakeLists.txt` busca el SDK en `..\XboxXBE-Recomp`; por eso el SDK vive al lado y no como submódulo.

| Repositorio | Revisión base |
| --- | --- |
| pal | `1e94f99fc5f447638ca03479d05426c023506570` |
| XboxXBE-Recomp (sims-5558) | `1e29cb99dcad0c44897f13b6c19ed94cb0bed3be` |
| usa | `e37436806c5107ee0ed4cb4d5c7a62b4c72eb613`, SDK `adc40ab688be14da932514bd9f6f59a29dab3c65` |

## Capas

| Capa | Ubicación | Depende del XBE |
| --- | --- | --- |
| Código recompilado | `generated/game/` (no versionado, derivado del XBE del usuario) | Sí |
| Hooks del juego | `src/game/hooks.cpp`, `src/game/cheats.cpp`, `config/game.toml` | Sí: direcciones Europe |
| Utilidades del port | `src/common/` (overlay F1/F2, teclado/ratón, idioma, ajustes) | Parcial (`language.h` cita `[0x35D900]`) |
| Runtime | SDK `runtime/` (D3D12, XAudio2, SDL3, kernel, XAPI) | No |

Regla: ninguna dirección USA se aplica sin verificarla en el XBE PAL. El port PAL documenta los
desplazamientos medidos (Europe = USA +0xA0 en D3D/.rdata, +0x110/+0x40 en partes de .text), pero
cada hook se comprobó individualmente con desensamblado (TILANNE.md, sesión 2).

## Matriz de reutilización desde Los Sims 1 y Los Urbz

| Sistema | Los Sims 1 (`sims-console-complete-collection-pc`) | Los Urbz (`urbz-pc/urbz-recomp`) | Toman la Calle (PAL) | Acción |
| --- | --- | --- | --- | --- |
| Entrada | SDL3 del SDK + `input_kbm.cpp`; DualSense comprobado por el usuario | `pad.cpp`: zona muerta, sensibilidad, rumble, barra de luz; sin direcciones | SDL3 del SDK + `input_kbm.cpp`; mando sin probar | Adaptar `pad.cpp` de Urbz (independiente del XBE) |
| Iconografía | `button_glyphs.cpp`: extensión D3D12 que redibuja 4 texturas por hash FNV-1a; requiere `Extension::Decoded` no-const en `gpu/ext.h` | Iconos en HUD propio (`hud_draw.cpp`) | Sin implementar | Reutilizar el mecanismo; los hashes de textura hay que medirlos en este juego (`TEXDUMP`) |
| Renderizado | 4:3 forzado (el juego solo proyecta 4:3) | — | SuperSampleScale 2x2, filas de imagen, 16:9 nativo del juego, UV clamp de sprites | Mantener PAL; no copiar el 4:3 de Sims 1 |
| Tiempo | Cuantizador 1/60 sustituido por reloj del host | — | Cuantizador PAL (20 ms) sustituido por paso de 1 ms; medido sin dependencia de FPS | Mantener la solución PAL |
| Idioma | Hook que escribe el idioma de consola (español = 4 en Sims 1) | Idioma de consola desde `settings.toml` (SDK) | Hook `sub_000E7080`, id interno español = 6 | Mantener PAL; por defecto `es` |
| Guardados | `hdd/E/UDATA/4541002f/` junto al exe; hook de comprobación DVD | Copias `save-backup-*` | `hdd/E/UDATA/45410043/` + copias en `save-backups/` (10 últimas) | Mantener independencia por juego |
| Configuración | `settings.toml` + F1 | `settings.toml` + F1 | `settings.toml` + F1 | Contrato común; ficheros separados |
| Manifiesto | `collection/game.json` (schema 1) | — | Sin manifiesto | Crear con el mismo esquema |

No se modifica ningún port terminado. Lo que se reutilice se copia y se adapta aquí; no se crea
una dependencia de compilación entre juegos.
