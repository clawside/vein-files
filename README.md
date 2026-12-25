# Vein Files

Explorador de archivos para Linux escrito en [Blood](https://github.com/anomalyco/blood).
La versión 0.3.0 es un prototipo de solo lectura para Fedora con Wayland.
Permite navegar por carpetas, seleccionar archivos y alternar entre lista y cuadrícula.
Todavía no abre archivos en otras aplicaciones ni modifica su contenido.

## Compilación y pruebas

Desde la raíz del repositorio ejecuta `bash probar.sh`.
El lanzador usa una caché independiente, comprueba el código, prueba y compila.
Si lo ejecutas por SSH sin pantalla, sigue el comando final en tu escritorio.

## Navegación

Pulsa + para duplicar la ubicación actual. Cada pestaña tiene su historial
y su vista. La × cierra esa pestaña aunque no esté activa. Con una sola
pestaña se oculta la ×. Para salir, cierra la ventana en tu compositor.

Lugares aparece a partir de 730 puntos de ancho. Inicio abre HOME y Equipo
abre la raíz. Las carpetas personales se leen del archivo XDG user-dirs.dirs
(rutas absolutas o relativas a $HOME), con nombres en español o inglés como
alternativa. Dispositivos externos abre /run/media/$USER y Red abre
$XDG_RUNTIME_DIR/gvfs. Ahí se ven recursos ya montados. El programa no monta
unidades ni descubre servidores. Papelera abre el contenido local de
$XDG_DATA_HOME/Trash/files sin vaciarlo ni restaurar archivos. Si falta una
ubicación, se conserva la vista anterior. Los archivos y enlaces se seleccionan
en modo de solo lectura. La lectura de carpetas sigue siendo síncrona.

## Colores de Matugen (opcional)

Con Python 3.11 o posterior, ejecuta una vez `python3 matugen.py` como tu
usuario. Lee la configuración estándar de Matugen. Si Glyph utiliza otra,
indícala con `python3 matugen.py /ruta/al/config.toml`. El ayudante copia
la plantilla en la configuración de vein-files, guarda una copia de seguridad
del TOML y añade una sección templates.vein_files con rutas absolutas.
No cambia el fondo de pantalla. Si tu configuración se regenera desde otros
archivos, registra la plantilla en el archivo fuente que mantiene Glyph.

Genera el tema habitual y pulsa Recargar o vuelve a abrir Vein Files. Se leen
diez colores de $XDG_CONFIG_HOME/vein-files/colors (por defecto en ~/.config).
Sin una paleta válida se aplica el tema oscuro incluido. No hay vigilancia
continua del archivo ni cambios en el marco que dibuje el compositor.
Para desconectar la integración retira la sección templates.vein_files y
renombra el archivo colors generado.

Compilación para Linux con Blood 0.0.23, Git, Clang 19+, Vulkan, wgpu-native
v29 y cabeceras para Wayland, XCB, xkbcommon, FreeType, HarfBuzz y Fontconfig.
