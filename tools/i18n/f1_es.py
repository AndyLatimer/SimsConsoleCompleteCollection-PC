"""Spanish (Spain) strings for the F1 settings menu.

Keys are the exact English literals of profiles/sims2/host/display/settings_menu.hpp
(adjacent literals joined, ImGui combo lists keep their \\0 separators). Format
specifiers must stay identical. Run tools/i18n/gen_f1_i18n.py after editing.
"""

ES = {
    "Performance (F2)": "Rendimiento (F2)",
    "%s | Present %.1f FPS | %.2f ms": "%s | Presentación %.1f FPS | %.2f ms",
    "Paused": "En pausa",
    "Running": "En marcha",
    "%s | output %u x %u": "%s | salida %u x %u",
    "Render %u x %u | aspect %s": "Render %u x %u | aspecto %s",
    "VSync %s | cap %u | %s": "VSync %s | límite %u | %s",
    "On": "Sí",
    "Off": "No",
    "Engine %.2f Hz%s": "Motor %.2f Hz%s",
    " (experimental)": " (experimental)",
    "Input hints": "Ayuda de controles",
    "Keyboard: %s interact | %s cancel": "Teclado: %s interactuar | %s cancelar",
    "Move %s%s%s%s | camera %s/%s or RMB drag": "Mover %s%s%s%s | cámara %s/%s o arrastrar con botón derecho",
    "Controller: %s interact | %s cancel": "Mando: %s interactuar | %s cancelar",
    "PSP prompts: Cross = interact; Circle = cancel. F1 settings / F2 performance.":
        "Botones PSP: X = interactuar; Círculo = cancelar. F1 ajustes / F2 rendimiento.",
    "The Sims 2 PSP - Settings (F1)": "Los Sims 2 (PSP) - Ajustes (F1)",
    "The game is paused while this menu is open.": "El juego está en pausa mientras este menú está abierto.",
    "Display": "Pantalla",
    "Graphics backend": "Motor gráfico",
    "Installation default\0Direct3D 11\0Vulkan (experimental)\0":
        "Predeterminado de la instalación\0Direct3D 11\0Vulkan (experimental)\0",
    "Save and restart to switch renderers. The selected runtime must be installed.":
        "Guarda y reinicia para cambiar de renderizador. El runtime elegido debe estar instalado.",
    "Active: %s": "Activo: %s",
    "Window mode": "Modo de ventana",
    "Windowed\0Borderless fullscreen\0Fullscreen (exclusive)\0":
        "Ventana\0Pantalla completa sin bordes\0Pantalla completa (exclusiva)\0",
    "Output resolution": "Resolución de salida",
    "Desktop (automatic)": "Escritorio (automática)",
    "Custom width": "Ancho personalizado",
    "Custom height": "Alto personalizado",
    "0 uses the desktop size. Borderless fills the monitor; exclusive requests a display mode.":
        "0 usa el tamaño del escritorio. Sin bordes ocupa el monitor; exclusiva solicita un modo de vídeo.",
    "Aspect ratio": "Relación de aspecto",
    "PSP (480:272)\0" "16:9 widescreen\0Auto (window shape)\0" "21:9 ultrawide\0" "4:3\0" "16:10\0" "32:9 super ultrawide\0":
        "PSP (480:272)\0" "16:9 panorámico\0Automática (forma de la ventana)\0" "21:9 ultrapanorámico\0" "4:3\0" "16:10\0" "32:9 superpanorámico\0",
    "Match camera aspect": "Adaptar la cámara al aspecto",
    "Fits 3D framing to the selected aspect and keeps the HUD centered. Camera changes appear after resuming.":
        "Ajusta el encuadre 3D al aspecto elegido y mantiene el HUD centrado. Los cambios de cámara se ven al reanudar.",
    "Vertical sync": "Sincronización vertical",
    "Frame rate cap": "Límite de FPS",
    "%u fps": "%u fps",
    "Unlimited": "Sin límite",
    "Limits presentation. Select an engine rate below to render additional game frames.":
        "Limita la presentación. Elige abajo una frecuencia del motor para generar más fotogramas del juego.",
    "Game language": "Idioma del juego",
    "English\0French\0German\0Spanish\0Italian\0": "Inglés\0Francés\0Alemán\0Español\0Italiano\0",
    "Save and restart to change the game's language.": "Guarda y reinicia para cambiar el idioma del juego.",
    "Engine frame rate": "Frecuencia del motor",
    "Native (~60)\0" "120 (experimental)\0" "240 (experimental)\0":
        "Nativa (~60)\0" "120 (experimental)\0" "240 (experimental)\0",
    "Save and restart to apply. High rates need more GPU/CPU power. Experimental: use Native if gameplay or audio behaves incorrectly. VSync and the presentation cap can limit visible FPS.":
        "Guarda y reinicia para aplicarlo. Las frecuencias altas exigen más GPU/CPU. Experimental: usa Nativa si el juego o el sonido no se comportan bien. VSync y el límite de presentación pueden limitar los FPS visibles.",
    "Engine rate change pending: Save, close the game, then launch again.":
        "Cambio de frecuencia pendiente: guarda, cierra el juego y vuelve a iniciarlo.",
    "Off\0Auto\0On\0": "No\0Automático\0Sí\0",
    "Paper white": "Blanco de referencia",
    "%d nits": "%d nits",
    "Peak brightness": "Brillo máximo",
    "Display maximum": "Máximo de la pantalla",
    "HDR maps the original SDR artwork into HDR output. HDR availability depends on the active backend and monitor.":
        "HDR convierte la imagen SDR original a salida HDR. Su disponibilidad depende del motor gráfico y del monitor.",
    "Active: %s | %u x %u output": "Activo: %s | salida %u x %u",
    "Quality": "Calidad",
    "Handheld / low load": "Portátil / bajo consumo",
    "Low-load preset selected. Save to keep it; restart if the engine rate changed.":
        "Perfil de bajo consumo elegido. Guarda para conservarlo; reinicia si cambió la frecuencia del motor.",
    "720p output, 2x internal rendering, Native engine rate, 60 FPS presentation cap, SDR. Save then restart if changing engine rate.":
        "Salida 720p, render interno 2x, motor nativo, presentación limitada a 60 FPS, SDR. Guarda y reinicia si cambia la frecuencia del motor.",
    "Output-relative scale": "Escala relativa a la salida",
    "Internal resolution": "Resolución interna",
    "1x - 480 x 272 (native)": "1x - 480 x 272 (nativa)",
    "Higher values render geometry in greater detail and use more GPU resources.":
        "Los valores altos muestran la geometría con más detalle y consumen más GPU.",
    "Render scale": "Escala de render",
    "Render target: %u x %u (%.2fx PSP)": "Render: %u x %u (%.2fx PSP)",
    "Anisotropic filtering": "Filtrado anisotrópico",
    "As the game asks\0" "2x\0" "4x\0" "8x\0" "16x\0": "Lo que pida el juego\0" "2x\0" "4x\0" "8x\0" "16x\0",
    "Applies to filtered 3D textures; preserves the game's unfiltered UI artwork.":
        "Se aplica a las texturas 3D filtradas; respeta los gráficos de interfaz sin filtrar.",
    "Texture mipmaps": "Mipmaps de texturas",
    "Smooths distant floors and walls instead of letting them shimmer.":
        "Suaviza los suelos y paredes lejanos para que no parpadeen.",
    "Antialiasing (MSAA)": "Antialiasing (MSAA)",
    "Off\0" "2x\0" "4x\0" "8x\0": "No\0" "2x\0" "4x\0" "8x\0",
    "Smooths the edges of 3D models and walls. Direct3D 11 only.":
        "Suaviza los bordes de los modelos 3D y las paredes. Solo Direct3D 11.",
    "Output filtering": "Filtrado de salida",
    "Nearest\0Bilinear\0": "Píxel exacto\0Bilineal\0",
    "Performance": "Rendimiento",
    "Presented: %.1f FPS | average %.2f ms": "Presentados: %.1f FPS | media %.2f ms",
    "Frame times: %.2f - %.2f ms": "Tiempos por fotograma: %.2f - %.2f ms",
    "Output: %u x %u | render: %u x %u": "Salida: %u x %u | render: %u x %u",
    "VSync: %s | Cap: %u (0 = unlimited)": "VSync: %s | Límite: %u (0 = sin límite)",
    "Show performance overlay (F2)": "Mostrar rendimiento en pantalla (F2)",
    "The game pauses while this menu is open. These are the most recent presented-frame measurements, including stalls. This is presentation cadence, not engine FPS.":
        "El juego se pausa con este menú abierto. Son las últimas mediciones de fotogramas presentados, incluidos los parones. Es la cadencia de presentación, no los FPS del motor.",
    "Audio": "Sonido",
    "Master volume": "Volumen general",
    "Mute": "Silenciar",
    "Controls": "Controles",
    "Stick deadzone": "Zona muerta del stick",
    "Right stick camera (left/right)": "Cámara con el stick derecho (izquierda/derecha)",
    "Maps right-stick horizontal movement to the PSP L/R camera buttons.":
        "El movimiento horizontal del stick derecho pulsa los botones de cámara L/R de la PSP.",
    "Right stick activation": "Activación del stick derecho",
    "Invert camera left/right": "Invertir cámara izquierda/derecha",
    "Mouse camera (hold right button)": "Cámara con ratón (mantén el botón derecho)",
    "Mouse sensitivity": "Sensibilidad del ratón",
    "Camera pulse length": "Duración del pulso de cámara",
    "%d ms": "%d ms",
    "PSP camera rotation uses L/R buttons. Mouse drag and right stick emulate those buttons; this is not an analog zoom patch.":
        "En PSP la cámara gira con L/R. El ratón y el stick derecho emulan esos botones; no es un parche de zoom analógico.",
    "Limit held D-pad repeat": "Limitar la repetición de la cruceta",
    "Repeat interval": "Intervalo de repetición",
    "Repeat filtering affects every D-pad action; analog movement is unchanged. Off preserves native holds.":
        "Afecta a todas las acciones de la cruceta; el stick no cambia. Desactivado conserva el comportamiento original.",
    "Show input hints": "Mostrar ayuda de controles",
    "Classic keyboard": "Teclado clásico",
    "WASD keyboard": "Teclado WASD",
    "Press a key...": "Pulsa una tecla...",
    "Press a letter, number, Space, Enter, Backspace, Tab or arrow key. Delete unbinds; Escape cancels. F1/F2 stay reserved.":
        "Pulsa una letra, número, Espacio, Intro, Retroceso, Tab o una flecha. Supr quita la asignación; Esc cancela. F1/F2 están reservadas.",
    "Controller button bindings": "Botones del mando",
    "Controller labels": "Nombres de los botones",
    "Xbox / Steam Deck\0PlayStation\0Nintendo\0Physical positions\0" "Automatic (connected controller)\0":
        "Xbox / Steam Deck\0PlayStation\0Nintendo\0Posiciones físicas\0" "Automático (mando conectado)\0",
    "Modern controller": "Mando moderno",
    "Classic PSP": "PSP clásica",
    "Modern: right stick turns the camera; L2/R2 repeat L1/R1 and the touchpad click is Select. Classic PSP: only the original buttons.":
        "Moderno: el stick derecho gira la cámara; L2/R2 repiten L1/R1 y el clic del panel táctil es Select. PSP clásica: solo los botones originales.",
    "Action": "Acción",
    "Button": "Botón",
    "Also": "También",
    "L2/R2 press point": "Punto de pulsación de L2/R2",
    "Light bar (DualSense / DualShock 4)": "Barra de luz (DualSense / DualShock 4)",
    "Vibrate when a controller connects": "Vibrar al conectar un mando",
    "Wheel down": "Rueda abajo",
    "Wheel up": "Rueda arriba",
    "F1 / SDL L3+R3: settings. F2: performance. Bindings apply after Apply/Save. Guide may be reserved by the operating system.":
        "F1 / L3+R3: ajustes. F2: rendimiento. Las asignaciones se aplican con Aplicar/Guardar. El botón PS puede estar reservado por el sistema.",
    "Apply": "Aplicar",
    "Save": "Guardar",
    "Defaults": "Restablecer",
    "Close": "Cerrar",
    # Runtime strings (action and button names, status messages).
    "Cross / interact": "X / interactuar",
    "Circle / cancel": "Círculo / cancelar",
    "Square": "Cuadrado",
    "Triangle": "Triángulo",
    "L / camera left": "L / cámara a la izquierda",
    "R / camera right": "R / cámara a la derecha",
    "D-pad up": "Cruceta arriba",
    "D-pad down": "Cruceta abajo",
    "D-pad left": "Cruceta izquierda",
    "D-pad right": "Cruceta derecha",
    "Analog up": "Stick arriba",
    "Analog down": "Stick abajo",
    "Analog left": "Stick izquierda",
    "Analog right": "Stick derecha",
    "Cross": "X",
    "Circle": "Círculo",
    "Share / Select": "Crear / Select",
    "Options / Start": "Options / Start",
    "Touchpad": "Panel táctil",
    "Unbound": "Sin asignar",
    "Settings saved": "Ajustes guardados",
}
