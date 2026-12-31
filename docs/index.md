<div class="intro" markdown="1">

<div class="intro-feature" markdown="1">

HWEncoderX convierte y recomprime vídeos con la GPU del servidor. El modo perceptual usa VMAF para comparar escenas del original con sus versiones comprimidas y busca el mayor ahorro que respeta los límites de calidad para la pantalla y la distancia de visionado.

[Modo perceptual](modo-perceptual.md){ .md-button .md-button--primary }

</div>

<div class="intro-links" markdown="1">

- [Preparar el servidor](guia-hwencoderx.md#preparar-el-servidor)
- [Procesar el primer vídeo](guia-hwencoderx.md#primer-trabajo)
- [Actualizar HWEncoderX](guia-hwencoderx.md#actualizar-hwencoderx)

</div>

</div>

## ¿Qué quieres hacer?

<div class="grid cards" markdown="1">

-   **[Convertir H.264 a H.265](guia-hwencoderx.md#ejemplos-de-reglas)**

    Elegir el códec de salida, conservar la resolución original y seleccionar las pistas de audio y subtítulos.

-   **[Trabajar con varias GPU](guia-hwencoderx.md#varias-gpu-a-la-vez)**

    Convertir un vídeo en cada tarjeta, reservar una para otra aplicación y elegir cuáles usa cada regla.

-   **[Controlar la cola](guia-hwencoderx.md#cola-de-trabajos)**

    Escanear la carpeta, pausar, cancelar lo que está en espera y reintentar los fallos.

-   **[Calcular la distancia y los límites de calidad](modo-perceptual.md)**

    Indicar las pulgadas del televisor y la distancia desde el sofá para ver qué modelo VMAF se aplica.

-   **[Procesar una ISO de Blu-ray o UHD](guia-hwencoderx.md#imágenes-iso)**

    Elegir los títulos de un disco sin cifrar e identificar los capítulos de una serie.

-   **[Identificar películas y episodios](guia-hwencoderx.md#catálogo-y-metadatos)**

    Consultar TMDB, revisar las coincidencias y guardar las fichas y carátulas junto al vídeo.

</div>

## Consultas frecuentes

- [Dar permisos a las carpetas](guia-hwencoderx.md#permisos-de-las-carpetas)
- [Saber por qué se omite un vídeo](guia-hwencoderx.md#vídeos-omitidos)
- [Comparar el original y el resultado](guia-hwencoderx.md#comparador)
- [Recibir avisos de Telegram](guia-hwencoderx.md#telegram)
- [Cambiar el idioma de la interfaz y las fichas](guia-hwencoderx.md#idiomas)
- [Resolver incidencias](guia-hwencoderx.md#diagnóstico)

## Resultados de las pruebas

El [informe de validación](validacion-perfiles-gpu.md) recoge los resultados de películas completas y fragmentos en tres GPU: una NVIDIA Quadro P1000, una Intel Alder Lake-P GT1 (UHD Graphics) y una AMD Rembrandt Radeon 680M.
