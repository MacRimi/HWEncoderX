# Validación de perfiles de GPU de HWEncoderX

El banco de pruebas utilizó tres GPU en dos equipos. En el equipo principal se probaron la NVIDIA Quadro P1000 con NVENC y la Intel Alder Lake-P GT1 (UHD Graphics) con Quick Sync. En el segundo se probó la AMD Rembrandt Radeon 680M con VAAPI.

## 1. Resumen ejecutivo

Se realizaron siete recompresiones completas de tres vídeos 4K HEVC de 10 bits en modo Automático · Estándar. También se compararon 36 combinaciones de GPU y modo en fragmentos de tres fuentes UHD, además de 12 combinaciones en un fragmento AVC HD. Se conservaron resolución, frecuencia de fotogramas, rango dinámico, audio y subtítulos. Las siete salidas pasaron las comprobaciones de integridad, incluida la conservación HDR10 y Dolby Vision 8.1 cuando correspondía, y la evaluación objetiva en seis posiciones por película (42 mediciones de resultado).

- El vídeo de prueba 1 confirma una reducción importante con pérdidas bajas. NVIDIA ahorra un 65,19 % del archivo e Intel un 69,47 %. En la revisión visual de ambas versiones se percibió una calidad idéntica.
- En el vídeo de prueba 2, NVIDIA consigue un 47,17 % de reducción e Intel un 41,69 %. Intel presenta menor pérdida media máxima en las seis escenas (6,11 frente a 7,76).
- El vídeo de prueba 3 es la fuente más exigente. NVIDIA reduce un 30,29 %, Intel un 20,01 % y AMD un 12,86 %. Intel y AMD se sitúan en una pérdida media máxima similar, 7,39 y 7,42 puntos, respectivamente. NVIDIA alcanza 8,49.
- Los perfiles Estándar de UHD SDR presentan resultados coherentes. Los valores HDR10 y Dolby Vision requieren una decisión sobre el equilibrio entre la reducción y la conservación del detalle, especialmente NVIDIA en escenas exigentes.
- La validación ha detectado y corregido un defecto de precisión en la comprobación de sincronización de audio. Los datos originales copiables son íntegros.

Los resultados prueban el comportamiento de estas GPU, controladores, fuentes y configuraciones. La sección 9 detalla los ajustes de la revisión 27. Las mediciones de películas completas corresponden a los perfiles indicados en cada ensayo.

## 2. Alcance y metodología

### Hardware y entorno

| GPU | Motor de codificación | Controlador registrado | Entorno de prueba |
| --- | --- | --- | --- |
| NVIDIA Quadro P1000 (Pascal) | NVENC HEVC P6 | nvidia 580.173.02 | LXC, origen y destino en NAS |
| Intel Alder Lake-P GT1 (UHD Graphics) | Quick Sync HEVC (QSV) | i915 | LXC, origen y destino en NAS |
| AMD Rembrandt Radeon 680M | VAAPI HEVC | amdgpu | LXC, origen y destino en almacenamiento local |

FFmpeg Jellyfin 7.1.4 junto con MKVToolNix, dovi_tool y hdr10plus_tool para reconstrucción y verificación HDR. En la instantánea de capacidades de AMD se comprobó HEVC de 8 y 10 bits con QP y VBR de hardware. La ruta QVBR limitada queda fuera de las capacidades verificadas. En Intel se comprobó la ruta de VBR adaptativo HEVC 10 bits. El controlador de Intel y AMD se identificó por el módulo del núcleo. La instantánea aporta el nombre del módulo como identificación del controlador.

El perfil 24 se utilizó en las seis películas NVIDIA/Intel y el perfil 26 diagnóstico en AMD. Los cambios de calibración de AMD son específicos de Rembrandt / Radeon 680M. Las pruebas se ejecutaron en colas y carpetas aisladas del historial habitual. Los originales se montaron en solo lectura.

### Fuentes y configuraciones

| Fuente | Formato | Tamaño (GiB) | Resolución | Rango | Duración de contenedor | Bitrate original de vídeo | Pistas audio/subtítulos | Fragmento solicitado |
| --- | --- | ---: | --- | --- | ---: | ---: | ---: | --- |
| Vídeo de prueba 1 | MKV · HEVC | 91,57 | 3840 × 2160 · 10 bits | SDR | 02:06:50 | 92,13 Mbps | 8 / 3 | 00:31:42 · 15 s |
| Vídeo de prueba 2 | MKV · HEVC | 91,46 | 3840 × 2160 · 10 bits | HDR10 | 02:56:47 | 64,20 Mbps | 5 / 7 | 00:44:11 · 15 s |
| Vídeo de prueba 3 | MKV · HEVC | 58,43 | 3840 × 2160 · 10 bits | Dolby Vision 8.1 | 01:30:01 | 87,46 Mbps | 3 / 8 | 00:22:30 · 15 s |
| Vídeo de prueba 4 | MKV · AVC | 3,59 | 1920 × 1080 · 8 bits | SDR | 01:04:03 | 7,82 Mbps | 2 / 3 | 00:22:31 · 15 s |
| Vídeo de prueba 5 | MKV · AVC | 3,40 | 1920 × 960 · 8 bits | SDR | 00:47:50 | 8,89 Mbps | 2 / 3 | 00:11:57 · 15 s |

Los vídeos de prueba 1, 2 y 3 son fuentes UHD de alto bitrate que se recomprimieron de HEVC a HEVC. Los vídeos 4 y 5 se usaron para evaluar la conversión de AVC a HEVC. Se mantuvo MKV, resolución original y 10 bits, sin filtros de imagen ni reducción de resolución, sin límite de compresión, sin modo perceptual y con todas las pistas. Las muestras fueron el mismo fragmento de vídeo en cada motor, sin audio ni subtítulos. Al ajustar a fotogramas clave, las tres muestras contienen respectivamente 372, 384 y 408 fotogramas (15,515, 16,058 y 17,141 s).

### Evaluación de la calidad

1. Los fragmentos se copian conservando el vídeo original. Cada GPU procesa el mismo bloque con el modo elegido y se verifican geometría, número de fotogramas y rango dinámico. En HDR se reintegran y comprueban los metadatos.
2. Se decodifican original y resultado secuencialmente y se comparan los mismos fotogramas. Se usa una referencia original contra sí misma y otra medición original contra resultado. Así se mide pérdida relativa, con los modelos VMAF SDR/HDR del proyecto para una pantalla 4K a distancia habitual (`3d0h`).
3. En las películas completas se extraen 24 fotogramas alineados en seis posiciones temporales, al 10, 25, 40, 55, 70 y 85 % de la duración. El comparador usa el mismo decodificador para referencia y resultado en cada evaluación (QSV en el equipo principal y VAAPI en AMD). La comparación entre equipos puede incluir pequeñas diferencias de decodificación. La comparación HDR mide las imágenes de la capa base compatible y verifica por separado la integridad de los metadatos dinámicos.
4. Por fotograma se calcula `max(0, VMAF_referencia - VMAF_resultado)`. Se registra la media de esas pérdidas y su percentil 95 (P95). Para comparar películas se usa la peor media y el peor P95 de las seis posiciones. Una pérdida menor indica mayor fidelidad bajo el modelo. El alcance de la medición se limita a las escenas analizadas.
5. Se comprueba el SHA256 de paquetes de todas las pistas copiadas, sus cantidades y la secuencia temporal en HDR. En SDR se verifica el hash por pista con FFmpeg streamhash. Se conservan idiomas, flags, profundidad, resolución y señalización del rango dinámico.

Los objetivos de calidad son criterios internos de HWEncoderX. En UHD SDR Estándar se usa como referencia una pérdida media de 4,5 y P95 de 7. En UHD HDR/DV Estándar se usan 6 y 9. Los objetivos del modo perceptual a distancia habitual son 6/9 para SDR y 7,5/11 para HDR. Los modos automáticos emplean valores calibrados y estos criterios orientan la revisión. El perceptual mide la fuente y elige su ajuste en función de las escenas. En H.264→HEVC se usan referencias independientes.

## 3. Resultados de películas completas

### Tamaño y bitrate

| Vídeo | GPU | Ajuste Estándar | Original (GiB) | Salida (GiB) | Ahorro total | Ahorro vídeo | Vídeo original → salida (Mbps) |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| Vídeo de prueba 1 | NVIDIA P1000 | CQ 23 | 91,57 | 31,88 | 65,19 % | 73,21 % | 92,13 → 24,68 |
| Vídeo de prueba 1 | Intel QSV | VBR 20,27 Mbps | 91,57 | 27,95 | 69,47 % | 78,02 % | 92,13 → 20,25 |
| Vídeo de prueba 2 | NVIDIA P1000 | CQ 22 | 91,46 | 48,31 | 47,17 % | 55,75 % | 64,20 → 28,41 |
| Vídeo de prueba 2 | Intel QSV | VBR 32,74 Mbps | 91,46 | 53,33 | 41,69 % | 49,26 % | 64,20 → 32,57 |
| Vídeo de prueba 3 | NVIDIA P1000 | CQ 20 | 58,43 | 40,73 | 30,29 % | 32,18 % | 87,46 → 59,31 |
| Vídeo de prueba 3 | Intel QSV | VBR 69,97 Mbps | 58,43 | 46,74 | 20,01 % | 21,27 % | 87,46 → 68,86 |
| Vídeo de prueba 3 | AMD 680M | VBR 76,96 Mbps | 58,43 | 50,92 | 12,86 % | 13,67 % | 87,46 → 75,50 |

GiB equivale a 2³⁰ bytes y Mbps a 10⁶ bits/s. El ahorro total incluye audio, subtítulos y contenedor. El ahorro de vídeo se calcula sobre los paquetes de vídeo. Todas las pistas de audio y subtítulos se han copiado con sus datos íntegros, por lo que su contenido no aporta ahorro. El vídeo de prueba 1 conserva aproximadamente 10,00 GiB de audio/subs, Vídeo de prueba 2 14,09 GiB y el vídeo de prueba 3 3,49 GiB.

### Calidad, integridad y rendimiento

| Vídeo | GPU | Media de 6 escenas | Peor media | Peor P95 | Escenas | Pistas (audio / subs) | HDR verificado | Tiempo total (min) | Velocidad codificación |
| --- | --- | ---: | ---: | ---: | ---: | --- | --- | ---: | ---: |
| Vídeo de prueba 1 | NVIDIA P1000 | 2,46 | 2,81 | 2,98 | 6/6 | 8 / 3 · íntegro | SDR | 64,8 | 2,52× |
| Vídeo de prueba 1 | Intel QSV | 2,52 | 2,85 | 3,64 | 6/6 | 8 / 3 · íntegro | SDR | 93,3 | 1,63× |
| Vídeo de prueba 2 | NVIDIA P1000 | 4,98 | 7,76 | 9,00 | 6/6 | 5 / 7 · íntegro | Sí · HDR10 | 142,2 | 2,25× |
| Vídeo de prueba 2 | Intel QSV | 3,66 | 6,11 | 8,53 | 6/6 | 5 / 7 · íntegro | Sí · HDR10 | 260,8 | 1,14× |
| Vídeo de prueba 3 | NVIDIA P1000 | 6,50 | 8,49 | 8,76 | 6/6 | 3 / 8 · íntegro | Sí · Dolby Vision | 200,8 | 2,08× |
| Vídeo de prueba 3 | Intel QSV | 5,25 | 7,39 | 9,28 | 6/6 | 3 / 8 · íntegro | Sí · Dolby Vision | 181,5 | 1,22× |
| Vídeo de prueba 3 | AMD 680M | 5,73 | 7,42 | 7,73 | 6/6 | 3 / 8 · íntegro | Sí · Dolby Vision | 67,2 | 2,29× |

Los tiempos de la cola incluyen análisis inicial, codificación, restauración HDR y verificación. La velocidad se obtuvo del último estado de codificación. Los tiempos NVIDIA/Intel incluyen E/S sobre el NAS y trabajo simultáneo de varias GPU. AMD codificó en disco local. La copia inicial del vídeo de prueba 3 al equipo AMD tardó 89 min (enlace de 100 Mbps). Las transferencias y las verificaciones adicionales de recuperación se contabilizaron aparte. Por eso los tiempos totales de la tabla son del flujo de trabajo y no permiten aislar de manera fiable el rendimiento del motor. Para el rendimiento de cada fase se dispone del registro periódico, cuyo reloj difiere entre entornos. La duración total registrada en la cola y la velocidad de codificación ofrecen las medidas más fiables.

### Pérdida por escena en cada película

Cada celda muestra pérdida media / P95 para los mismos instantes de vídeo.

#### Vídeo de prueba 1

| Posición | Tiempo (s) | NVIDIA P1000 | Intel QSV |
| --- | ---: | ---: | ---: |
| 10 % | 761,010 | 2,32 / 2,61 | 2,33 / 2,77 |
| 25 % | 1902,484 | 1,99 / 2,59 | 1,94 / 3,08 |
| 40 % | 3043,958 | 2,74 / 2,98 | 2,85 / 3,54 |
| 55 % | 4185,431 | 2,50 / 2,73 | 2,81 / 3,62 |
| 70 % | 5326,905 | 2,38 / 2,49 | 2,33 / 2,96 |
| 85 % | 6468,379 | 2,81 / 2,92 | 2,85 / 3,64 |

#### Vídeo de prueba 2

| Posición | Tiempo (s) | NVIDIA P1000 | Intel QSV |
| --- | ---: | ---: | ---: |
| 10 % | 1060,726 | 5,33 / 7,64 | 4,23 / 8,53 |
| 25 % | 2651,774 | 1,76 / 3,68 | 1,05 / 3,28 |
| 40 % | 4242,780 | 4,77 / 5,28 | 2,96 / 3,99 |
| 55 % | 5833,828 | 5,01 / 6,86 | 3,63 / 4,64 |
| 70 % | 7424,876 | 7,76 / 9,00 | 6,11 / 6,75 |
| 85 % | 9015,924 | 5,23 / 5,60 | 3,97 / 4,79 |

#### Vídeo de prueba 3

| Posición | Tiempo (s) | NVIDIA P1000 | Intel QSV | AMD 680M |
| --- | ---: | ---: | ---: | ---: |
| 10 % | 540,165 | 8,49 / 8,76 | 7,39 / 9,28 | 7,42 / 7,73 |
| 25 % | 1350,391 | 6,69 / 6,82 | 5,39 / 6,91 | 6,15 / 6,95 |
| 40 % | 2160,575 | 6,61 / 7,09 | 5,41 / 6,89 | 5,59 / 5,76 |
| 55 % | 2970,801 | 6,25 / 6,77 | 5,21 / 6,36 | 5,97 / 6,45 |
| 70 % | 3781,027 | 5,57 / 7,37 | 4,30 / 6,31 | 4,72 / 6,04 |
| 85 % | 4591,212 | 5,42 / 8,12 | 3,81 / 8,29 | 4,55 / 7,67 |

## 4. Comparación de modos en fragmentos HEVC UHD

Los valores CQ (NVIDIA), ICQ (Intel) y QP (AMD) son escalas específicas de cada motor. VBR es el bitrate variable objetivo, en Mbps, calculado a partir del bitrate del vídeo original completo. Las cifras de ahorro de esta sección se refieren a los fragmentos de vídeo. Se utilizan las mediciones alineadas más recientes disponibles para cada ajuste, incluidas las pruebas anteriores a la revisión final de los perfiles. En Dolby Vision de NVIDIA se agrupan los resultados de CQ 18/20/22 por su valor probado, que corresponde a la asignación de calidad/estándar/compresión de la revisión 24.

### Vídeo de prueba 1 · 4K SDR

| GPU | Modo | Ajuste probado | Ahorro de vídeo | Pérdida máxima media | P95 | Objetivo perceptual |
| --- | --- | --- | ---: | ---: | ---: | --- |
| NVIDIA NVENC | Calidad | CQ 20 | 60,22 % | 1,99 | 2,16 | — |
| NVIDIA NVENC | Estándar | CQ 23 | 73,98 % | 2,48 | 2,67 | — |
| NVIDIA NVENC | Compresión | CQ 26 | 84,11 % | 3,18 | 3,44 | — |
| NVIDIA NVENC | Perceptual | CQ 32 | 94,67 % | 5,95 | 6,33 | Cumplido |
| Intel QSV | Calidad | VBR 30,40 Mbps | 67,74 % | 1,84 | 2,45 | — |
| Intel QSV | Estándar | VBR 20,27 Mbps | 78,48 % | 2,32 | 2,74 | — |
| Intel QSV | Compresión | VBR 16,58 Mbps | 82,21 % | 2,58 | 3,04 | — |
| Intel QSV | Perceptual | ICQ 18 | 93,30 % | 5,47 | 6,69 | Cumplido |
| AMD VAAPI | Calidad | QP 15 | 71,52 % | 2,51 | 2,57 | — |
| AMD VAAPI | Estándar | QP 18 | 85,72 % | 3,38 | 3,50 | — |
| AMD VAAPI | Compresión | QP 22 | 90,57 % | 4,39 | 4,64 | — |
| AMD VAAPI | Perceptual | QP 25 | 94,01 % | 5,67 | 6,01 | Cumplido |

### Vídeo de prueba 2 · 4K HDR10

| GPU | Modo | Ajuste probado | Ahorro de vídeo | Pérdida máxima media | P95 | Objetivo perceptual |
| --- | --- | --- | ---: | ---: | ---: | --- |
| NVIDIA NVENC | Calidad | CQ 18 | 19,90 % | 0,61 | 2,46 | — |
| NVIDIA NVENC | Estándar | CQ 22 | 51,10 % | 2,03 | 5,04 | — |
| NVIDIA NVENC | Compresión | CQ 24 | 62,93 % | 3,51 | 7,86 | — |
| NVIDIA NVENC | Perceptual | CQ 25 | 67,23 % | 4,36 | 9,48 | Cumplido |
| Intel QSV | Calidad | VBR 43,65 Mbps | 38,82 % | 1,02 | 3,49 | — |
| Intel QSV | Estándar | VBR 32,74 Mbps | 54,18 % | 1,75 | 5,65 | — |
| Intel QSV | Compresión | VBR 25,68 Mbps | 64,04 % | 3,16 | 8,89 | — |
| Intel QSV | Perceptual | ICQ 11 | 71,86 % | 4,92 | 9,85 | Cumplido |
| AMD VAAPI | Calidad | QP 14 | 51,67 % | 2,29 | 5,87 | — |
| AMD VAAPI | Estándar | QP 16 | 60,33 % | 3,67 | 6,67 | — |
| AMD VAAPI | Compresión | QP 18 | 72,19 % | 5,74 | 9,68 | — |
| AMD VAAPI | Perceptual | QP 19 | 74,81 % | 6,49 | 9,99 | Cumplido |

### Vídeo de prueba 3 · 4K DV 8.1

| GPU | Modo | Ajuste probado | Ahorro de vídeo | Pérdida máxima media | P95 | Objetivo perceptual |
| --- | --- | --- | ---: | ---: | ---: | --- |
| NVIDIA NVENC | Calidad | CQ 18 | 1,75 % | 6,66 | 7,19 | — |
| NVIDIA NVENC | Estándar | CQ 20 | 29,19 % | 8,34 | 8,84 | — |
| NVIDIA NVENC | Compresión | CQ 22 | 44,57 % | 9,27 | 9,90 | — |
| NVIDIA NVENC | Perceptual | CQ 19 | 14,44 % | 7,34 | 8,05 | Cumplido |
| Intel QSV | Calidad | VBR 79,59 Mbps | 9,68 % | 6,02 | 8,55 | — |
| Intel QSV | Estándar | VBR 69,97 Mbps | 19,91 % | 6,76 | 9,65 | — |
| Intel QSV | Compresión | VBR 64,72 Mbps | 26,06 % | 7,07 | 9,69 | — |
| Intel QSV | Perceptual | VBR 64,72 Mbps | 26,06 % | 7,07 | 9,69 | Cumplido |
| AMD VAAPI | Calidad | VBR 83,96 Mbps | 6,96 % | 7,35 | 8,24 | — |
| AMD VAAPI | Estándar | VBR 76,96 Mbps | 12,04 % | 7,46 | 8,21 | — |
| AMD VAAPI | Compresión | VBR 64,72 Mbps | 24,41 % | 8,60 | 9,44 | — |
| AMD VAAPI | Perceptual | VBR 79,22 Mbps | 10,04 % | 7,40 | 7,95 | Cumplido |

### Lectura de la calibración

- En el vídeo de prueba 1 se observa un margen grande de reducción. Los tres modos mantienen el orden esperado de ahorro y pérdida. Para NVENC y QSV, el Estándar de la película completa queda cerca del resultado del fragmento en ahorro de vídeo. Los tres motores han alcanzado su objetivo perceptual en la muestra con ahorro superior al 93 %. Estos resultados de muestra no equivalen a una predicción de ahorro de una película entera.
- En el vídeo de prueba 2, los perfiles Estándar de los tres motores cumplen el criterio perceptual de la muestra. La escena más exigente del análisis completo cambia el resultado en NVIDIA. Los 36 ensayos diferencian entre contenido SDR y HDR y justifican un perfil distinto por señal y GPU.
- En el vídeo de prueba 3, NVENC CQ 18 solo consigue un 1,75 % de ahorro de vídeo en la muestra. CQ 20 aporta 29,19 % con mayor pérdida. QSV con ICQ 3 generaba un archivo un 90,28 % mayor en el primer intento, mientras ICQ 6 lo aumentaba un 25,27 %. El modo perceptual QSV anterior seleccionaba ICQ 8, con un ahorro de 0,21 % y pérdida máxima de 7,18. La búsqueda VBR de la revisión 24 logra 26,06 % con 7,07 puntos y P95 9,69. Este comportamiento justifica el control VBR adaptativo en Quick Sync para UHD de alta densidad.
- En Radeon, QP dio mejores resultados que trasladar los bitrates de Intel para SDR/HDR10. En Dolby Vision se comprobó que QP 14 aumentaba el tamaño un 17,75 %. La ruta VBR calibrada evita ese crecimiento en la muestra. Su modo perceptual alcanza 10,04 % de ahorro con pérdida máxima 7,40. El nuevo ajuste de AMD mantiene QP para SDR y HDR10 y usa VBR en Dolby Vision denso cuando está disponible.

### Parámetros implementados para las fuentes densas probadas

| GPU / señal | Calidad | Estándar | Compresión |
| --- | ---: | ---: | ---: |
| NVIDIA SDR | CQ 20 | CQ 23 | CQ 26 |
| NVIDIA HDR10 | CQ 18 | CQ 22 | CQ 24 |
| NVIDIA Dolby Vision | CQ 18 | CQ 20 | CQ 22 |
| Intel SDR | VBR 33 % | VBR 22 % | VBR 18 % |
| Intel HDR10 | VBR 68 % | VBR 51 % | VBR 40 % |
| Intel Dolby Vision | VBR 91 % | VBR 80 % | VBR 74 % |
| AMD SDR | QP 15 | QP 18 | QP 22 |
| AMD HDR10 | QP 14 | QP 16 | QP 18 |
| AMD Dolby Vision | VBR 96 % | VBR 88 % | VBR 74 % |

Los porcentajes VBR son fracciones de bitrate objetivo de vídeo del archivo fuente. El código aplica umbrales de densidad de bits por píxel y fotograma y ajusta la tasa según el contenido de entrada. Cuando la ruta de hardware medida no está disponible, utiliza la ruta admitida por la GPU. Las tablas recogen los parámetros de las fuentes de alta densidad probadas y el código adapta el ajuste a la clase de origen y motor. NVENC emplea CQ con un límite de pico relacionado con el bitrate de vídeo original. El perfil perceptual tiene búsqueda independiente y elige el ajuste por archivo, incluida la búsqueda VBR con paso más fino para Dolby Vision en Radeon.

## 5. Conversión AVC HD a HEVC

| GPU | Modo | Valor | Ahorro de vídeo | Pérdida máxima media | P95 | Objetivo perceptual |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| NVIDIA P1000 | Calidad | CQ 25 | 12,42 % | 7,81 | 8,04 | — |
| NVIDIA P1000 | Estándar | CQ 26 | 23,29 % | 8,27 | 8,91 | — |
| NVIDIA P1000 | Compresión | CQ 29 | 54,91 % | 10,40 | 10,71 | — |
| NVIDIA P1000 | Perceptual | CQ 25 | 12,42 % | 7,81 | 8,04 | No cumplido |
| Intel QSV | Calidad | ICQ 13 | 36,95 % | 8,68 | 10,12 | — |
| Intel QSV | Estándar | ICQ 14 | 48,76 % | 9,27 | 10,43 | — |
| Intel QSV | Compresión | ICQ 16 | 63,95 % | 10,76 | 12,13 | — |
| Intel QSV | Perceptual | ICQ 11 | 8,55 % | 7,53 | 9,52 | No cumplido |
| AMD 680M | Calidad | QP 17 | 4,64 % | 7,22 | 7,82 | — |
| AMD 680M | Estándar | QP 18 | 51,72 % | 8,97 | 9,41 | — |
| AMD 680M | Compresión | QP 20 | 61,01 % | 9,84 | 10,34 | — |
| AMD 680M | Perceptual | QP 17 | 4,64 % | 7,22 | 7,82 | No cumplido |

Para el vídeo de prueba 4 se solicitó un fragmento de 15 segundos a partir de 00:22:31. El bloque exacto tiene 432 fotogramas, 18,018 s, 12.133.049 bytes de vídeo y bitrate de vídeo original completo de 7,82 Mbps. Se trata de un caso distinto de recompresión UHD, con una fuente previamente comprimida y un margen de reducción variable.

La última comprobación aislada de los tres modos y el perceptual en P1000 e Intel se realizó con la revisión 24 y la misma referencia que AMD. Los parámetros Estándar CQ 26, ICQ 14 y QP 18 ahorran 23,29 %, 48,76 % y 51,72 %, respectivamente, con pérdidas máximas de 8,27, 9,27 y 8,97. En este fragmento difícil, ninguno de los tres motores cumple simultáneamente el objetivo perceptual HD (3,5/7) y el ahorro. Las filas perceptuales muestran el candidato de prueba disponible y el objetivo incumplido. En otro fragmento del vídeo de prueba 5 se comprobó ICQ 14 con ahorro del 30,69 % y pérdida 3,21 / P95 4,30, dentro del objetivo. Conviene conservar la separación entre conversiones AVC→HEVC y recompresión HEVC y comprobar visualmente más escenas antes de cambiar de nuevo los valores automáticos.

Las pruebas iniciales de Priorizar calidad con CQ 19 e ICQ 7 producían incrementos del 94,52 % y 54,39 % respectivamente. La revisión de valores evita usar dichos ajustes como valores de calidad predeterminados en esta clase. En Radeon, Priorizar compresión pasó de QP 22 (68,14 % de ahorro, pérdida 11,00) a QP 20 (61,01 % de ahorro, pérdida 9,84) tras comprobar QP intermedios.

## 6. Corrección de la comprobación de audio HDR

Durante la verificación del vídeo de prueba 2 y el vídeo de prueba 3, algunas recompresiones se rechazaron porque el comparador temporal realizaba restas con números de coma flotante. MKVToolNix puede redistribuir marcas temporales de ciertos paquetes DTS hasta 3 ms. El valor real de 3 ms a lo largo de una película de varias horas podía representarse como 3,000000000156 ms y activar incorrectamente la condición `> 0.003`.

El diagnóstico completo del vídeo de prueba 2 con NVIDIA comprobó las cinco pistas de audio y siete pistas de subtítulos. Encontró 486 falsos rechazos en paquetes DTS, diferencias máximas exactas de 3.000 µs, mismo número de paquetes y hashes coincidentes en todas las pistas. Vídeo de prueba 3 AMD confirmó ocho falsos rechazos en DTS con la misma diferencia exacta. El vídeo de prueba 2 Intel y el vídeo de prueba 3 Intel se recuperaron tras repetir la verificación íntegra.

Se introdujo `hdr.timeline_matches` para comparar marcas temporales expresadas como enteros en microsegundos, a la precisión de ffprobe, conservando el umbral original de 3 ms en la restauración HDR y de 2 ms donde antes correspondía. Se reutiliza en la verificación de copia, recompresión HDR y muestras. Se añadió una prueba de regresión en el límite exacto y fuera de él. Las comprobaciones de hashes, cantidad de paquetes y metadatos HDR permanecen activas. La recuperación de las salidas existentes solo publicó archivos después de validar todas las pistas, metadatos y tiempos.

El primer intento completo de AMD se repitió porque la salida temporal había sido limpiada al producirse el fallo. Las siguientes pruebas incluyeron retención temporal aislada y verificación explícita, permitiendo recuperar las películas ya codificadas. El segundo intento AMD y las recuperaciones de Intel/NVIDIA validaron la solución con archivos completos.

## 7. Conclusiones de calibración y revisión propuesta

### Mantener

- Para la recompresión de HEVC UHD SDR de alta tasa, conservar los valores actuales de NVENC y QSV. Las películas completas muestran pérdidas máximas de solo 2,81 y 2,85 puntos, con ahorro de vídeo del 73,21 y 78,02 %. El usuario ha comprobado visualmente ambas. Los perfiles AMD SDR muestran un comportamiento ordenado y satisfactorio en fragmentos. Una prueba de película completa AMD SDR ampliaría la cobertura.
- Mantener la separación por motor y rango dinámico, la conservación de geometría, bit depth y pistas y los controles de VBR específico de Quick Sync y Radeon Dolby Vision. Conservar QP de AMD para SDR/HDR10 en los equipos Rembrandt probados.
- Incorporar la corrección de precisión temporal a la revisión 26 después de la revisión conjunta.

### Ajustes que merece la pena revisar antes de cerrar

| Fuente / GPU | Observación de película completa | Prueba de ajuste propuesta |
| --- | --- | --- |
| Vídeo de prueba 2 · NVENC | 47,17 % de ahorro, peor media 7,76 / P95 9,00. Supera la referencia Estándar HDR de 6/9 en la media. | Comparar CQ 21 y 20 frente a CQ 22 en el instante 7424,876 s (70 %) y una segunda escena difícil. Mantener el valor que reduzca la pérdida con ahorro suficiente. |
| Vídeo de prueba 2 · QSV | 41,69 %, 6,11 / 8,53. Está muy próximo a la referencia Estándar HDR. | Mantener VBR 51 % como punto de partida y medir 53–55 % si se pretende recuperar el margen de 0,11 puntos en la escena del 70 %. |
| Vídeo de prueba 3 · NVENC | 30,29 %, 8,49 / 8,76. Es la mayor reducción en DV, con la mayor pérdida media de los tres motores. | Probar CQ 19 frente a 20 en 540,165 s (10 %). La muestra perceptual anterior eligió CQ 19 y cumplió 7,5/11, aunque con menos ahorro. |
| Vídeo de prueba 3 · QSV | 20,01 %, 7,39 / 9,28. Cumple el objetivo perceptual 4K habitual, con margen reducido. | Comparar VBR 88 % frente a 80 % y, si conviene, 91 %. Conservar el ajuste que cumpla el objetivo de fidelidad elegido. |
| Vídeo de prueba 3 · Radeon | 12,86 %, 7,42 / 7,73. Conserva metadatos y pistas, pero elevar el bitrate del 88 al 96 % apenas mejora la muestra. | Mantener 88 % como referencia de equilibrio y revisar el perceptual por escena. Probar la zona intermedia y verificar si el aumento de bitrate mejora realmente el detalle. |

Estos ajustes son candidatos para la siguiente revisión conjunta. Si se busca mantener un equilibrio práctico de compresión y calidad en los tres modos automáticos, puede aceptarse la variación de escena que se ha visto en las pruebas. Si se busca cumplir estrictamente la referencia de pérdida Estándar, la evaluación indica qué perfiles HDR revisar. El modo perceptual aporta una opción por archivo cuando se desea medir la relación calidad/ahorro, especialmente en Dolby Vision.

### Límites del estudio

- Se han medido tres GPU concretas. Las revisiones de hardware y controladores posteriores requieren sus propias comprobaciones.
- Los tres modos automáticos y el perceptual se han comparado en 36 ensayos con fragmentos UHD HEVC y 12 ensayos con fragmentos AVC HD. Las siete recompresiones completas cubren el modo Estándar.
- Radeon completa la fuente Dolby Vision. Sus resultados SDR y HDR10 corresponden a fragmentos. Los tiempos de trabajo reflejan diferencias en la E/S y en los procesos de recuperación. La velocidad de codificación aporta una comparación más directa.
- Las medidas HDR de la capa base y la comprobación de metadatos Dolby Vision aportan evidencia objetiva. La valoración subjetiva depende del televisor y del modo de pantalla. El usuario ha revisado visualmenty el vídeo de prueba 1.
- El ahorro depende del bitrate de origen, contenido, grano, movimiento, rango dinámico y pistas conservadas. La comparación entre fragmentos y películas completas ilustra cuánto puede variar la reducción entre escenas.

## 8. Verificación de resultados

Las siete salidas se verificaron con recuentos de paquetes, hashes de las pistas conservadas y comparaciones de marcas de tiempo. La copia del resultado de AMD se comprobó también mediante tamaño y SHA-256. Las tablas de las secciones 3 a 5 recogen las mediciones de películas completas y fragmentos.

Los vídeos y los registros brutos pertenecen al entorno de pruebas. El informe publica las mediciones y los ajustes utilizados.

## 9. Segunda calibración HDR10 y Dolby Vision · revisión 27

Se completaron 82 ensayos válidos de recompresión HEVC UHD, con dos fragmentos adicionales del vídeo de prueba 2 (HDR10, 64,20 Mbps) y dos del vídeo de prueba 3 (Dolby Vision 8.1, 87,46 Mbps). Se seleccionaron las escenas al 10 % y 70 % del vídeo de prueba 2 y al 10 % y 85 % del vídeo de prueba 3, usando los instantes medidos en películas completas. Cada fragmento conserva entre 377 y 387 fotogramas (aproximadamente 16 s). Se compararon dos ventanas de 24 fotogramas por fragmento, una en el instante verificado y otra cinco segundos después. Se verificaron los fotogramas, la resolución, la profundidad y los metadatos HDR de las 82 salidas. Se usó el mismo método VMAF y modelo 4K de la sección 2. El ahorro agregado se calcula sobre la suma de bytes de vídeo de las dos muestras; la pérdida media y el P95 indican el peor resultado de las cuatro ventanas para cada ajuste.

En los fragmentos se detectó una cadencia irregular en los últimos fotogramas al cortar el GOP. Los cuatro intentos iniciales QSV con reordenación de fotogramas fueron rechazados por DTS no monótonos y se repitieron con la protección de cadencia del motor (`qsv_no_b_frames`). Los resultados QSV de esta sección corresponden a esa ruta de muestras, mientras las películas completas anteriores utilizaron la ruta adaptativa con reordenación. La medición entre valores de QSV es homogénea en las cuatro muestras. Es importante confirmar los valores revisados con nuevas películas completas antes de equiparar sus ahorros a los de la sección 3.

### Valores seleccionados y comparación con el perfil anterior

| Señal | GPU | Modo | Ajuste anterior → nuevo | Ahorro de vídeo | Pérdida media máxima | P95 máximo |
| --- | --- | --- | --- | ---: | ---: | ---: |
| HDR10 | NVIDIA P1000 | Calidad | CQ 18 → CQ 18 | 20,73 → 20,73 % | 5,18 → 5,18 | 5,96 → 5,96 |
| HDR10 | NVIDIA P1000 | Estándar | CQ 22 → CQ 19 | 54,44 → 30,80 % | 7,79 → 5,79 | 9,07 → 6,68 |
| HDR10 | NVIDIA P1000 | Compresión | CQ 24 → CQ 21 | 66,93 → 47,51 % | 8,74 → 7,13 | 10,64 → 8,08 |
| HDR10 | Intel QSV | Calidad | VBR 68 % → VBR 68 % | 35,75 → 35,75 % | 5,51 → 5,51 | 5,84 → 5,84 |
| HDR10 | Intel QSV | Estándar | VBR 51 % → VBR 60 % | 51,67 → 43,18 % | 6,11 → 5,81 | 6,40 → 6,39 |
| HDR10 | Intel QSV | Compresión | VBR 40 % → VBR 40 % | 62,12 → 62,12 % | 6,86 → 6,86 | 7,36 → 7,36 |
| HDR10 | AMD 680M | Calidad | QP 14 → QP 8 | 67,31 → 17,63 % | 9,03 → 4,84 | 10,07 → 5,72 |
| HDR10 | AMD 680M | Estándar | QP 16 → QP 10 | 75,69 → 37,65 % | 10,70 → 5,98 | 11,91 → 7,08 |
| HDR10 | AMD 680M | Compresión | QP 18 → QP 11 | 86,36 → 47,71 % | 12,73 → 6,96 | 13,44 → 8,30 |
| Dolby Vision | NVIDIA P1000 | Calidad | CQ 18 → CQ 18 | 8,54 → 8,54 % | 9,92 → 9,92 | 12,17 → 12,17 |
| Dolby Vision | NVIDIA P1000 | Estándar | CQ 20 → CQ 19 | 29,97 → 21,39 % | 11,36 → 10,34 | 13,86 → 12,37 |
| Dolby Vision | NVIDIA P1000 | Compresión | CQ 22 → CQ 20 | 48,61 → 29,97 % | 13,52 → 11,36 | 16,20 → 13,86 |
| Dolby Vision | Intel QSV | Calidad | VBR 91 % → VBR 91 % | 9,60 → 9,60 % | 8,89 → 8,89 | 10,64 → 10,64 |
| Dolby Vision | Intel QSV | Estándar | VBR 80 % → VBR 85 % | 20,07 → 15,23 % | 9,63 → 9,00 | 11,93 → 10,54 |
| Dolby Vision | Intel QSV | Compresión | VBR 74 % → VBR 80 % | 25,90 → 20,07 % | 10,15 → 9,63 | 13,89 → 11,93 |
| Dolby Vision | AMD 680M | Calidad | VBR 96 % → VBR 96 % | 6,17 → 6,17 % | 9,33 → 9,33 | 11,06 → 11,06 |
| Dolby Vision | AMD 680M | Estándar | VBR 88 % → VBR 90 % | 13,86 → 11,90 % | 10,06 → 9,85 | 12,18 → 11,78 |
| Dolby Vision | AMD 680M | Compresión | VBR 74 % → VBR 80 % | 27,72 → 21,46 % | 11,30 → 10,78 | 13,27 → 13,34 |

- HDR10 Estándar. NVIDIA CQ 19, Intel VBR 60 % y AMD QP 10 satisfacen el criterio interno orientativo de 6/9 en las cuatro ventanas, con ahorro agregado aproximadamente del 31 %, 43 % y 38 %, respectivamente. Intel 58 % también alcanzó 5,98 puntos; se adopta 60 % para ganar un pequeño margen de fidelidad. AMD requiere una reducción más acusada de QP que la propuesta inicial y se elige QP 11 en compresión porque QP 12 supera ligeramente el criterio medio de 7,5.
- Dolby Vision. Los nuevos valores reducen la pérdida medida manteniendo ahorro positivo en ambos fragmentos. En la segunda ventana del 85 % del vídeo de prueba 3, incluso los modos de mayor fidelidad superan la referencia de pérdida media de 6 puntos para Estándar. Aumentar el bitrate hasta casi el original tiene rendimientos decrecientes. Se eligen ajustes conservadores y se mantiene disponible el análisis perceptual por archivo con sus criterios y semillas previas. En particular, NVIDIA CQ 20 en compresión es preferible a CQ 21 por la pérdida medida en esa ventana; Intel VBR 80 % ofrece mejor P95 que 78 %; AMD VBR 90 % ofrece un equilibrio más favorable que 92 % en ese fragmento.
- Los cambios se limitan a los perfiles automáticos de recompresión UHD HEVC HDR de alta densidad y sus anclas de interpolación. Se mantienen los perfiles SDR, la conversión AVC, los objetivos del perceptual y el inicio de su búsqueda independiente. Las tasas VBR objetivo se calculan sobre el bitrate de vídeo original, no sobre el tamaño total del archivo.
- La revisión 27 queda preparada en el código local para revisión conjunta. Las nuevas cifras corresponden a fragmentos; se conservan las mediciones de películas completas de la revisión anterior como evidencia histórica. No se ha desplegado la nueva revisión en producción.

### Matriz completa de resultados de la segunda calibración

| Señal | GPU | Ajuste | Ahorro agregado | Pérdida media máxima | P95 máximo |
| --- | --- | --- | ---: | ---: | ---: |
| HDR10 | NVIDIA P1000 | CQ 18 | 20,73 % | 5,18 | 5,96 |
| HDR10 | NVIDIA P1000 | CQ 19 | 30,80 % | 5,79 | 6,68 |
| HDR10 | NVIDIA P1000 | CQ 20 | 41,65 % | 6,34 | 7,28 |
| HDR10 | NVIDIA P1000 | CQ 21 | 47,51 % | 7,13 | 8,08 |
| HDR10 | NVIDIA P1000 | CQ 22 | 54,44 % | 7,79 | 9,07 |
| HDR10 | NVIDIA P1000 | CQ 23 | 60,70 % | 8,01 | 9,54 |
| HDR10 | NVIDIA P1000 | CQ 24 | 66,93 % | 8,74 | 10,64 |
| HDR10 | Intel QSV | VBR 40 % | 62,12 % | 6,86 | 7,36 |
| HDR10 | Intel QSV | VBR 51 % | 51,67 % | 6,11 | 6,40 |
| HDR10 | Intel QSV | VBR 54 % | 48,80 % | 6,11 | 6,50 |
| HDR10 | Intel QSV | VBR 58 % | 45,07 % | 5,98 | 6,40 |
| HDR10 | Intel QSV | VBR 60 % | 43,18 % | 5,81 | 6,39 |
| HDR10 | Intel QSV | VBR 68 % | 35,75 % | 5,51 | 5,84 |
| HDR10 | AMD 680M | QP 8 | 17,63 % | 4,84 | 5,72 |
| HDR10 | AMD 680M | QP 9 | 26,16 % | 5,31 | 6,20 |
| HDR10 | AMD 680M | QP 10 | 37,65 % | 5,98 | 7,08 |
| HDR10 | AMD 680M | QP 11 | 47,71 % | 6,96 | 8,30 |
| HDR10 | AMD 680M | QP 12 | 53,46 % | 7,55 | 8,61 |
| HDR10 | AMD 680M | QP 13 | 60,31 % | 8,28 | 9,39 |
| HDR10 | AMD 680M | QP 14 | 67,31 % | 9,03 | 10,07 |
| HDR10 | AMD 680M | QP 15 | 71,40 % | 9,71 | 10,91 |
| HDR10 | AMD 680M | QP 16 | 75,69 % | 10,70 | 11,91 |
| HDR10 | AMD 680M | QP 17 | 78,58 % | 11,74 | 12,28 |
| HDR10 | AMD 680M | QP 18 | 86,36 % | 12,73 | 13,44 |
| Dolby Vision | NVIDIA P1000 | CQ 18 | 8,54 % | 9,92 | 12,17 |
| Dolby Vision | NVIDIA P1000 | CQ 19 | 21,39 % | 10,34 | 12,37 |
| Dolby Vision | NVIDIA P1000 | CQ 20 | 29,97 % | 11,36 | 13,86 |
| Dolby Vision | NVIDIA P1000 | CQ 21 | 39,34 % | 12,62 | 15,18 |
| Dolby Vision | NVIDIA P1000 | CQ 22 | 48,61 % | 13,52 | 16,20 |
| Dolby Vision | Intel QSV | VBR 74 % | 25,90 % | 10,15 | 13,89 |
| Dolby Vision | Intel QSV | VBR 78 % | 21,90 % | 9,68 | 12,00 |
| Dolby Vision | Intel QSV | VBR 80 % | 20,07 % | 9,63 | 11,93 |
| Dolby Vision | Intel QSV | VBR 85 % | 15,23 % | 9,00 | 10,54 |
| Dolby Vision | Intel QSV | VBR 88 % | 12,36 % | 9,26 | 11,38 |
| Dolby Vision | Intel QSV | VBR 91 % | 9,60 % | 8,89 | 10,64 |
| Dolby Vision | AMD 680M | VBR 74 % | 27,72 % | 11,30 | 13,27 |
| Dolby Vision | AMD 680M | VBR 80 % | 21,46 % | 10,78 | 13,34 |
| Dolby Vision | AMD 680M | VBR 88 % | 13,86 % | 10,06 | 12,18 |
| Dolby Vision | AMD 680M | VBR 90 % | 11,90 % | 9,85 | 11,78 |
| Dolby Vision | AMD 680M | VBR 92 % | 9,82 % | 9,82 | 11,98 |
| Dolby Vision | AMD 680M | VBR 96 % | 6,17 % | 9,33 | 11,06 |

## Evaluación perceptual de contenido HD en pantallas 4K

El análisis perceptual independiente utiliza el lienzo de reproducción 3840 × 2160 y el modelo VMAF correspondiente a la distancia seleccionada cuando la pantalla de destino es 4K. Ambas señales se ajustan al mismo lienzo mediante Lanczos, con bandas si la relación de aspecto lo requiere. La geometría codificada se conserva con la opción Resolución original. El modelo Full HD y las mediciones de perfiles automáticos mantienen su calibración anterior.

Se evaluaron los vídeos de prueba 4 y 5 en AVC SDR. Se compararon 18 codificaciones HEVC de GPU con dos ventanas alineadas de 24 fotogramas por archivo, cada una evaluada en tres condiciones de pantalla. Los criterios existentes de pérdida media/P95 son 3,5/7 para Full HD, 6/9 para 4K a distancia habitual y 3/6 para 4K de cerca.

| Vídeo | GPU | Ajuste fijo | Ahorro de muestra | Full HD media/P95 | 4K habitual media/P95 | 4K cercano media/P95 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Vídeo de prueba 4 | NVIDIA P1000 | 24 | -1,61 % | 7,26/7,73 | 9,43/9,76 | 12,49/12,77 |
| Vídeo de prueba 4 | NVIDIA P1000 | 25 | 12,42 % | 7,81/8,04 | 10,19/10,37 | 13,74/14,19 |
| Vídeo de prueba 4 | NVIDIA P1000 | 26 | 23,29 % | 8,27/8,91 | 10,80/11,50 | 14,43/15,20 |
| Vídeo de prueba 4 | Intel QSV | 11 | 8,55 % | 7,53/9,52 | 9,64/12,49 | 12,22/14,89 |
| Vídeo de prueba 4 | Intel QSV | 13 | 36,95 % | 8,68/10,12 | 11,16/13,60 | 14,33/16,63 |
| Vídeo de prueba 4 | Intel QSV | 14 | 48,76 % | 9,27/10,43 | 12,07/14,13 | 15,58/17,72 |
| Vídeo de prueba 4 | AMD 680M | 16 | -7,55 % | 6,26/6,58 | 7,76/7,98 | 10,36/10,92 |
| Vídeo de prueba 4 | AMD 680M | 17 | 4,64 % | 7,22/7,82 | 8,83/9,20 | 11,64/11,84 |
| Vídeo de prueba 4 | AMD 680M | 18 | 51,72 % | 8,97/9,41 | 11,53/12,35 | 14,98/15,26 |
| Vídeo de prueba 5 | NVIDIA P1000 | 23 | 7,83 % | 3,84/4,31 | 7,28/7,57 | 7,16/7,56 |
| Vídeo de prueba 5 | NVIDIA P1000 | 24 | 21,74 % | 4,22/4,48 | 7,81/8,54 | 7,85/8,14 |
| Vídeo de prueba 5 | NVIDIA P1000 | 26 | 44,82 % | 5,00/5,23 | 8,84/9,44 | 9,33/9,98 |
| Vídeo de prueba 5 | Intel QSV | 12 | -5,52 % | 2,72/3,57 | 5,61/7,03 | 4,58/6,04 |
| Vídeo de prueba 5 | Intel QSV | 14 | 30,69 % | 3,40/4,30 | 6,52/7,63 | 5,89/7,16 |
| Vídeo de prueba 5 | Intel QSV | 16 | 56,56 % | 4,24/5,15 | 7,53/8,78 | 7,26/8,46 |
| Vídeo de prueba 5 | AMD 680M | 16 | -25,06 % | 2,77/3,07 | 5,70/6,21 | 4,79/5,08 |
| Vídeo de prueba 5 | AMD 680M | 17 | -6,59 % | 3,21/3,51 | 6,26/6,73 | 5,67/5,99 |
| Vídeo de prueba 5 | AMD 680M | 18 | 46,18 % | 4,02/4,42 | 7,32/7,54 | 7,06/7,38 |

En el vídeo de prueba 5, Intel ICQ 14 reduce un 30,69 % el tamaño. La pérdida media de 3,40 puntos en Full HD cumple el objetivo de 3,5. Al simular la pantalla 4K habitual, la pérdida media asciende a 6,52 puntos y supera el objetivo de 6. Esta diferencia demuestra por qué el modo perceptual debe considerar el lienzo de la pantalla incluso con una fuente HD.

### Validación de la búsqueda perceptual

Se ejecutó el optimizador real sobre ambos fragmentos con las tres GPU y las tres condiciones de pantalla. Se exigió simultáneamente ahorro real del fragmento y cumplimiento de los objetivos.

| Vídeo | GPU | Pantalla | Resultado | Tiempo de análisis |
| --- | --- | --- | --- | ---: |
| Vídeo de prueba 5 | NVIDIA P1000 | Full HD | Conservar original | 18,5 s |
| Vídeo de prueba 5 | NVIDIA P1000 | 4K habitual | Conservar original | 26,9 s |
| Vídeo de prueba 5 | NVIDIA P1000 | 4K cercano | Conservar original | 31,1 s |
| Vídeo de prueba 5 | Intel QSV | Full HD | Ahorro 30,69 % | 12,5 s |
| Vídeo de prueba 5 | Intel QSV | 4K habitual | Conservar original | 24,3 s |
| Vídeo de prueba 5 | Intel QSV | 4K cercano | Conservar original | 32,5 s |
| Vídeo de prueba 4 | NVIDIA P1000 | Full HD | Conservar original | 18,7 s |
| Vídeo de prueba 4 | NVIDIA P1000 | 4K habitual | Conservar original | 29,0 s |
| Vídeo de prueba 4 | NVIDIA P1000 | 4K cercano | Conservar original | 34,7 s |
| Vídeo de prueba 4 | Intel QSV | Full HD | Conservar original | 30,9 s |
| Vídeo de prueba 4 | Intel QSV | 4K habitual | Conservar original | 40,1 s |
| Vídeo de prueba 4 | Intel QSV | 4K cercano | Conservar original | 48,9 s |
| Vídeo de prueba 5 | AMD 680M | Full HD | Conservar original | 11,4 s |
| Vídeo de prueba 5 | AMD 680M | 4K habitual | Conservar original | 23,3 s |
| Vídeo de prueba 5 | AMD 680M | 4K cercano | Conservar original | 35,7 s |
| Vídeo de prueba 4 | AMD 680M | Full HD | Conservar original | 15,5 s |
| Vídeo de prueba 4 | AMD 680M | 4K habitual | Conservar original | 28,6 s |
| Vídeo de prueba 4 | AMD 680M | 4K cercano | Conservar original | 35,4 s |

En el vídeo de prueba 5, Intel ICQ 14 superó el objetivo Full HD con un 30,69 % de ahorro. En 4K habitual, ICQ 13 alcanzó una reducción del 13,67 % pero perdió 6,21 puntos en la ventana más exigente (objetivo 6). ICQ 12 obtuvo 5,72 puntos de pérdida, aunque el fragmento creció un 5,52 %. La búsqueda omitió la conversión.

Se verificó también la ruta de episodio completo en Intel QSV, utilizando cinco ventanas repartidas a lo largo de los 47:50 del vídeo de prueba 5. El análisis terminó en 17,3 s dentro del presupuesto de 90 s, conservando el original al no encontrar un ajuste que cumpliese calidad y ahorro. ICQ 3 cumplió 3,97/6,55 puntos de pérdida, con una estimación de crecimiento del 262,2 % en las ventanas. No se codificó el episodio completo.

La modificación del lienzo perceptual superó 223 pruebas de Python y la prueba de interfaz. Se verificaron las rutas NVIDIA e Intel con los perfiles de la revisión 24.

## Comparación de objetivos perceptuales en 4K a distancia habitual

Se ejecutaron nueve comparaciones por combinación de película y GPU en entornos aislados. La prueba incluyó 30 ejecuciones del optimizador (cinco fragmentos, tres GPU y dos objetivos), con dos repeticiones por cadencia irregular. El límite de tiempo fue de 90 segundos por búsqueda. Para SDR se comparó el objetivo actual 6/9 con el propuesto 4,5/7. Para HDR10 y Dolby Vision se comparó 7,5/11 con 6/9. Las cifras se refieren a pérdida media máxima y P95 en puntos VMAF.

Se utilizaron el fragmento original del vídeo de prueba 1 y los de la segunda calibración al 10 % y 70 % del vídeo de prueba 2 y al 10 % y 85 % del vídeo de prueba 3. Los cinco archivos de entrada se verificaron por SHA256 entre equipos. Cada fragmento se optimizó de forma independiente. La evaluación posterior usó dos ventanas alineadas de 24 fotogramas por fragmento. En HDR se midió la escena seleccionada y una segunda ventana cinco segundos después. Se verificaron resolución, profundidad, rango, cronología y metadatos de las salidas. En la tabla, el ahorro es la reducción de los bytes de vídeo de las muestras y las pérdidas son el peor resultado de las ventanas. Los resultados rechazados se conservan como referencia diagnóstica.

| Vídeo | GPU | Actual · ahorro y pérdida media/P95 | Propuesto · ahorro y pérdida media/P95 |
| --- | --- | --- | --- |
| Vídeo de prueba 1 | NVIDIA P1000 | 94,67 % · 5,95/6,33 | 91,04 % · 4,34/4,41 |
| Vídeo de prueba 1 | Intel QSV | 93,30 % · 5,47/6,69 | 88,69 % · 4,22/5,27 |
| Vídeo de prueba 1 | AMD 680M | 94,01 % · 5,67/6,01 | 90,57 % · 4,39/4,64 |
| Vídeo de prueba 2 | NVIDIA P1000 | 59,61 % · 7,20/9,77 | 37,16 % · 5,34/7,54 |
| Vídeo de prueba 2 | Intel QSV | 61,33 % · 7,96/11,90 (rechazado) | Conservar original |
| Vídeo de prueba 2 | AMD 680M | 64,03 % · 8,83/11,91 (rechazado) | 48,37 % · 6,64/9,39 (rechazado) |
| Vídeo de prueba 3 | NVIDIA P1000 | Conservar original | Conservar original |
| Vídeo de prueba 3 | Intel QSV | Conservar original | Conservar original |
| Vídeo de prueba 3 | AMD 680M | Conservar original | Conservar original |

En el vídeo de prueba 1, las tres GPU cumplieron ambos objetivos. Con la propuesta, NVIDIA logró un 91,04 % de ahorro, AMD un 90,57 % e Intel un 88,69 %. En el vídeo de prueba 2 solo NVIDIA superó el criterio en las dos escenas. La pérdida máxima media bajó de 7,20 a 5,34 y el P95 de 9,77 a 7,54, con 22,45 puntos porcentuales menos de ahorro. Los ajustes elegidos para ambas escenas fueron distintos. En la prueba completa se aplicó un único ajuste a todo el vídeo.

El análisis independiente de las ventanas detectó incumplimientos que la búsqueda automática no había observado. El fragmento HDR10 del 10 % con AMD alcanzó 6,64/9,39 con el objetivo 6/9. Para Intel se repitió la escena del 70 % con la reordenación de fotogramas B desactivada en ICQ, debido a DTS no monótonos al cerrar el fragmento. La protección se aplicó en el contenedor de pruebas. En algunas búsquedas de Intel y NVIDIA se agotaron los 90 segundos. Los casos omitidos indican que la búsqueda no encontró una salida válida dentro de ese presupuesto.

### Películas completas con el objetivo propuesto

**Vídeo de prueba 1 · NVIDIA P1000**. Archivo codificado y verificado. Ahorro total 68,81 %, ajuste CQ 24, pérdida media máxima 3,11 y P95 máximo 3,37, con 6 escenas verificadas. Cumple ambos límites.

**Vídeo de prueba 2 · NVIDIA P1000**. Archivo codificado y verificado. Ahorro total 35,93 %, ajuste CQ 20, pérdida media máxima 6,36 y P95 máximo 7,31, con 6 escenas verificadas. La escena del 70 % supera el límite de pérdida media de 6 puntos. El optimizador midió seis posiciones distintas y eligió CQ 20 con una pérdida máxima de 5,52 puntos. La evaluación independiente del 70 % encontró 6,36 puntos. En las pruebas de calibración previas, CQ 19 consiguió 5,79/6,68 en las dos escenas exigentes. Es un candidato para una prueba adicional de película completa.

En el vídeo de prueba 3, la reserva de espacio de la cola de AMD superó la capacidad disponible. Se ejecutó el optimizador directamente sobre el original en solo lectura, con las seis posiciones distribuidas por la película. Los tres candidatos se descartaron al evaluar la tercera posición de la película, la primera sometida a prueba por el optimizador, que ya superaba ambos límites. El menor valor de pérdida media fue 7,05 y el P95 fue 11,83. El análisis tardó 27,6 s y se conservó el original.

### Verificación de audio y subtítulos

En el vídeo de prueba 1, se comprobaron las ocho pistas de audio y tres de subtítulos mediante hashes, recuento de paquetes y comparación temporal. La diferencia máxima fue de 0 µs. La comprobación de tiempos se repitió con el diagnóstico independiente porque el contenedor de producción carece de la función local de comparación en microsegundos.

La salida HDR10 del vídeo de prueba 2 fue rechazada por la comparación de tiempos en coma flotante. En la verificación independiente se identificaron 546 falsos rechazos en tres pistas DTS. Se comprobaron los hashes de los paquetes y sus recuentos en las cinco pistas de audio y siete de subtítulos. La diferencia máxima respecto al vídeo fue exactamente 3.000 µs, dentro del límite de 3 ms. El resultado se recuperó en la cola aislada y se validaron los metadatos HDR10. La corrección de la sección 6 compara las marcas de tiempo en microsegundos enteros.

La comparación con el modo Estándar de las pruebas anteriores en NVIDIA muestra 3,62 puntos porcentuales más de ahorro total en el vídeo de prueba 1, con 0,30 puntos más de pérdida media máxima. El vídeo de prueba 2 ahorró 11,24 puntos porcentuales menos y redujo la pérdida media máxima en 1,40 puntos. Las películas completas con el objetivo perceptual anterior quedaron fuera de esta prueba.

Los objetivos para esta distancia se mantienen en 6/9 para SDR y 7,5/11 para HDR en 4K a distancia habitual.
