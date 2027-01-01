# HWEncoderX · Guía de uso y administración

HWEncoderX convierte vídeos e imágenes ISO de Blu-ray y UHD con la GPU del servidor. Lee los originales de una carpeta, comprueba cada resultado y lo guarda en otra. Los originales nunca se modifican ni se eliminan.

La guía sigue el orden de uso: instalar la aplicación, convertir el primer vídeo, crear reglas y dejar la cola trabajando con una o varias GPU. Para resolver un mensaje concreto, consulta [Diagnóstico](#diagnóstico).

## Preparar el servidor

Al terminar este apartado, la aplicación responde en el puerto 8098, lee los originales y puede guardar los resultados. Hay dos formas de instalarla:

- **En Proxmox VE 9.1 o posterior**, desde el catálogo de [OCI manager Apps de ProxMenux](#proxmenux-oci-manager-apps). Se crea un contenedor LXC sin necesidad de Docker.
- **En un servidor Linux amd64 con Docker**, mediante [Docker Compose](#docker-compose).

En ambos casos se usan tres carpetas:

| Contenido | Ruta en el contenedor | Acceso |
| --- | --- | --- |
| Originales | `/input` | Solo lectura |
| Resultados | `/output` | Lectura y escritura |
| Configuración, cola, cuentas y carátulas | `/config` | Lectura y escritura |

La entrada y la salida deben ser carpetas independientes: ninguna puede estar dentro de la otra. La carpeta `/config` se conserva al actualizar y conviene incluirla en los backups.

La interfaz funciona sin GPU y permite consultar archivos, cambiar ajustes y usar la operación **Conservar vídeo**. Para convertir o recomprimir hace falta una GPU compatible con Intel Quick Sync, NVIDIA NVENC o VAAPI.

### ProxMenux OCI manager Apps

HWEncoderX es una aplicación del catálogo. El asistente propone todos los valores y solo pide las carpetas, la red y la GPU.

**Antes de empezar**

- La carpeta de los vídeos debe estar accesible en el nodo Proxmox. Si está en un NAS, monta antes el recurso en el nodo.
- Para usar tarjetas NVIDIA, instala en el nodo el controlador y NVIDIA Container Toolkit. El [instalador de NVIDIA de ProxMenux](https://proxmenux.com/es/docs/oci-manager/hardware/) prepara ambos.

**Instalación**

1. En el menú de ProxMenux, abre **OCI manager Apps (Technology Preview)** y elige **Buscar aplicaciones**. Escribe `HWEncoderX` y selecciona la aplicación. También está en **Todas las aplicaciones**, en la categoría **Multimedia y streaming**. Si no aparece, usa **Actualizar catálogo**.
2. Elige **Instalar con la configuración predeterminada**.
3. Responde a las preguntas del asistente:

    | Pregunta | Qué indicar |
    | --- | --- |
    | **Almacenamiento para el contenedor y sus datos** | El almacenamiento de Proxmox donde se crea el contenedor. Solo aparece si hay varios. |
    | **Ruta del host para /input** | La carpeta del nodo con los originales. La propuesta es `/mnt/oci-shared/hwencoderx/input`. Se monta en solo lectura. |
    | **Dónde almacenar /output** | **Volumen de contenedor (incluido en backups)** crea un disco de 128 GB, con el tamaño editable. **Directorio del host (no incluido en backups de Proxmox)** guarda los resultados en una carpeta del nodo, por ejemplo la del NAS. |
    | Dirección IPv4 | DHCP o una dirección fija. |
    | **GPU para procesar vídeos** | Las tarjetas que recibe el contenedor, según la tabla siguiente. |
    | **Iniciar con Proxmox** e **Iniciar al terminar** | Si el contenedor arranca con el nodo y al acabar la instalación. |
    | Vigilancia | Si ProxMenux reinicia la aplicación cuando falla. |

4. Si el asistente ofrece dar acceso a la carpeta de salida, acéptalo. Si avisa de que HWEncoderX no puede leer los originales, anota la ruta y aplica los [permisos de las carpetas](#permisos-de-las-carpetas).
5. Comprueba el **Resumen de instalación** y confirma.

Al terminar se muestran la dirección de la aplicación, el usuario `admin` y su **Contraseña**, generada al azar. Guárdala para el [primer acceso](#administradores).

**Qué GPU elegir**

El asistente solo ofrece las opciones que permite el nodo y propone la más completa.

| Opción | Tarjetas que recibe el contenedor |
| --- | --- |
| **Intel Quick Sync / AMD VA-API** | Todas las Intel y AMD |
| **NVIDIA NVENC** | Todas las NVIDIA del nodo |
| **Intel / AMD + NVIDIA** | Todas las anteriores |
| **Solo interfaz web (sin GPU)** | Ninguna. Se pueden añadir más adelante. |

Si una tarjeta NVIDIA debe quedar libre para otra aplicación, [resérvala en HWEncoderX](#reservar-una-gpu).

**Instalar con la configuración avanzada** permite además elegir la contraseña inicial, los núcleos, la memoria, el tamaño de los discos, la red y qué tarjetas Intel o AMD se asignan. Los valores predeterminados son un contenedor sin privilegios con 2 núcleos, 2 GB de memoria, 8 GB de disco para el sistema y un volumen de 8 GB para `/config`.

La misma aplicación se puede instalar desde la pestaña **Menux** de ProxMenux Monitor.

### Docker Compose

La imagen se publica en [Docker Hub](https://hub.docker.com/r/macrimi/hwencoderx) como `macrimi/hwencoderx:latest` y en [GitHub Container Registry](https://github.com/MacRimi/HWEncoderX/pkgs/container/hwencoderx) como `ghcr.io/macrimi/hwencoderx:latest`. Es la misma en ambos registros.

**Prepara una carpeta para la instalación**

```bash
mkdir -p ~/hwencoderx
cd ~/hwencoderx
mkdir -p data/input data/output data/config
sudo chown 10001:10001 data/output data/config
(umask 077; set -C; printf 'HWENCODERX_ADMIN_PASSWORD=%s\n' "$(openssl rand -hex 32)" > .env)
```

El comando guarda la contraseña inicial de `admin` en `.env`. En ese mismo archivo puedes ajustar las rutas y los grupos de acceso del servidor. Si cambias la carpeta de salida, dale acceso de escritura al usuario 10001.

| Variable | Valor |
| --- | --- |
| `HWENCODERX_ADMIN_PASSWORD` | Contraseña inicial de `admin`, entre 8 y 256 caracteres |
| `BIND_ADDRESS` | Dirección IP del servidor en la red local. Con `127.0.0.1` solo se accede desde el propio servidor. |
| `INPUT_PATH`, `OUTPUT_PATH` | Carpetas de los originales y de los resultados |
| `MEDIA_GID` | Grupo numérico que puede leer los originales |
| `RENDER_GID`, `VIDEO_GID` | Grupos numéricos de los dispositivos Intel y AMD, que se obtienen con `stat -c '%n %g' /dev/dri/*` |

Por ejemplo, para usar tus carpetas de vídeos, añade estas líneas a `.env` y sustituye las rutas por las tuyas.

```dotenv
INPUT_PATH=/srv/media/originals
OUTPUT_PATH=/srv/media/converted
```

Elige la pestaña de tu hardware y copia el ejemplo completo en un archivo llamado `compose.yaml`, junto a `.env`.

=== "Intel / AMD"

    ```yaml
    --8<-- "intel-amd.yaml"
    ```

=== "NVIDIA"

    ```yaml
    --8<-- "nvidia.yaml"
    ```

=== "Intel / AMD + NVIDIA"

    ```yaml
    --8<-- "mixed.yaml"
    ```

=== "Solo web (sin GPU)"

    ```yaml
    --8<-- "web.yaml"
    ```

NVIDIA requiere el controlador, NVIDIA Container Toolkit y su especificación CDI en el servidor. Compose limita la aplicación a 2 núcleos y 2 GB de memoria. Con varias GPU, aumenta `HWENCODERX_CPUS` y `HWENCODERX_MEMORY`.

**Descarga la imagen y arranca la aplicación**

```bash
docker compose pull
docker compose up -d
```

### Permisos de las carpetas

HWEncoderX se ejecuta con un usuario sin privilegios, que debe poder leer los originales y escribir en la salida. Su número depende de la instalación:

| Instalación | Usuario visto desde el servidor |
| --- | --- |
| Docker | `10001` |
| ProxMenux, contenedor sin privilegios | `110001` |

En un contenedor sin privilegios, Proxmox suma 100000 al número de cada usuario. Por eso el usuario 10001 de la aplicación es el 110001 del nodo.

Las reglas ACL dan acceso a ese usuario sin cambiar el propietario ni los permisos de los demás. En el nodo Proxmox, sustituye las rutas y ejecuta estas órdenes. Si falta `setfacl`, instala el paquete `acl`.

```bash
# Lectura de los originales
setfacl -R -m u:110001:rX /mnt/videos
setfacl -R -d -m u:110001:rX /mnt/videos

# Lectura y escritura en la salida
setfacl -R -m u:110001:rwX /mnt/convertidos
setfacl -R -d -m u:110001:rwX /mnt/convertidos
```

La segunda línea de cada par aplica el mismo permiso a los archivos que se añadan después. Con Docker, usa `10001` en lugar de `110001`.

Ten en cuenta estos casos:

- **Carpetas superiores.** El usuario debe poder atravesar todas las carpetas de la ruta. Si una de ellas está cerrada, añade `setfacl -m u:110001:x` sobre esa carpeta.
- **Recursos CIFS/SMB.** Los permisos se fijan al montar el recurso, con las opciones `uid=110001,gid=110001` o con `file_mode` y `dir_mode`.
- **Recursos NFS.** Los permisos se asignan en el NAS.
- **ZFS.** El conjunto de datos necesita `acltype=posixacl`.

Las carpetas que crea ProxMenux durante la instalación tienen el propietario correcto.

### Administradores

Abre `http://` seguido de la dirección del servidor y el puerto `8098`. Entra como `admin` con la contraseña inicial.

En **Ajustes → Administradores**:

- Junto a tu cuenta, pulsa **Cambiar contraseña**. Escribe la nueva contraseña (8–256 caracteres), repítela en el campo de confirmación y pulsa **Guardar**. Se cerrarán las sesiones de esa cuenta. Vuelve a entrar con el mismo usuario y la nueva contraseña.
- **Añadir administrador** crea otra cuenta con los mismos permisos.
- **Eliminar** retira una cuenta y cierra sus sesiones. No aparece en la cuenta con la que has entrado.

La contraseña inicial solo se usa mientras no existe `/config/admins.json`. La sesión se cierra 30 minutos después de cerrar u ocultar la página y, como máximo, a las 12 horas.

### Acceso por HTTPS

Para entrar desde fuera de la red local, publica la aplicación mediante un proxy inverso con HTTPS y define `HWENCODERX_SECURE_COOKIES=1`. Con esta variable, el navegador solo envía la sesión por conexiones cifradas. El acceso directo por `http://` deja de iniciar sesión.

- **ProxMenux.** Abre **Gestionar aplicaciones OCI instaladas**, elige HWEncoderX, **Modificar: editar recursos, red, rutas y GPU** y **Variables**.
- **Docker Compose.** Añade la variable a `.env` y repite `docker compose up -d`.

`FORWARDED_ALLOW_IPS` indica la dirección del proxy. Con Docker, usa la que ve el contenedor: la puerta de enlace de su red Docker si el proxy está en el servidor, o la IP del contenedor del proxy. Así la aplicación reconoce la dirección real de cada visitante cuando limita los intentos de acceso.

<span id="primer-trabajo"></span>

## Procesar el primer vídeo

Este recorrido convierte un único archivo y permite valorar el resultado antes de procesar toda la biblioteca.

1. En **Aceleración GPU**, comprueba que la tarjeta aparece como **Libre**. **Comprobar GPU** repite las pruebas, por ejemplo después de cambiar el controlador.
2. En **Perfil de conversión**, revisa el perfil predeterminado: códec de salida, calidad y pistas. Pulsa **Guardar perfil** si cambias algo.
3. En **Archivos**, pulsa **Actualizar** y abre un vídeo.
4. Pulsa **Probar ajustes** para [comparar una escena](#comparador), o **Procesar** para convertir el vídeo completo.
5. Sigue el avance en **Actividad**. Al terminar, el vídeo pasa a **Completados**.
6. En **Procesados**, abre el resultado para ver el ahorro, las pistas y la ficha. Desde ahí se puede descargar o **Procesar nuevamente**.

El archivo de salida indica el formato en el nombre, por ejemplo `Película_HEVC_SDR.mkv`. Si dos originales comparten nombre, como `Película.avi` y `Película.mkv`, el segundo resultado se numera. Una nueva versión tampoco sustituye a la anterior.

Si el título y el año coinciden exactamente con TMDB, el resultado se guarda en la carpeta de su película o serie con el nombre del [catálogo](#catálogo-y-metadatos).

**Reducción neta** compara el tamaño de los resultados con el de sus originales. El disco no gana espacio mientras se conserven ambos.

## Reglas de conversión

Las reglas permiten tratar cada tipo de vídeo de una forma distinta, por ejemplo convertir H.264 y dejar intacto el vídeo HEVC. Se crean en **Perfil de conversión** con **+ Nueva regla**.

Cada archivo recorre las reglas activas de arriba abajo y usa la primera que coincide. **Si ninguna regla coincide** decide qué ocurre con el resto: **Usar perfil predeterminado** u **Omitir archivo**.

Una regla tiene dos partes:

1. **Qué archivos procesar.** Contenedores y códecs de entrada, rango dinámico, tamaño y bitrate. **Omitir vídeos que ya cumplen el perfil** evita recodificar lo que ya tiene el formato elegido. No actúa con el modo perceptual ni con un objetivo de compresión: en esos casos, desmarca en **Códecs de vídeo de entrada** los que no quieras procesar.
2. **Qué hacer con ellos.** La operación, el formato de salida, la calidad, las pistas y las [GPU](#varias-gpu-a-la-vez).

| Operación | Resultado | Ejemplo |
| --- | --- | --- |
| **Convertir vídeo** | Codifica en el códec elegido y permite cambiar resolución, color y filtros | H.264 a H.265 |
| **Recomprimir vídeo** | Codifica de nuevo con el códec y las características del original | HEVC 4K a HEVC 4K |
| **Conservar vídeo** | Copia el vídeo sin recodificar y aplica la selección de pistas y contenedor | Eliminar audios de un MKV |

Los cambios se aplican a los próximos trabajos y reintentos. Un vídeo que ya está en la cola conserva la regla y las GPU que tenía al añadirse. En los títulos de una ISO, la regla y las GPU se eligen al extraerlos. Para aplicarle las nuevas, usa **Cancelar en cola** y después **Volver a poner en cola** en **Incidencias**.

### Ejemplos de reglas

| Regla | Entrada | Operación y salida |
| --- | --- | --- |
| H.264 a H.265 | MKV con H.264 | **Convertir vídeo**, HEVC, MKV, resolución original |
| Blu-ray | ISO con H.264 | **Convertir vídeo**, HEVC, MKV, idiomas elegidos |
| UHD | ISO o MKV con HEVC | **Recomprimir vídeo**, que conserva el rango dinámico |
| Seleccionar idiomas | MKV con cualquier códec | **Conservar vídeo** y filtrar pistas |

**De la regla a la primera prueba: MKV H.265 con tu idioma de audio**

1. En **Perfil de conversión** → **+ Nueva regla**, ponle un nombre reconocible. En las condiciones de entrada marca solo MKV y H.265 / HEVC. Si tienes una regla más general que también los admite, coloca esta por encima.
2. Elige **Recomprimir vídeo**, activa **Modo perceptual** e indica la pantalla y la distancia de visionado. En Audio elige **Filtrar por idiomas** y marca tu idioma. Configura los subtítulos por separado. Pulsa **Guardar regla**.
3. En **Archivos**, actualiza la lista, abre un MKV que coincida y comprueba el nombre de la regla. Pulsa **Probar ajustes**, elige una escena con movimiento y genera la comparación. Revisa detalle y tamaño. Procesa primero ese archivo y comprueba en la salida las pistas de audio antes de activar el modo automático.

En un MKV HEVC completo, si ningún ajuste perceptual logra el ahorro y la calidad requeridos pero el filtro elimina alguna pista de audio, se copia el vídeo original con las pistas seleccionadas. La salida solo se guarda si ocupa menos. Si no hay audio que quitar, se omite el archivo. Los títulos ISO siguen la política de la sección de imágenes ISO.

| Objetivo | Operación | Calidad y tamaño |
| --- | --- | --- |
| Elegir según la pantalla | **Convertir vídeo** / **Recomprimir vídeo** | **Modo perceptual** elige la calidad y desactiva el ajuste de calidad y el límite de compresión. |
| Elegir la calidad | **Convertir vídeo** / **Recomprimir vídeo** | Preajuste automático o calidad manual. Se puede añadir un objetivo de compresión compatible. |
| Reducir un 25 % el bitrate de vídeo | **Convertir vídeo** / **Recomprimir vídeo** | Desactiva el perceptual, elige reducción del bitrate, introduce 25 y desactiva el modo de calidad para usar solo ese objetivo. |
| Quitar pistas sin recodificar | **Conservar vídeo** | Selecciona contenedor e idiomas. No se aplica ningún ajuste de calidad ni de bitrate. |

Las opciones disponibles dependen de la GPU, el códec y la profundidad de color. La calidad manual solo se puede combinar con un objetivo si la GPU admite esa combinación.

**Resolución de salida** está disponible en **Convertir vídeo**. **Original** mantiene las dimensiones, mientras que los límites como 1080p respetan la proporción. Reducir la resolución de un vídeo HDR lo convierte a SDR. Para grabaciones de televisión o DVD con líneas horizontales en movimiento, activa **Corregir entrelazado** y prueba un fragmento.

### Pistas y contenedores

En **Audio y subtítulos** se elige entre conservar todas las pistas o **Filtrar por idiomas**. El filtro usa el idioma declarado en el archivo y siempre conserva las pistas sin idioma conocido. Si se excluye el audio predeterminado, lo sustituye el primer audio conservado con idioma identificado.

Las pistas conservadas se copian sin recodificar. El contenedor determina cuáles caben:

| Contenedor | Audio | Subtítulos |
| --- | --- | --- |
| **MKV** | Casi todos los formatos. El audio LPCM de Blu-ray y DVD se guarda como PCM estándar, sin pérdida. | Los de texto y los gráficos de Blu-ray y DVD. Los de texto de MP4 se guardan como SRT. |
| **MP4** | AAC, AC-3, E-AC-3, MP3 y ALAC | Texto de MP4 |

MKV no admite teletexto, CEA-608, TTML ni XSUB. Si una pista elegida no cabe en el contenedor, el trabajo no continúa y el mensaje indica cuál es. La solución es elegir MKV o excluir su idioma.

### Vídeos omitidos

Un vídeo omitido no es un error: la aplicación ha comprobado que no debe o no conviene procesarlo. En **Archivos**, el filtro **Omitidos** muestra el motivo de cada uno. **Actividad → Omitidos** contiene solo los que se descartan después de entrar en la cola, por ejemplo porque la salida ocupa más que el original.

| Motivo | Qué revisar |
| --- | --- |
| Contenedor, códec de entrada o rango dinámico desactivado | **Qué archivos procesar**, en la regla o el perfil |
| Tamaño o bitrate de entrada fuera de la condición | Los límites de **Tamaño y bitrate de entrada** |
| **Recomprimir vídeo** no está disponible para el códec | Usa **Convertir vídeo** para ese códec. En **Códecs de vídeo de entrada** aparece sombreado. |
| Ninguna regla coincide con el archivo | **Si ninguna regla coincide** |
| Ya cumple el perfil de salida | **Omitir vídeos que ya cumplen el perfil** |
| El archivo ya conserva las pistas elegidas | No hay pistas que eliminar |
| La salida ocupa más, o supera el bitrate de vídeo del original | La calidad elegida es alta para ese archivo. Prueba **Priorizar compresión** o el modo perceptual. |
| Ningún ajuste cumple el objetivo de calidad y reduce el tamaño | El original está muy comprimido para esa pantalla y distancia |

Para procesar un archivo que excluyen las reglas, cambia la regla o el perfil, pulsa **Actualizar** en **Archivos** y después **Procesar**. Si el vídeo se omitió después de entrar en la cola, el botón es **Intentar de nuevo**.

## Varias GPU a la vez

<span id="aceleración-gpu-y-hdr"></span>

Con varias tarjetas, HWEncoderX convierte un vídeo en cada una. No hay que configurar nada: **Aceleración GPU** detecta y prueba todas las que recibe el contenedor, aunque sean de fabricantes distintos.

**Vídeos a la vez** aparece cuando hay más de una tarjeta. **Automático · Uno por GPU** usa todas las habilitadas. Un número menor limita la carga del servidor. Cada GPU convierte un solo vídeo, por lo que un número mayor que el de tarjetas no añade trabajos.

| Estado | Significado |
| --- | --- |
| **Libre** | Espera un trabajo compatible. |
| **Convirtiendo** | Procesa un vídeo. |
| **Reservada** | No recibe trabajos nuevos. |
| **No disponible** | No responde o no supera la prueba de codificación. |
| **Comprobando…** | Se están probando sus funciones o hay una calibración en curso. |

La GPU que queda libre toma el trabajo más antiguo que puede hacer. Un vídeo que necesita una tarjeta ocupada no detiene a los demás. **Conservar vídeo** y la extracción de títulos ISO no usan GPU y se procesan de uno en uno.

### Reservar una GPU

Reservar una tarjeta la deja libre para otra aplicación, como un servidor multimedia. En **Aceleración GPU**, apaga su interruptor. Si está convirtiendo, termina el vídeo en curso y no recibe más.

La reserva se mantiene hasta que se vuelve a encender el interruptor. Con todas las tarjetas reservadas, la cola espera.

### Elegir las GPU de un perfil

De forma predeterminada, cada vídeo usa la primera GPU libre y compatible. Para enviar un tipo de vídeo a tarjetas concretas, abre la regla o el perfil predeterminado y cambia **GPU de procesamiento** a **Elegir GPU**. Marca una o varias.

Un ejemplo es enviar los vídeos HDR a la tarjeta más potente y dejar el resto en **Automático · Cualquier GPU habilitada**. Los vídeos de una regla solo usan las GPU marcadas. Si están reservadas o no responden, esperan.

La opción aparece con dos o más tarjetas y no se muestra en **Conservar vídeo**.

### Si una GPU deja de responder

Cuando una conversión falla, la aplicación prueba la tarjeta con un vídeo generado:

- **La tarjeta no responde.** El trabajo vuelve a la cola y continúa en otra GPU compatible. La tarjeta pasa a **No disponible**, se comprueba cada pocos minutos y vuelve a recibir trabajos en cuanto responde. Telegram avisa de ambos cambios si **Incidencias** está activado.
- **La tarjeta funciona.** El problema está en el archivo o en los ajustes. Si falla al preparar la conversión, se prueba otra ruta compatible y, si ninguna sirve, el vídeo pasa a **Incidencias**. Si falla durante la conversión, pasa directamente a **Incidencias**.

Un mismo trabajo vuelve a la cola por este motivo dos veces como máximo.

### Añadir o quitar tarjetas

Al cambiar las tarjetas del servidor, asígnalas también al contenedor:

- **ProxMenux.** Abre **Gestionar aplicaciones OCI instaladas**, elige HWEncoderX y **Modificar: editar recursos, red, rutas y GPU**. En **Aceleración**, selecciona la opción que corresponda. Después usa **Revisar y aplicar** y confirma. En la misma pantalla, **Núcleos de CPU** y **RAM en MiB** permiten dar más recursos a un contenedor con varias GPU.
- **Docker Compose.** Cambiar de GPU requiere ajustar `compose.yaml` y ejecutar `docker compose up -d`.

## Cola de trabajos

La cola guarda los vídeos pendientes y los reparte entre las GPU. Se controla desde **Actividad**, que separa los trabajos en **Activos**, **Completados**, **Incidencias** y **Omitidos**.

### Añadir vídeos

| Forma | Cuándo conviene |
| --- | --- |
| **Archivos → Procesar** | Para un vídeo concreto |
| **Escanear carpeta** | Para añadir de una vez todo lo que coincide con las reglas |
| **Modo automático** | Para procesar los vídeos nuevos sin intervención. Busca cada 30 segundos. |

**Escanear carpeta** abre una ventana de confirmación con la carpeta, el número de archivos y los perfiles que se aplicarán. **Añadir a la cola** inicia el escaneo. Los vídeos que ya figuran en el historial no se repiten.

Un archivo que se está copiando se añade cuando pasan 30 segundos sin cambios. Desactivar el modo automático detiene la búsqueda, y los trabajos que ya están en la cola continúan.

### Pausar, cancelar y reintentar

- **Pausar cola.** Los vídeos en curso terminan y no empieza ninguno más. La pausa se mantiene al reiniciar. **Reanudar cola** continúa. Las comparaciones de **Probar ajustes** se generan aunque la cola esté en pausa.
- **Cancelar en cola.** Retira todos los trabajos que esperan, previa confirmación. Los que están en curso continúan. Para detener uno de ellos, usa **Cancelar** en su fila.
- **Reintentar fallidos.** En **Incidencias**, vuelve a añadir los trabajos con error o interrumpidos cuyo original no ha cambiado.
- **Volver a poner en cola.** En **Incidencias**, recupera los trabajos cancelados cuyo original no ha cambiado.

### Trabajos en espera

Cuando un trabajo no puede empezar, **Actividad** muestra el aviso **La cola está esperando.** o, si se están convirtiendo otros vídeos, **Hay vídeos en espera.** Debajo aparece el motivo del primer trabajo que no puede empezar: falta espacio, las GPU están reservadas o no responden, o no hay memoria libre en la tarjeta. Los demás continúan.

Si la carpeta de entrada está vacía o no está disponible, o si la de salida no responde, espera toda la cola. En todos los casos, los trabajos empiezan solos cuando el motivo desaparece.

### Espacio libre

Antes de empezar, cada trabajo comprueba el espacio de la carpeta de salida:

| Trabajo | Espacio libre aproximado |
| --- | --- |
| Conversión habitual | 1,2 veces el tamaño del original |
| HEVC en MKV que conserva HDR10, HDR10+ o Dolby Vision | 3,5 veces el tamaño del original |
| Título de una ISO | El tamaño del título, además de lo anterior |

El modo perceptual necesita también espacio temporal en `/tmp`, dentro del disco del contenedor: unos 3 GB por análisis y hasta 5 GB en vídeos 4K de 50 o 60 fotogramas por segundo. Los análisis se hacen de uno en uno, así que esta cantidad no aumenta con el número de GPU. El disco de 8 GB que propone ProxMenux tiene en cuenta ese uso.

Si falta espacio, el trabajo espera. Solo falla cuando necesita más de lo que cabe en todo el disco de salida.

### Reinicios y cortes de luz

Los trabajos que esperaban siguen en la cola después de reiniciar el contenedor o de un corte de luz. Lo que ocurre con los que estaban en curso depende del modo:

| Modo automático | Conversión interrumpida |
| --- | --- |
| Activado | Vuelve a la cola y empieza desde el principio, dos veces como máximo |
| Desactivado | Pasa a **Incidencias**, donde se puede usar **Reintentar fallidos** |

Los archivos a medias se eliminan al arrancar. Un resultado que se guardó antes del corte cuenta como completado. Las muestras de **Probar ajustes** no se reanudan.

### Comprobaciones antes de guardar

Un resultado solo aparece en la carpeta de salida cuando está completo. Antes se comprueba que:

- la duración, el final del vídeo y el número de fotogramas corresponden al original;
- están todas las pistas elegidas;
- se conservan los metadatos HDR, si el perfil lo pide;
- el original no ha cambiado durante la conversión.

Los archivos existentes nunca se sobrescriben, tampoco en discos exFAT o recursos de red sin enlaces físicos.

## Calidad y tamaño

El objetivo es reducir el tamaño sin una pérdida visible. Hay tres formas de elegir la calidad, de menor a mayor control:

| Forma | Qué hace |
| --- | --- |
| **Modo perceptual** | Mide escenas de cada vídeo y busca el ajuste para la pantalla indicada |
| **Automático** | Aplica un ajuste de partida según la GPU, el códec y la resolución. **Estándar** equilibra calidad y tamaño, **Priorizar calidad** conserva más detalle y **Priorizar compresión** reduce más. |
| **Manual · Control de calidad** | Permite elegir el valor del codificador. El mismo número tiene efectos distintos en Intel, NVIDIA y AMD. |

El ahorro depende del original, su compresión previa, la GPU y las pistas conservadas. Un vídeo independiente cuyo resultado ocupa más que el original, o aumenta el bitrate de vídeo, se omite.

### Códecs de salida

**Códec de salida** ofrece tres formatos al convertir un vídeo:

| Códec | Cuándo elegirlo | GPU necesaria |
| --- | --- | --- |
| H.264 | Para reproductores y televisores antiguos | Intel, AMD o NVIDIA con codificador H.264 |
| HEVC (H.265) | Equilibrio entre tamaño y compatibilidad. Es el único que conserva el HDR. | Intel, AMD o NVIDIA con codificador HEVC |
| AV1 | Mayor compresión, con una GPU y un reproductor recientes. No conserva el HDR: un original HDR hay que convertirlo a SDR. | Intel Arc o Core Ultra · NVIDIA RTX 40 o posterior · AMD Radeon RX 7000 o posterior, y gráficas integradas Radeon 780M y similares |

HWEncoderX comprueba cada códec con una prueba real y nunca usa la CPU como sustituto. Si la GPU no puede crear un formato, la opción aparece desactivada. Muchas GPU reproducen AV1 pero no pueden crearlo. **Recomprimir vídeo** conserva el códec del original y está disponible para H.264, HEVC y AV1, si la GPU puede crearlos. Con otro códec, la regla no se aplica a ese vídeo y se usa la siguiente. Si ninguna lo admite, se omite. Para procesarlo, usa **Convertir vídeo**. **Aceleración GPU** indica **Probado** o **No disponible** para cada códec.

Las GPU del banco de pruebas no crean AV1. Antes de convertir una colección a este formato, comprueba el tamaño y la imagen de una escena con **Probar ajustes**.

### Comparador

**Probar ajustes** permite ver el efecto de un perfil en una escena antes de procesar el vídeo. El vídeo debe durar al menos 3 segundos y hace falta una GPU sin reservar.

1. En **Archivos**, abre un vídeo y pulsa **Probar ajustes**. La ventana se abre con los ajustes de la regla que le corresponde o los del perfil predeterminado. **Empezar desde cero** los vacía y **Volver a los ajustes guardados** los recupera. Con una regla de **Conservar vídeo**, hay que elegir la operación.
2. Elige la **Escena** y una duración de 3 a 45 segundos. Las escenas oscuras, con grano o con mucho movimiento son las más exigentes.
3. Pulsa **Generar comparación**. El original y el resultado se muestran sobre el mismo fragmento, sin audio.
4. Si el resultado convence, **Procesar** convierte el vídeo completo con esos ajustes. Para probar otros, abre **Configurar perfil de salida** y genera otra comparación. Si la muestra ocupa más o no alcanza el objetivo de calidad, **Cambiar ajustes** abre esa misma sección.

El ahorro mostrado corresponde a esa escena y puede variar en el vídeo completo. Las muestras son temporales y no cuentan en el ahorro total.

### Modo perceptual

El modo perceptual responde a una pregunta: cuánto se puede comprimir este vídeo sin que se note en una pantalla concreta y a una distancia concreta. Compara escenas del original con varias versiones comprimidas mediante VMAF y elige la más pequeña que respeta los límites de calidad.

Actívalo en la regla e indica la **Pantalla de destino**. Mientras está activo, elige él mismo la calidad y sustituye a los objetivos de compresión.

La página [Modo perceptual](modo-perceptual.md) permite calcular la distancia, muestra los límites y explica qué ocurre cuando ningún ajuste los cumple.

### Objetivos de compresión

**Objetivo de compresión (opcional)** fija un límite cuando importa más el tamaño que la calidad:

- **Reducción del bitrate de vídeo (%).** Un 25 % en un vídeo de 20 Mbps establece un objetivo de 15 Mbps.
- **Bitrate medio objetivo (Mbps).** Fija el bitrate del vídeo.
- **Tamaño total objetivo (GB).** Incluye el vídeo, las pistas conservadas y el contenedor.

El resultado indica si se alcanzó el objetivo.

### HDR y Dolby Vision

**Color y rango dinámico** decide si se conserva el HDR del original o se convierte a SDR para pantallas que no lo admiten.

| Original | Conservar al convertir o recomprimir | Otras opciones |
| --- | --- | --- |
| HDR10 y HLG | Con HEVC de 10 bits y resolución original | Convertir a SDR |
| HDR10+ y Dolby Vision 8.1 | Con HEVC de 10 bits, MKV y resolución original | Convertir a SDR o dejar solo HDR10 |
| Dolby Vision 5 y perfiles 8 distintos del 8.1, como el 8.4 | No disponible | Convertir a SDR o **Conservar vídeo** |
| Dolby Vision 7 y otros perfiles | No disponible | **Conservar vídeo** |

Cada GPU se prueba por separado, y las opciones dependen de las que supera. **Aceleración GPU → Compatibilidad y diagnóstico** muestra el detalle.

## Imágenes ISO

Una imagen ISO de Blu-ray o UHD contiene varios títulos: la película, los capítulos de una serie o los extras. HWEncoderX extrae los elegidos y los procesa como vídeos independientes.

!!! note "Nota"
    **HWEncoderX** solo admite imágenes ISO sin cifrar. No descifra discos ni elimina protecciones anticopia.

1. En la regla o el perfil, activa **ISO** en los contenedores de entrada y marca el códec de los títulos. Un UHD suele usar HEVC y un Blu-ray, H.264.
2. Copia la ISO en la carpeta de entrada. En **Archivos**, pulsa sobre su nombre para abrir la ventana **Analizar ISO**. El botón **Procesar** de la lista añade directamente los títulos sugeridos.
3. Revisa los títulos sugeridos, con su duración, audios y subtítulos. **Mostrar los … títulos** enseña también el resto.
4. Pulsa **Procesar según el perfil**.

El escaneo y el modo automático añaden los títulos sugeridos cuyo códec está activado.

El resultado de una ISO se guarda siempre que supera las comprobaciones, aunque ocupe más que el original o no alcance el objetivo de calidad. El trabajo muestra el aviso correspondiente. Para copiar el vídeo sin recodificar, usa **Conservar vídeo**.

### Identificación de capítulos

En el disco de una serie, el orden de los títulos puede diferir del orden de emisión. Para relacionarlos, la aplicación usa el nombre del disco, TMDB, los rótulos del propio vídeo y, si existe, un índice de la edición guardado en `/config/disc-index/`.

Los capítulos identificados se organizan por serie y temporada:

```text
Series/Serie 01/
  Temporada 01/
    Serie 01 S01E06.mkv
```

Sin una coincidencia segura, el título queda pendiente en **Procesados**. Abre su ficha y confirma el episodio.

## Catálogo y metadatos

El catálogo añade título, descripción y carátula a cada resultado, y puede ordenar la carpeta de salida para un servidor multimedia. Los datos proceden de TMDB. Las imágenes oficiales incluyen el acceso, sin necesidad de cuenta ni clave propia. **Comprobar conexión**, en **Ajustes → Catálogo y metadatos**, confirma que funciona.

**Identificación de vídeos tras la conversión** ofrece dos opciones. Después de elegir, pulsa **Guardar ajustes**:

- **Automática · Título y año exactos.** Es la opción predeterminada. Si la coincidencia es segura, organiza el resultado y guarda su ficha. Los casos dudosos quedan pendientes de revisión.
- **Revisar en Procesados.** Cada identificación se confirma a mano, salvo los títulos de una ISO reconocidos con seguridad y los vídeos que ya tienen un archivo NFO.

Para identificar un vídeo, ábrelo en **Procesados**, busca el título y comprueba el año. En una serie, indica también la temporada y el episodio. Con la ficha confirmada:

- **Exportar metadatos** crea el archivo NFO y las imágenes junto al vídeo.
- **Organizar salida** lo coloca además en la carpeta de su película o serie.

Los NFO y las imágenes que ya existen se conservan. **Actualizar metadatos** repite la búsqueda de los vídeos pendientes.

HWEncoderX usa la API de TMDB, pero no está certificado ni patrocinado por TMDB.

### Ayuda con IA

La IA es opcional y ayuda con los nombres de archivo difíciles: propone un título y un año para buscar en TMDB, que aporta la ficha. Se usa al identificar una ISO, si la búsqueda normal falla, y en las búsquedas manuales: en **Procesados**, abre el vídeo, despliega **Identificar o cambiar ficha** y pulsa **Ayuda con IA**. La identificación automática de los demás vídeos no la utiliza.

1. En **Ajustes** → **Catálogo y metadatos**, abre **Configurar proveedor de IA**. Para usar Gemini, crea una clave en [Google AI Studio](https://aistudio.google.com/apikey), pégala en **Clave de API** y usa `https://generativelanguage.googleapis.com/v1beta/openai` como URL. HWEncoderX añade las rutas de modelos y de Chat Completions.
2. Pulsa **Actualizar modelos** y selecciona un modelo de texto al que tenga acceso tu clave. Si el proveedor no devuelve una lista, elige **Introducir modelo manualmente** e introduce el identificador exacto que publica el proveedor.
3. Pulsa **Guardar proveedor** y después **Comprobar IA**. Si la prueba da error, revisa la URL base, la clave y el acceso al modelo. Cuando pase, activa **Ayuda con IA** y pulsa **Guardar ajustes**.
4. En **Procesados**, abre un vídeo con un nombre difícil, despliega **Identificar o cambiar ficha** y pulsa **Ayuda con IA**. Verás el título propuesto en la búsqueda y las coincidencias que devuelva TMDB. Comprueba el año y elige la ficha correcta.

También puedes usar otro proveedor HTTPS compatible con Chat Completions. Si el botón de ayuda no aparece en Procesados, comprueba que TMDB esté configurado y que hayas guardado la activación del asistente.

Cada consulta envía al proveedor el nombre del archivo. El vídeo no sale del servidor.

### Telegram

Los avisos permiten seguir la cola sin abrir la aplicación.

**Crear el bot y elegir dónde recibir los avisos**

1. Abre [@BotFather](https://t.me/BotFather) en Telegram, envía `/newbot` y elige un nombre y un nombre de usuario para el bot. Guarda el token que te entrega BotFather para introducirlo en HWEncoderX.
2. **Chat privado:** abre la conversación con el bot recién creado y envíale `/start`. **Canal:** añade el bot como administrador con permiso para publicar y publica un mensaje nuevo en el canal. Si el canal es público, puedes usar su nombre de usuario, por ejemplo `@mi_canal`, e ir directamente a la configuración en HWEncoderX.

Para obtener el ID numérico de un chat privado o un canal, pega este bloque en un terminal con Python 3 e introduce el token cuando se solicite. Busca el nombre del destino y copia el número completo, incluido el signo si es negativo. Si no aparece, envía un mensaje nuevo en ese destino y repite la consulta. [Telegram Bot API](https://core.telegram.org/bots/api#getupdates)

```bash
--8<-- "telegram-chat-id.sh"
```

**Conectar HWEncoderX y comprobar la entrega**

1. En **Ajustes → Notificaciones de Telegram**, abre **Configurar bot y avisos**.
2. Introduce el **Token del bot** y el **ID del chat o canal**.
3. Marca los avisos: **Completados**, **Incidencias** e **Identificación pendiente**.
4. Activa las notificaciones, pulsa **Guardar Telegram** y después **Enviar prueba**.

La prueba se completa cuando recibes el mensaje en el destino elegido. Si no llega, comprueba el ID y que hayas iniciado la conversación privada o autorizado al bot a publicar en el canal.

El aviso de un vídeo completado incluye los formatos, la GPU, el tamaño y el ahorro. Un lote de títulos de una ISO genera un único resumen. **Incidencias** incluye también los vídeos omitidos después de entrar en la cola, y avisa cuando una GPU deja de responder y cuando se recupera. Los avisos se envían en español. El mensaje de bienvenida y el de prueba usan el idioma de la interfaz.

El mensaje de bienvenida contiene el logotipo de HWEncoderX, que se puede usar como foto del bot en @BotFather.

## Idiomas

El selector de la esquina superior derecha cambia el idioma de la interfaz, las fechas y las fichas del catálogo. La elección se guarda en cada navegador. En la primera visita se usa el primer idioma compatible del navegador o, si no hay ninguno, el inglés.

Los idiomas disponibles son español, inglés, alemán, francés, italiano, portugués, eslovaco y sueco.

### Qué cambia al elegir un idioma

- **Interfaz.** Cambian los menús y los mensajes. Los nombres de archivos, reglas y dispositivos se mantienen, igual que algunos mensajes técnicos de herramientas externas.
- **Procesados.** Las fichas de TMDB se muestran en el idioma elegido. Si falta la traducción, aparece el título original o los datos disponibles.
- **Nuevos trabajos.** Las fichas se guardan en el idioma del navegador que añade el trabajo. El modo automático usa el idioma con el que se activó.
- **Archivos existentes.** Las rutas, los NFO y las carátulas guardados no cambian.
- **Audio y subtítulos.** Dependen de cada regla, no del idioma de la interfaz.

## Actualizar HWEncoderX

Actualizar sustituye la aplicación y conserva la configuración, la cola, las cuentas y los vídeos. La actualización detiene el contenedor: pulsa antes **Pausar cola** y espera a que terminen los vídeos en curso. Después, **Reanudar cola** continúa con el resto. Para volver a una imagen anterior, hay que restaurar el backup de `/config` hecho antes de actualizar.

**Con ProxMenux**

1. En **OCI manager Apps (Technology Preview)**, abre **Gestionar aplicaciones OCI instaladas** y elige HWEncoderX.
2. Selecciona **Actualizar la imagen con la configuración guardada** y confirma.

ProxMenux crea un backup, sustituye el sistema del contenedor y comprueba que la aplicación arranca. Si falla, restaura la versión anterior. Las actualizaciones también aparecen en ProxMenux Monitor.

**Con Docker Compose**

Guarda una copia de `data/config` y ejecuta en el directorio del proyecto:

```bash
docker compose pull
docker compose up -d
```

<span id="actualizar-a-hwencoderx-40"></span>

### Desde la versión 3

La versión 4 es una aplicación distinta, con interfaz web y configuración propia. Se instala aparte, de modo que la versión 3 queda disponible para volver a ella.

1. Anota las carpetas que usa la versión 3 y guarda su archivo Compose u orden de arranque. Cuando termine el vídeo en curso, detén el contenedor.
2. Sigue [Preparar el servidor](#preparar-el-servidor) en un directorio nuevo. Usa los mismos originales y una carpeta de salida fuera de la entrada. Si la versión 3 guardaba los archivos `_HEVC` junto a los originales, muévelos fuera de la entrada para que no se procesen de nuevo.
3. Vuelve a crear las reglas en **Perfil de conversión** y configura Telegram en **Ajustes**. Prueba un vídeo antes de activar el **Modo automático**.

Para volver a la versión 3, detén el contenedor de la versión 4 y arranca el anterior. Para mantenerla, fija la imagen `macrimi/hwencoderx:3.0`.

### Desde una imagen anterior de la 4.0

Actualiza como en cualquier otra versión. Si la instalación usa la variable `HWENCODERX_TOKEN`, sustitúyela antes por `HWENCODERX_ADMIN_PASSWORD` con una contraseña de al menos 8 caracteres. Las cuentas de `/config/admins.json` se conservan.

## Diagnóstico

Los errores se consultan en **Actividad → Incidencias**. **Ver detalle** muestra el mensaje completo cuando es largo.

### Acceso y carpetas

| Mensaje o síntoma | Solución |
| --- | --- |
| Usuario o contraseña incorrectos | En la primera instalación, usa `admin` y la contraseña inicial. Si existen cuentas en `/config`, la contraseña inicial no tiene efecto. |
| Demasiados intentos. Espera antes de volver a probar | Espera entre 1 y 15 minutos, según los intentos. |
| La contraseña es correcta, pero vuelve a pedir el acceso | Con `HWENCODERX_SECURE_COOKIES=1` solo se puede entrar por HTTPS. |
| La carpeta de entrada no está disponible, o aparece vacía | Comprueba el montaje del NAS y los [permisos](#permisos-de-las-carpetas). Después, pulsa **Actualizar**. |
| Archivo reciente: espera al menos 30 segundos desde la última escritura | El archivo se está copiando. Espera a que termine. |
| No se pudo analizar | Comprueba que el archivo se reproduce y que la aplicación puede leerlo. El análisis se repite cuando el archivo cambia o cuando ha pasado una hora desde el fallo. Entonces, pulsa **Actualizar** en **Archivos**. |

### Cola en espera

| Mensaje | Solución |
| --- | --- |
| La carpeta de entrada está vacía o no está disponible | Comprueba el montaje del NAS y los [permisos](#permisos-de-las-carpetas). La cola continúa sola cuando la carpeta vuelve a mostrar los originales. |
| La carpeta de salida no está disponible | Comprueba el montaje de la salida. La cola continúa sola cuando la carpeta responde. |
| No hay espacio suficiente en la carpeta de salida | Libera [espacio](#espacio-libre). El mensaje indica cuánto se necesita. |
| No hay espacio libre suficiente para el análisis perceptual | Libera espacio en el disco del contenedor o amplíalo. |
| Todas las GPU están reservadas, o las compatibles con el trabajo están reservadas | Enciende el interruptor de una tarjeta en **Aceleración GPU**. Para usar otra, cambia **GPU de procesamiento** en la regla y [vuelve a poner el vídeo en cola](#reglas-de-conversión). |
| No se detectan las GPU elegidas para el trabajo | La tarjeta que indica la regla no está en el contenedor. [Asígnala](#añadir-o-quitar-tarjetas), o elige otra en la regla y [vuelve a poner el vídeo en cola](#reglas-de-conversión). |
| La GPU no responde. Se comprueba cada pocos minutos | Si no se recupera, revisa el controlador en el servidor y reinicia el contenedor. |
| La GPU no tiene memoria libre suficiente para el trabajo | Otra aplicación ocupa la memoria de la tarjeta. El trabajo empieza cuando se libera. |

### Conversiones con error

| Mensaje | Solución |
| --- | --- |
| Se necesita una GPU compatible para procesar vídeos | Comprueba que el contenedor recibe la tarjeta y usa **Comprobar GPU**. |
| Ninguna GPU supera la ruta completa de vídeo | La tarjeta no admite esa combinación de formato, filtros y códec. Prueba con otro códec de salida o sin filtros. |
| Ninguna pista de audio coincide con los idiomas seleccionados | Añade en la regla uno de los idiomas del archivo. |
| MKV no admite los subtítulos de la pista… | Excluye ese idioma de subtítulos en la regla. |
| MP4: la pista de audio… no está habilitada | Elige **MKV** como contenedor. |
| El original ha cambiado desde que se añadió a la cola | Vuelve a añadir el archivo cuando deje de cambiar. |
| El vídeo de salida está incompleto | Comprueba que el original se reproduce hasta el final y reintenta. |
| La salida ya existe. No se sobrescribirá | Hay otro archivo con ese nombre en la salida. Muévelo o cámbiale el nombre. |
| El trabajo necesita … libres y la carpeta de salida tiene … en total | Usa un disco mayor para `/output`. |
| Conservar HDR requiere HEVC/H.265, 10 bits o MKV | Ajusta el formato de salida según [HDR y Dolby Vision](#hdr-y-dolby-vision). |
| La imagen está cifrada | Usa una ISO sin cifrar. |
| Algún título seleccionado usa un códec desactivado para ISO | Marca ese códec de entrada en la regla que acepta ISO. |
| Interrumpido al reiniciar; puedes reintentar | Usa **Reintentar fallidos**. |

### Catálogo

| Síntoma | Solución |
| --- | --- |
| Una película sigue pendiente de identificación | Confirma el título y el año en **Procesados**. En una serie, también la temporada y el episodio. |
| La ficha aparece en otro idioma | Espera a que se cargue la traducción. TMDB puede no tenerla. |

## Más información

- [Modo perceptual](modo-perceptual.md): distancia, límites y mediciones.
- [Validación de GPU](validacion-perfiles-gpu.md): resultados con tres tarjetas.
- [Referencia técnica](https://github.com/MacRimi/HWEncoderX/blob/main/TECHNICAL.md) (en inglés): variables, despliegue y desarrollo.
