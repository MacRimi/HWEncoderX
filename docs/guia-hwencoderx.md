# HWEncoderX · Guía de uso y administración

HWEncoderX procesa vídeos e imágenes ISO de Blu-ray y UHD que ya están en la carpeta de entrada. La aplicación conserva el original, verifica el resultado y lo guarda en la carpeta de salida. El navegador permite controlar la cola y consultar los vídeos procesados.

[Preparar el servidor](#preparar-el-servidor) · [Actualizar HWEncoderX](#actualizar-hwencoderx) · [Idiomas](#idiomas) · [Reglas de conversión](#reglas-de-conversión) · [Calidad y tamaño](#calidad-y-tamaño) · [Imágenes ISO](#imágenes-iso) · [Catálogo y metadatos](#catálogo-y-metadatos) · [Diagnóstico](#diagnóstico)

## Preparar el servidor

HWEncoderX está disponible para Linux amd64 en [Docker Hub](https://hub.docker.com/r/macrimi/hwencoderx) y [GitHub Container Registry](https://github.com/MacRimi/HWEncoderX/pkgs/container/hwencoderx). Puedes usar Docker Compose o instalar un LXC nativo con **OCI manager Apps de ProxMenux** en Proxmox VE 9.1 o posterior.

Los dos registros publican la misma imagen. Los ejemplos usan `macrimi/hwencoderx:latest`. Para usar GitHub, sustituye esa referencia por `ghcr.io/macrimi/hwencoderx:latest`. La web arranca sin GPU y permite consultar archivos y cambiar los ajustes. Para procesar vídeos necesitas una GPU compatible. Si usas un NAS, comprueba el montaje antes de arrancar.

En el primer arranque, HWEncoderX crea el usuario `admin` con la contraseña que hayas definido en `HWENCODERX_ADMIN_PASSWORD`. Elige entre 8 y 256 caracteres. Puedes generar una contraseña con `openssl rand -hex 32`.

| Función | Ruta en el contenedor | Ejemplo en el servidor |
| --- | --- | --- |
| Originales | `/input`, solo lectura | `./data/input` |
| Resultados | `/output`, lectura y escritura | `./data/output` |
| Configuración, cola y caché | `/config`, lectura y escritura | `./data/config` |

El usuario de la aplicación (UID 10001) necesita acceso a la GPU y los permisos indicados en la tabla. Conserva `/config` al actualizar. La instalación conserva la cola en `/config/queue.sqlite3`, las credenciales de los proveedores en `/config/providers.json` y las imágenes en `/config/artwork`.

### Docker Compose

En el directorio del proyecto, copia [.env.example](https://github.com/MacRimi/HWEncoderX/blob/main/.env.example) a `.env`. Define `HWENCODERX_ADMIN_PASSWORD`, `INPUT_PATH`, `OUTPUT_PATH` y `HWENCODERX_IMAGE=macrimi/hwencoderx:latest`. Para acceder desde otro equipo, asigna a `BIND_ADDRESS` la IP del servidor en la red local.

Con Intel o AMD, añade `COMPOSE_FILE=compose.yaml:compose.dri.yaml` a `.env` y ajusta los grupos de vídeo y render. Para iniciar solo la web, usa la configuración base.

```bash
docker compose pull
docker compose up -d --no-build
```

Para NVIDIA, prepara NVIDIA Container Toolkit, el entorno de ejecución NVIDIA y la configuración CDI en el host. Usa también [compose.nvidia.yaml](https://github.com/MacRimi/HWEncoderX/blob/main/compose.nvidia.yaml).

```bash
docker compose -f compose.yaml -f compose.nvidia.yaml pull
docker compose -f compose.yaml -f compose.nvidia.yaml up -d --no-build
```

### ProxMenux · OCI manager Apps

En el nodo Proxmox, abre [OCI manager Apps](https://proxmenux.com/es/docs/oci-manager/) y elige **Instalar una imagen que no esté en el catálogo**. Selecciona la opción de pegar un archivo Compose en la terminal, pega este bloque y pulsa Ctrl+D.

```yaml
services:
  hwencoderx:
    image: macrimi/hwencoderx:latest
    user: "10001:10001"
    ports:
      - "8098:8098"
    environment:
      HWENCODERX_ADMIN_PASSWORD: ${HWENCODERX_ADMIN_PASSWORD}
```

1. Deja en blanco la ruta de `.env` e introduce la contraseña inicial cuando el asistente solicite `HWENCODERX_ADMIN_PASSWORD`. Elige la **instalación avanzada**.
2. En **rutas adicionales**, monta las carpetas del nodo en `/input` y `/output`. Activa el modo de solo lectura para `/input`. Crea un volumen persistente para `/config`.
3. Para iniciar solo la web, omite la asignación de dispositivos. En [dispositivos](https://proxmenux.com/es/docs/oci-manager/hardware/), añade el nodo de render de Intel o AMD (por ejemplo, `/dev/dri/renderD128`) o selecciona el entorno NVIDIA con las bibliotecas del controlador del nodo. Revisa los permisos antes de crear el LXC.

Abre el puerto `8098` en el navegador usando la dirección de `BIND_ADDRESS` con Docker o la IP del LXC con ProxMenux. Inicia sesión y comprueba la GPU en **Aceleración GPU → Comprobar GPU**. Para acceder desde fuera de la red local, usa HTTPS mediante un proxy inverso.

### Administradores

Entra como `admin` con la contraseña inicial. En **Ajustes → Administradores**, pulsa **Cambiar contraseña** junto a tu usuario, escribe la nueva contraseña dos veces y guarda. El cambio cierra todas las sesiones de esa cuenta. Vuelve a iniciar sesión con la nueva contraseña.

Puedes añadir administradores y eliminar otras cuentas. Usa **Cerrar sesión** en el menú lateral. Las contraseñas se guardan como hashes en `/config/admins.json`. Una vez creado el archivo, puedes retirar la contraseña inicial de `.env`.

## Actualizar HWEncoderX

<span id="actualizar-a-hwencoderx-40"></span>

Para seguir usando la versión 3, fija `macrimi/hwencoderx:3.0` en tu configuración anterior.

### Desde la versión 3

1. Si usas `latest`, pausa las actualizaciones automáticas. Guarda el archivo Compose o el comando de arranque anterior y anota las rutas de `/input` y `/output`. Espera a que termine el trabajo activo y detén la v3 con `docker compose stop` desde el proyecto antiguo o con `docker stop hwencoderx` si usaste ese nombre.
2. Instala la 4.0 en un directorio nuevo siguiendo [Preparar el servidor](#preparar-el-servidor). Conserva los originales en `/input` en solo lectura. Elige una carpeta de salida independiente, fuera de la entrada. Si antes compartían ruta, deja las copias `_HEVC` fuera de la entrada para evitar procesarlas de nuevo.
3. Crea el volumen persistente `/config` y define la contraseña inicial en `HWENCODERX_ADMIN_PASSWORD`. Con Compose, usa los archivos de la 4.0 y configura `HWENCODERX_IMAGE=macrimi/hwencoderx:latest` en `.env`. Con [`docker run`](https://github.com/MacRimi/HWEncoderX#docker-run), usa un nombre distinto como `hwencoderx-v4` para conservar el contenedor anterior.
4. Accede por el puerto `8098` y comprueba la GPU. Vuelve a crear tus reglas en **Perfil de conversión** y configura Telegram en **Ajustes**. Prueba un vídeo antes de activar el modo automático.

Para volver a la v3, detén la 4.0 y arranca el contenedor anterior con `docker compose start` en el proyecto antiguo o con `docker start hwencoderx` si usaste ese nombre.

### Desde una imagen anterior de la 4.0

Espera a que terminen los trabajos, detén el servicio y haz una copia de `/config`. Conserva los montajes y los ajustes de GPU. Si ya existe `/config/admins.json`, conserva las cuentas. Si usabas la clave compartida, sustituye `HWENCODERX_TOKEN` por `HWENCODERX_ADMIN_PASSWORD` y asigna una contraseña nueva antes de arrancar.

Usa los archivos Compose actualizados y repite la descarga y el arranque de [Preparar el servidor](#preparar-el-servidor). Con `docker run`, recrea el contenedor con los mismos montajes. En ProxMenux, modifica las variables del LXC antes de actualizar la imagen.

## Idiomas

El selector de la esquina superior derecha cambia el idioma de la interfaz sin recargar la página. El menú marca el idioma activo. Puedes recorrer la lista con las flechas, confirmar con Intro y cerrar con Escape. También se adaptan las fechas, los decimales y los nombres de países e idiomas. HWEncoderX recuerda la elección en el navegador. En la primera visita utiliza el primer idioma compatible del navegador. Si ninguno está disponible, utiliza español.

| Idioma | Código de interfaz | Solicitud a TMDB |
| --- | --- | --- |
| Español | es | es-ES |
| English | en | en-US |
| Deutsch | de | de-DE |
| Français | fr | fr-FR |
| Italiano | it | it-IT |
| Português | pt | pt-PT |
| Slovenčina | sk | sk-SK |
| Svenska | sv | sv-SE |

### Qué cambia al elegir un idioma

- **Interfaz.** Cambian los menús, los controles y los mensajes con traducción disponible. Los nombres de archivos, reglas y dispositivos se tratan como datos. Los mensajes técnicos de herramientas externas pueden conservar su idioma original.
- **Procesados.** Las búsquedas y fichas de TMDB usan el idioma del navegador. Al abrir la biblioteca, las fichas ya confirmadas se consultan por su identificador de TMDB. La aplicación puede mostrar la ficha guardada mientras obtiene la traducción. La caché evita repetir la consulta en cada actualización.
- **Nuevos trabajos.** Una selección manual o un escaneo solicitado desde el navegador usa el idioma elegido al añadir el trabajo. El escaneo automático usa el idioma activo cuando se habilita el modo automático. Las nuevas fichas confirmadas se guardan en el idioma de la consulta.
- **Archivos existentes.** Cambiar la interfaz conserva las rutas, las fichas confirmadas, los NFO y las carátulas existentes. Dos navegadores pueden ver la misma película con títulos distintos. Los metadatos personales y los NFO locales mantienen el texto original.
- **Audio y subtítulos.** Cada regla selecciona estas pistas por separado. Puedes usar la interfaz en inglés y conservar únicamente el audio español.

Si TMDB carece de una traducción, la ficha puede mostrar el título original, una descripción vacía o los datos ya disponibles. La disponibilidad de traducciones depende de cada película y de cada episodio.

## Primer trabajo

1. Abre **Aceleración GPU** y comprueba que la tarjeta está operativa. Usa **Comprobar GPU** para volver a probar sus funciones después de actualizar el controlador o la imagen.
2. En **Perfil de conversión**, crea una regla y selecciona los formatos y códecs de entrada. Define la operación, la calidad y las pistas.
3. Ve a **Archivos** y pulsa **Actualizar**. Selecciona un vídeo para consultar sus datos. Usa **Probar ajustes** para comparar un fragmento o **Procesar** para añadir el archivo.
4. Sigue el trabajo en **Actividad**. Al terminar, abre la fila de **Completados** para consultar la ficha y los detalles de procesamiento.
5. En **Procesados**, revisa el resultado, el ahorro y el estado de la identificación. Puedes descargarlo o iniciar una nueva versión.

**Escanear carpeta** en Actividad añade a la cola los archivos elegibles. **Actualizar** en Archivos refresca el inventario. Con el modo automático activo, se buscan archivos nuevos cada 30 segundos. Desactivarlo detiene los nuevos escaneos y deja terminar los trabajos ya en cola.

La cola distingue activos, completados, incidencias y omitidos. En **Incidencias** puedes consultar el error o la cancelación. **Omitidos** incluye archivos excluidos por las reglas o los criterios de ahorro aplicables.

## Reglas de conversión

Las reglas activas se evalúan de arriba abajo. Se aplica la primera que coincida con el formato y el códec de entrada, el rango dinámico y los límites de tamaño y bitrate definidos. Si ninguna coincide, HWEncoderX usa el perfil predeterminado u omite el archivo según la opción elegida.

| Operación | Resultado | Ejemplo |
| --- | --- | --- |
| Convertir vídeo | Codifica en el códec elegido y permite configurar filtros, resolución y color | H.264 a H.265 |
| Recomprimir vídeo | Vuelve a codificar con el códec y las características del original | HEVC 4K a HEVC 4K |
| Conservar vídeo | Copia el vídeo y aplica la selección de pistas y contenedor | Eliminar audios no deseados de un MKV |

### Ejemplos de reglas

| Regla | Entrada | Operación |
| --- | --- | --- |
| H.264 a H.265 | MKV con H.264 | Convertir a HEVC, MKV, resolución original |
| Blu-ray AVC | ISO con H.264 | Convertir a HEVC, MKV, audio y subtítulos elegidos |
| UHD | ISO o MKV con HEVC | Recomprimir y conservar el rango dinámico |
| Seleccionar idiomas | MKV con el códec que quieras conservar | Conservar vídeo y filtrar pistas |

La resolución de salida se configura en **Convertir vídeo**. La opción **Mantener original** conserva las dimensiones del vídeo. Los límites de resolución respetan la proporción. Para material entrelazado, revisa **Corregir entrelazado** y prueba un fragmento antes de procesar toda la serie.

### Pistas y contenedores

MKV permite conservar más tipos de audio y subtítulos. En MP4, una pista incompatible puede requerir cambiar a MKV. La aplicación copia las pistas seleccionadas en su códec original. Si un filtro deja el archivo sin ninguna pista de audio válida, la aplicación pide revisar la selección.

Cada pista se filtra según el idioma declarado en el archivo. Las pistas sin idioma conocido se conservan. Puedes añadir códigos de idioma adicionales en el perfil. Si se excluye el audio predeterminado, el primer audio conservado con idioma identificado puede asumir esa función.

## Calidad y tamaño

**Automático · Estándar** utiliza los valores de partida del motor y el tipo de vídeo. **Priorizar calidad** aumenta la atención al detalle. **Priorizar compresión** busca mayor reducción. **Manual** permite elegir el valor del motor. El mismo número tiene significados distintos en Intel QSV, NVIDIA NVENC y AMD VAAPI.

El ahorro depende del material, la compresión previa, la GPU y las pistas conservadas. Para comparar, mide el resultado con una escena representativa de la misma fuente.

### Modo perceptual

El modo perceptual de HWEncoderX se basa en VMAF para ajustar la conversión o la recompresión de cada vídeo a tu pantalla y a la distancia desde la que lo ves. La GPU codifica escenas del original con varios ajustes. El motor de codificación compara las muestras y busca el ajuste que más espacio ahorra dentro de los límites de calidad.

**[Calcula la distancia y comprueba los límites de calidad](modo-perceptual.md)**

Si ningún ajuste reduce el vídeo H.265 dentro de los límites de calidad, HWEncoderX comprueba el filtro de audio. Si hay pistas que eliminar, copia el vídeo intacto y guarda las pistas elegidas solo si el archivo final ocupa menos. Si se conservan todos los audios, omite el trabajo.

### Objetivos de compresión

- **Reducción del bitrate original.** Un 25 % en un vídeo de 20 Mbps establece un objetivo de 15 Mbps para el vídeo.
- **Bitrate medio máximo.** Define un objetivo para el vídeo en Mbps.
- **Tamaño total máximo.** Incluye el vídeo, las pistas que se conservan y el contenedor.

El motor mide el resultado y registra si alcanzó el objetivo. Para un vídeo independiente, omite la salida si aumenta el tamaño o el bitrate de vídeo. El modo perceptual exige además reducir el tamaño y alcanzar el objetivo de calidad en las muestras. Las ISO siguen la política del apartado siguiente.

### Comparador

En **Archivos**, abre un vídeo y pulsa **Probar ajustes**. Elige la escena, su duración y la operación. El original y el resultado se muestran sobre el mismo fragmento sin audio. El corte puede ajustarse a los fotogramas clave. Compara los fotogramas, reproduce los fragmentos o descárgalos. El ahorro de una muestra representa esa escena y puede variar en la película completa.

## Imágenes ISO

1. Coloca la ISO de Blu-ray o UHD en la carpeta de entrada y activa **ISO** en la regla que corresponda.

    !!! note "Nota"
        **HWEncoderX** solo admite imágenes ISO sin cifrar. No descifra discos ni elimina protecciones anticopia.

2. Marca los códecs de entrada que quieres admitir. Una ISO con HEVC requiere una regla que acepte HEVC.
3. En **Archivos**, abre la ISO sin cifrar. Revisa los títulos sugeridos, los audios y los subtítulos. También puedes mostrar todos los títulos y elegir los que quieras procesar.
4. Pulsa **Procesar según el perfil**. El escaneo automático selecciona los títulos sugeridos que coinciden con los códecs habilitados.

El motor extrae cada título a un archivo temporal y aplica la primera regla que coincida. La operación **Conservar vídeo** es la que copia el vídeo original. **Convertir** y **Recomprimir** producen un vídeo codificado y verificado incluso si el resultado aumenta de tamaño o queda por debajo del objetivo perceptual. El trabajo muestra el aviso correspondiente.

Cuando el análisis perceptual encuentra varias opciones, prefiere la más pequeña que cumpla el objetivo y ahorre espacio. Si solo se alcanza la calidad con una salida mayor, elige la más pequeña de esas opciones. Si ninguna alcanza la calidad objetivo, prioriza la mejor calidad medida entre las que ahorran espacio. Si todas crecen, elige la mejor calidad medida. Cuando el análisis agota el tiempo sin una medición completa, se aplica **Priorizar calidad** y se indica en el resultado.

### Identificación de capítulos

El sistema interpreta el nombre del disco, consulta TMDB, examina los rótulos del vídeo y puede utilizar un índice específico de la edición. El índice relaciona la lista de reproducción, el tamaño y la duración con la temporada y el episodio. El orden de los títulos en el disco puede diferir del orden de emisión.

Una serie identificada se organiza por serie y temporada. Por ejemplo:

```text
Series/Serie 01/
  Temporada 01/
    Serie 01 S01E06.mkv
```

Si no hay una coincidencia segura, el título queda pendiente de identificación en **Procesados**. Abre su ficha y confirma el episodio correcto. Los índices de edición se guardan en `/config/disc-index/`.

## Catálogo y metadatos

Las imágenes oficiales de ambos registros incluyen la clave de aplicación de HWEncoderX para TMDB. Puedes buscar películas y episodios y obtener fichas y carátulas sin crear una cuenta de TMDB ni introducir una clave propia. La clave del proyecto es pública y se puede extraer de la imagen. El servidor hace las consultas en el idioma seleccionado y reutiliza las imágenes guardadas. En **Ajustes → Catálogo y metadatos** verás **TMDB configurado** y **Comprobar conexión**. El campo para introducir una clave solo aparece si el servidor carece de acceso.

- **Automática · Título y año exactos.** Las coincidencias verificadas permiten organizar la salida y exportar metadatos. Los resultados ambiguos requieren revisión.
- **Revisar en Procesados.** Abre la ficha, busca el título, verifica el año y, en series, indica temporada y episodio. Confirma la coincidencia y decide cuándo exportar u organizar.

**Exportar metadatos** crea archivos NFO e imágenes junto al vídeo. **Organizar salida** agrupa el resultado por contenido y exporta la ficha. Las bibliotecas compatibles pueden leer los archivos locales. Los metadatos exportados se guardan como archivos independientes.

La aplicación conserva los NFO y las imágenes que ya existen. Las carátulas y los fotogramas de capítulos se guardan en caché y se reutilizan. **Actualizar metadatos** busca coincidencias pendientes y actualiza las fichas que requieren una nueva revisión del catálogo.

Los datos y las imágenes provienen de TMDB. HWEncoderX utiliza su API y carece de certificación o patrocinio de TMDB.

### Ayuda con IA

La IA es opcional. En **Ajustes**, configura un proveedor compatible con Chat Completions mediante HTTPS, su modelo y la clave de API. Guarda la configuración, comprueba la conexión y activa **Ayuda con IA**. En **Modelo** puedes elegir entre los modelos del proveedor. Si la lista no está disponible, introduce el nombre manualmente.

La IA propone un título y un año a partir del nombre del archivo. Ayuda en búsquedas manuales y en la identificación de ISO cuando falla la búsqueda ordinaria. TMDB proporciona la ficha confirmada. El reconocimiento local de rótulos se ejecuta en el servidor. La consulta de IA envía el nombre del archivo.

### Telegram

En **Ajustes → Notificaciones de Telegram**, introduce el token del bot y el identificador de chat o canal. Elige los eventos, activa las notificaciones y guarda la configuración. Al activar los avisos por primera vez, el bot envía un mensaje de bienvenida con el logo de HWEncoderX. Puedes guardarlo y usarlo como foto de perfil del bot en @BotFather. Pulsa **Enviar prueba** para volver a recibirlo.

El aviso de un trabajo completado puede incluir la carátula, los formatos, la GPU, el tamaño antes y después y el ahorro o aumento. Un lote de títulos de una ISO genera un único resumen al terminar. Las notificaciones usan los datos guardados en el servidor y los mensajes de Telegram se generan en español.

## Aceleración GPU y HDR

La aplicación comprueba la capacidad de cada GPU con el controlador y el codificador instalados. Las opciones disponibles dependen del dispositivo y del archivo. En **Ajustes**, selecciona una GPU o deja la asignación automática. Cada GPU física puede procesar un trabajo de vídeo a la vez. Intel QSV y VAAPI pueden compartir la misma tarjeta.

La ruta de conversión requiere decodificación, filtros y codificación compatibles. El modo de copia conserva el vídeo sin volver a codificarlo. **Aceleración GPU** muestra la actividad, los recursos disponibles y los detalles de compatibilidad. La calibración opcional usa fragmentos de la biblioteca.

Para HDR10, HDR10+ y Dolby Vision, comprueba la ruta de conservación disponible en la GPU. La conservación de Dolby Vision 8.1 y HDR10+ requiere una ruta verificada de HEVC de 10 bits en MKV. Los perfiles con capas de mejora pueden requerir **Conservar vídeo**. La conversión a SDR permite ajustar el método de tone mapping. Revisa el rango de salida en la ficha del resultado.

## Diagnóstico

| Síntoma | Comprobación |
| --- | --- |
| La carpeta aparece vacía | Comprueba los montajes del NAS, la ruta de entrada y los permisos. Pulsa Actualizar. |
| Un vídeo no entra en la cola | Revisa la primera regla aplicable y sus códecs, formatos, rango y umbrales. |
| Una ISO no se procesa | Comprueba que ISO y el códec de cada título están habilitados. Revisa los títulos sugeridos. |
| La ficha aparece en otro idioma | Espera la carga de la traducción. Comprueba TMDB y la disponibilidad de datos en ese idioma. |
| Una película sigue pendiente de identificación | Confirma el título y el año en Procesados. Para una serie, revisa también temporada y episodio. |
| El trabajo falla al conservar HDR | Consulta la ruta disponible y los detalles del error en Incidencias. |
| Se muestra ahorro sin espacio libre adicional | La reducción compara los tamaños de las salidas y los originales conservados. |
| Los gráficos muestran cero | Comprueba si hay trabajos activos. Las cifras de transcodificación representan la actividad actual. |

## Mantenimiento de los idiomas

El selector está en `hwencoderx/static/index.html`. El script `i18n.js` usa el español como texto de origen y carga los diccionarios JSON de `static/locales/`. Los valores dinámicos se representan con marcadores como `{v1}`. Al modificar una traducción, conserva sus marcadores y revisa las etiquetas accesibles.

La API recibe `X-HWEncoderX-Language` con el código de idioma del navegador. `catalog.py` normaliza el código y define la configuración regional de TMDB. `library.py` mantiene las variantes de presentación en la tabla `localized_catalog`, separadas del registro confirmado. Las traducciones se descargan en segundo plano y los fallos temporales se vuelven a intentar después de cinco minutos.

Para añadir un idioma, incorpora la opción al selector, crea su diccionario JSON, añade el código regional a `catalog.LANGUAGES` y comprueba el cambio de idioma, la persistencia, los mensajes dinámicos y la visualización móvil. Prueba también una película y un episodio con TMDB y una ficha local.

```bash
python -m unittest discover -s tests
node tests/test_gpu_ui.cjs
```

La [validación de perfiles GPU](validacion-perfiles-gpu.md) recoge los ensayos y las mediciones de calidad. La [referencia técnica en inglés](https://github.com/MacRimi/HWEncoderX/blob/main/TECHNICAL.md) explica el despliegue, las dependencias y las variables de configuración.
