# Modo percetual

O modo percetual do HWEncoderX usa o VMAF para adaptar a conversão ou a recompressão de cada vídeo ao ecrã e à distância a que o vê. A GPU codifica cenas do original com várias definições. O motor de codificação compara as amostras e procura a definição que poupa mais espaço dentro dos limites de qualidade.

## A que distância vê televisão?

Meça a distância **D** entre o ecrã e os seus olhos quando está no sofá. O tamanho em polegadas indica a diagonal. O HWEncoderX calcula a altura **H** do ecrã e divide D por H. Mova os controlos para ver como muda o modelo.

<div class="viewing" data-viewing>
  <div class="diagram">
    <img src="../../assets/viewing-distance.png" alt="Distância entre o televisor e os olhos de uma pessoa sentada no sofá" width="2172" height="724">
    <span class="height">H = <b data-height>0,81</b> m</span>
    <span class="distance">D = <b data-distance>3,00</b> m</span>
  </div>
  <div class="controls">
    <label>Diagonal do ecrã <b><output data-inches>65</output>″</b>
      <input type="range" name="inches" min="10" max="200" value="65" step="1">
    </label>
    <label>Distância aos olhos <b><output data-meters>3,00</output> m</b>
      <input type="range" name="distance" min="0.3" max="12" value="3" step="0.1">
    </label>
  </div>
  <output class="result" aria-live="polite">D / H = <b data-ratio>3,71</b> · 4K <b data-model>3H</b> · SDR <b data-target>6 / 9</b></output>
  <p>Exemplo para um ecrã 4K de 16:9. A ilustração é esquemática. O resultado mostra o modelo e os limites de perda média e P95 em SDR.</p>
</div>

Um ecrã de 65 polegadas tem cerca de 81 cm de altura. A 3 m, a distância equivale a 3,71 alturas do ecrã. A 1,5 m equivale a 1,85. De perto, os detalhes e os defeitos ocupam mais espaço no campo visual. Na opção personalizada, o HWEncoderX usa o modelo 4K 1,5H abaixo de 2,25H e o modelo 3H a partir desse valor. O Full HD usa 3H.

## Como se mede a perda de qualidade

**VMAF** (*Video Multi-Method Assessment Fusion*) é uma métrica de qualidade visual que a Netflix desenvolveu com investigadores universitários e publicou como [projeto de código aberto no GitHub](https://github.com/Netflix/vmaf). Os modelos combinam medições da imagem para estimar como os espectadores avaliariam a qualidade do vídeo. O treino baseia-se em avaliações recolhidas em condições controladas. Uma textura que perde detalhe ou um céu onde aparecem faixas de cor podem baixar a pontuação.

O HWEncoderX escolhe o modelo VMAF em função do ecrã de destino e da gama dinâmica do vídeo (SDR ou HDR). A partir de 48 fotogramas por segundo, usa a variante para taxas de fotogramas elevadas.

Num filme de 90 minutos, o HWEncoderX recolhe seis amostras distribuídas pelo vídeo. Alinha os fotogramas e compara o original consigo próprio e com cada versão comprimida. Para uma TV 4K, avalia ambas as imagens em 3840 × 2160. Em HDR10+ e Dolby Vision 8.1 mede a camada HDR compatível e verifica os metadados em separado.

A perda por fotograma é a pontuação de referência menos a do resultado. As diferenças negativas contam como zero. Passar de 98 para 94 significa perder 4 pontos. A **média** resume a cena. O **percentil 95 (P95)** revela perdas que a média pode ocultar. Um P95 de 7 pontos significa que pelo menos 95% dos fotogramas medidos perderam 7 pontos ou menos.

## Origem dos limites

O HWEncoderX definiu estes limites com base em testes de compressão com várias GPU. O VMAF fornece as pontuações. O projeto define a perda aceitável para cada condição de visualização. Ambos os limites aplicam-se a cada cena. Os valores máximos podem ocorrer em cenas diferentes. Os pontos VMAF não medem a poupança nem garantem imagens idênticas.

| Visualização / Modelo | Objectivo SDR | Alvo HDR |
| --- | ---: | ---: |
| Full HD · 3H | 3,5 / 7 | 5 / 9 |
| 4K à distância normal de visão · 3H | 6 / 9 | 7,5 / 11 |
| 4K de perto · 1,5H | 3 / 6 | 4 / 8 |

Em 4K à distância habitual, o limite de perda média em SDR é de 6 pontos. No vídeo 1 com NVIDIA, reduzir o limite para 4,5 pontos fez a poupança de vídeo do excerto passar de 94,67% para 91,04%. A perda média máxima desceu de 5,95 para 4,34 pontos.

## Um vídeo em três ecrãs

Uma amostra H.264 de 1920 × 960 convertida para HEVC com Intel Quick Sync (ICQ 14) ocupou menos 30,69%.

| Visualização / Modelo | Média / P95 | SDR | Resultado |
| --- | ---: | ---: | --- |
| Full HD · 3H | 3,40 / 4,30 | 3,5 / 7 | Cumpre ambos |
| 4K à distância normal de visão · 3H | 6,52 / 7,63 | 6 / 9 | Excede a média |
| 4K de perto · 1,5H | 5,89 / 7,16 | 3 / 6 | Excede ambos |

## Configurar uma regra

No perfil de conversão, escolha converter ou recomprimir, ative o modo percetual e selecione o ecrã. Para um filme 1080p numa TV 4K, escolha a distância e mantenha a resolução original. A análise simula a reprodução em 4K e o ficheiro continua em 1080p.

A análise dura até 90 segundos. Para um vídeo independente, o HWEncoderX mantém o original se nenhuma definição poupar espaço e respeitar ambos os limites. Verifica também o tamanho e o débito do resultado. Numa ISO, a prioridade é concluir o título e indicar desvios. Em Ficheiros pode comparar uma cena.

Se nenhuma definição reduzir o vídeo H.265 dentro dos limites de qualidade, o HWEncoderX verifica o filtro de áudio. Se o filtro remover faixas, copia o vídeo original e guarda as faixas selecionadas apenas se o ficheiro final for menor. Se mantiver todas as faixas de áudio, ignora a tarefa.

## Fontes e medições

- [Toward a Better Quality Metric for the Video Community · Netflix](https://netflixtechblog.com/toward-a-better-quality-metric-for-the-video-community-7ed94e752a30)
- [VMAF v1 · Netflix](https://netflixtechblog.com/vmaf-v1-good-is-not-good-enough-60d7e4244ea8)
- [VMAF · SDR / HDR · 1080p / 4K](https://github.com/Netflix/vmaf/blob/159f2da61118d3b9f20f0ae39cf6bfa7a6057a82/resource/doc/models_v1.md)
- [HWEncoderX · Modo percetual](https://github.com/MacRimi/HWEncoderX/blob/main/hwencoderx/perceptual.py#L14-L24) · [D / H](https://github.com/MacRimi/HWEncoderX/blob/main/hwencoderx/profiles.py#L28-L43)
- [Testes com três GPU](validacion-perfiles-gpu.md)
