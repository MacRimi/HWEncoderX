# Modo perceptual

El modo perceptual ajusta la compresión de cada vídeo a la pantalla en la que se ve y a la distancia desde el sofá. La GPU codifica escenas del original con varios ajustes. HWEncoderX compara cada muestra con el original mediante VMAF y busca el ajuste que más espacio ahorra dentro de los límites de calidad.

## ¿A qué distancia ves la televisión?

Mide la distancia **D** desde la pantalla hasta tus ojos en el sofá. El tamaño en pulgadas indica la diagonal. HWEncoderX calcula la altura **H** de la pantalla y divide D entre H. Mueve los controles para ver cómo cambia el modelo.

<div class="viewing" data-viewing>
  <div class="diagram">
    <img src="../assets/viewing-distance.png" alt="Distancia entre la pantalla y los ojos de una persona sentada en el sofá" width="2172" height="724">
    <span class="height">H = <b data-height>0,81</b> m</span>
    <span class="distance">D = <b data-distance>3,00</b> m</span>
  </div>
  <div class="controls">
    <label>Diagonal de la pantalla <b><output data-inches>65</output>″</b>
      <input type="range" name="inches" min="10" max="200" value="65" step="1">
    </label>
    <label>Distancia a los ojos <b><output data-meters>3,00</output> m</b>
      <input type="range" name="distance" min="0.3" max="12" value="3" step="0.1">
    </label>
  </div>
  <output class="result" aria-live="polite">D / H = <b data-ratio>3,71</b> · 4K <b data-model>3H</b> · SDR <b data-target>6 / 9</b></output>
  <p>Ejemplo para una pantalla 4K de 16:9. La ilustración es esquemática. El resultado muestra el modelo y los límites de pérdida media y P95 en SDR.</p>
</div>

Una pantalla de 65 pulgadas mide unos 81 cm de alto. A 3 m, la distancia equivale a 3,71 alturas de pantalla. A 1,5 m equivale a 1,85. De cerca, los detalles y los defectos ocupan más espacio en tu campo visual. En **Personalizada**, HWEncoderX usa el modelo 4K de 1,5H por debajo de 2,25H y el de 3H a partir de ese valor. Full HD usa 3H.

## Cómo se mide la pérdida de calidad

**VMAF** (*Video Multi-Method Assessment Fusion*) es una métrica de calidad visual que Netflix desarrolló con investigadores universitarios y publicó como [proyecto de código abierto en GitHub](https://github.com/Netflix/vmaf). Sus modelos combinan mediciones de imagen para estimar cómo valorarían los espectadores la calidad del vídeo. Se entrenan con valoraciones recogidas en condiciones controladas. Una textura que pierde detalle o un cielo donde aparecen bandas de color pueden reducir la puntuación.

HWEncoderX selecciona el modelo VMAF según la pantalla de destino y el rango dinámico del resultado (SDR o HDR). Si una regla convierte HDR a SDR, se aplican el modelo y los límites SDR. A partir de 48 fotogramas por segundo, utiliza la variante para altas tasas de fotogramas.

En una película de 90 minutos, HWEncoderX toma seis muestras repartidas por el vídeo. Alinea los fotogramas y compara el original consigo mismo y con cada versión comprimida. Para una TV 4K, presenta ambas imágenes a 3840 × 2160 durante el análisis. En HDR10+ y Dolby Vision 8.1 mide la capa HDR compatible y comprueba los metadatos aparte.

La pérdida de cada fotograma es la puntuación de referencia menos la del resultado. Si la diferencia es negativa, cuenta como cero. Pasar de 98 a 94 supone perder 4 puntos. La **media** resume la escena. El **percentil 95 (P95)** ayuda a detectar pérdidas que la media puede ocultar. Un P95 de 7 puntos significa que al menos el 95 % de los fotogramas medidos perdió 7 puntos o menos.

## De dónde salen los límites

VMAF proporciona las puntuaciones. HWEncoderX fija la pérdida aceptable a partir de [pruebas de compresión con tres GPU](validacion-perfiles-gpu.md). En cada escena, la media y el P95 deben quedar dentro de sus respectivos límites. La peor media y el peor P95 pueden aparecer en escenas distintas. Los valores son puntos VMAF y su cumplimiento indica que las muestras pasaron la prueba.

| Pantalla / Modelo | Objetivo SDR | Objetivo HDR |
| --- | ---: | ---: |
| Full HD · 3H | 3,5 / 7 | 5 / 9 |
| 4K a distancia habitual · 3H | 6 / 9 | 7,5 / 11 |
| 4K de cerca · 1,5H | 3 / 6 | 4 / 8 |

En 4K a distancia habitual, el límite de pérdida media para SDR es de 6 puntos. Al probar un límite de 4,5 puntos con NVIDIA en el vídeo de prueba 1, el ahorro de vídeo del fragmento pasó del 94,67 % al 91,04 %. La pérdida media máxima bajó de 5,95 a 4,34 puntos. Esa comparación muestra cuánto espacio costó conservar más detalle en ese fragmento.

## Un mismo vídeo en tres condiciones de visionado

Una muestra H.264 de 1920 × 960 convertida a HEVC con Intel Quick Sync (ICQ 14) ocupó un 30,69 % menos.

| Pantalla / Modelo | Pérdida media / P95 | Límite SDR | Resultado |
| --- | ---: | ---: | --- |
| Full HD · 3H | 3,40 / 4,30 | 3,5 / 7 | Cumple ambos |
| 4K a distancia habitual · 3H | 6,52 / 7,63 | 6 / 9 | Supera el límite de la media |
| 4K de cerca · 1,5H | 5,89 / 7,16 | 3 / 6 | Supera ambos |

Si ves el vídeo en una TV 4K a distancia habitual, el modo perceptual buscará otro ajuste. Si eliges Full HD, este ajuste cumple los dos límites. El ahorro del archivo completo dependerá del resto de escenas y de las pistas de audio y subtítulos.

## Cómo configurar una regla

1. En **Perfil de conversión**, abre una regla con **Convertir vídeo** o **Recomprimir vídeo**.
2. Activa **Modo perceptual** y elige la **Pantalla de destino**: **Full HD · 1080p**, **4K · Distancia habitual**, **4K · Visionado cercano** o **Personalizada**, que pide la resolución de la pantalla, las pulgadas y la distancia.
3. En **Convertir vídeo**, deja **Resolución de salida** en **Original**. **Recomprimir vídeo** no muestra ese campo y siempre conserva la resolución. Una película 1080p para una TV 4K sigue en 1080p, y el análisis simula su reproducción en 4K. Al convertir a SDR, **Automática · Según visionado** permite que el análisis elija también una resolución menor.
4. Guarda la regla y usa **Archivos → Probar ajustes** para explorar una escena antes de procesar el vídeo completo.

El análisis dura hasta 90 segundos por vídeo y necesita [espacio temporal en el disco del contenedor](guia-hwencoderx.md#espacio-libre).

### Si ningún ajuste cumple los límites

| Vídeo | Resultado |
| --- | --- |
| Vídeo independiente | Se omite y se conserva el original. |
| **Recomprimir vídeo** en H.265 con un filtro de audio que elimina pistas | Se copia el vídeo intacto con las pistas elegidas. El resultado se guarda solo si ocupa menos. |
| Título de una ISO | Se guarda la mejor opción medida, con un aviso. |

En una ISO se prefiere el resultado más pequeño que cumple los límites y ahorra espacio. Si solo se cumplen con un archivo mayor, se elige el más pequeño de ellos. Si ninguna opción los cumple, se elige la de mejor calidad entre las que ahorran espacio o, si todas crecen, la de mejor calidad medida. Si se agota el tiempo del análisis, se elige entre las opciones ya medidas. Cuando no hay ninguna medición utilizable, se aplica **Priorizar calidad**.

## Fuentes y mediciones

- [Toward a Better Quality Metric for the Video Community · Netflix](https://netflixtechblog.com/toward-a-better-quality-metric-for-the-video-community-7ed94e752a30)
- [VMAF v1 · Netflix](https://netflixtechblog.com/vmaf-v1-good-is-not-good-enough-60d7e4244ea8)
- [VMAF · SDR / HDR · 1080p / 4K](https://github.com/Netflix/vmaf/blob/159f2da61118d3b9f20f0ae39cf6bfa7a6057a82/resource/doc/models_v1.md)
- [HWEncoderX · Modo perceptual](https://github.com/MacRimi/HWEncoderX/blob/main/hwencoderx/perceptual.py#L14-L24) · [D / H](https://github.com/MacRimi/HWEncoderX/blob/main/hwencoderx/profiles.py#L28-L43)
- [Pruebas con tres GPU](validacion-perfiles-gpu.md)
