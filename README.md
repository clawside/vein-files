<div align="center">

# Vein Files

**Explorador de archivos para Linux escrito en [Blood](https://github.com/anomalyco/blood)**

![Versión 0.3.0](https://img.shields.io/badge/versión-0.3.0-91C2FF)
![Fedora con Wayland](https://img.shields.io/badge/Fedora-Wayland-294172)
![Vista previa](https://img.shields.io/badge/estado-vista_previa-65558F)

[Probar Vein Files](#inicio-rápido) · [Configurar Matugen](#matugen) · [Informar de un problema](https://github.com/clawside/vein-files/issues/new)

</div>

Abre **Descargas** en una pestaña y **Documentos** en otra. Puedes recorrer la primera en cuadrícula y consultar la segunda como lista. Al volver, cada pestaña conserva su carpeta, su vista y su historial.

> [!NOTE]
> La versión 0.3.0 es una **vista previa de solo lectura**. Puedes explorar carpetas y seleccionar archivos. Aún no puedes abrirlos en otras aplicaciones, copiarlos, moverlos ni borrarlos.

## Novedades de la versión 0.3.0

- **Cierre por pestaña.** Pulsa la × de cualquier pestaña para cerrarla sin tener que activarla. Con una sola pestaña, la × se oculta.
- **Lugares con iconos.** La barra lateral agrupa las carpetas personales y da acceso a dispositivos externos, recursos de red montados y la Papelera local.
- **Colores del escritorio.** La integración opcional con Matugen aplica tu paleta a las carpetas, los controles y el nuevo logo de Vein Files.
- **Navegación con etiquetas.** Atrás y Adelante recorren el historial. Subir abre la carpeta superior.

## Inicio rápido

La versión 0.3.0 se compila desde el código fuente. Para probarla en Fedora con Wayland, prepara primero las dependencias.

| Componente | Requisitos |
| --- | --- |
| Compilación | Git, [Blood 0.0.23](https://github.com/anomalyco/blood/releases/tag/v0.0.23) y Clang 19 o posterior |
| Gráficos | Controlador Vulkan y `wgpu-native` v29 en `/usr/local` |
| Bibliotecas de desarrollo | Wayland, XCB, xkbcommon, FreeType, HarfBuzz y Fontconfig |

```bash
git clone https://github.com/clawside/vein-files.git
cd vein-files
bash probar.sh
```

El [script de compilación](probar.sh) descarga una revisión fija de Blood en la caché del usuario, comprueba el código, ejecuta las [pruebas](vein/vein_tests.blood) y abre la aplicación si detecta una sesión gráfica. Si compilas por SSH sin pantalla, ejecuta el comando que imprime al final en una terminal de tu escritorio.

Para volver a abrir la aplicación desde la carpeta del proyecto, ejecuta `./vein-files`.

## Primer recorrido

1. Pulsa **+** para abrir la carpeta actual en otra pestaña.
2. En **Lugares**, selecciona **Descargas** y pulsa **Lista**. Si la barra lateral está oculta, amplía la ventana hasta alcanzar 730 puntos de ancho.
3. Pulsa **Ver ocultos** y observa el contador inferior. Muestra cuántos elementos están visibles y cuántos se leyeron en total.
4. Vuelve a la primera pestaña para continuar donde estabas.

## Matugen

Vein Files incluye un tema oscuro. Para usar la paleta de [Matugen](https://github.com/InioX/matugen), ejecuta una vez el siguiente comando como usuario normal con Python 3.11 o posterior.

```bash
python3 matugen.py
```

El [asistente](matugen.py) guarda una copia de seguridad del archivo de configuración antes de añadir la sección `[templates.vein_files]`. Después, genera tu tema habitual y pulsa **Recargar** en Vein Files. También puedes cerrar y volver a abrir la aplicación.

<details>
<summary>Configuración de Glyph y restauración del tema oscuro</summary>

Si Glyph usa otro archivo de configuración, indica su ruta con `python3 matugen.py /ruta/al/config.toml`. Si Glyph regenera ese archivo, registra la [plantilla](vein-colors.tpl) en la configuración de origen.

Vein Files lee diez colores de `$XDG_CONFIG_HOME/vein-files/colors`, normalmente `~/.config/vein-files/colors`. La paleta se actualiza al iniciar o pulsar **Recargar**. El compositor controla el marco de la ventana.

Para desactivar la integración, retira la sección `[templates.vein_files]`, cambia el nombre del archivo de colores generado y pulsa **Recargar**.

</details>

<details>
<summary>Carpetas personales, dispositivos y límites de esta versión</summary>

| Lugar | Ubicación |
| --- | --- |
| Inicio y Equipo | `$HOME` y `/` |
| Carpetas personales | Rutas de `user-dirs.dirs` de XDG, con nombres en español o inglés como alternativa |
| Dispositivos externos | `/run/media/$USER` |
| Red | `$XDG_RUNTIME_DIR/gvfs` |
| Papelera | `$XDG_DATA_HOME/Trash/files`, normalmente `~/.local/share/Trash/files` |

Vein Files muestra recursos ya montados. No monta unidades, descubre servidores ni restaura elementos de la Papelera. Si una ubicación no está disponible, se conserva la vista anterior.

La lectura de carpetas es síncrona. Los directorios con muchas entradas pueden tardar en responder.

</details>

## Cómo informar de un problema

[Abre una incidencia](https://github.com/clawside/vein-files/issues/new) con tu versión de Fedora, el compositor, los pasos para reproducir el fallo y lo que ocurrió. Si adjuntas una captura o un registro, oculta las rutas y los nombres de archivos privados.
