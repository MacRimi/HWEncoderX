# Modo percetual

O modo percetual ajusta a compressão de cada vídeo ao ecrã em que é visto e à distância a partir do sofá. A GPU codifica cenas do original com várias definições. O HWEncoderX compara cada amostra com o original através do VMAF e procura a definição que mais espaço poupa dentro dos limites de qualidade.

## A que distância vê televisão?

Meça a distância **D** entre o ecrã e os seus olhos quando está sentado no sofá. O tamanho em polegadas indica a diagonal. O HWEncoderX calcula a altura **H** do ecrã e divide D por H. Mova os controlos para ver como muda o modelo.

<div class="viewing" data-viewing>
  <div class="diagram">
    <img src="../../assets/viewing-distance.png" alt="Distância entre o ecrã e os olhos de uma pessoa sentada no sofá" width="2172" height="724">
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

Um ecrã de 65 polegadas tem cerca de 81 cm de altura. A 3 m, a distância equivale a 3,71 alturas do ecrã. A 1,5 m equivale a 1,85. De perto, os detalhes e os defeitos ocupam mais espaço no campo visual. Em **Personalizado**, o HWEncoderX usa o modelo 4K de 1,5H abaixo de 2,25H e o de 3H a partir desse valor. O Full HD usa 3H.

## Como se mede a perda de qualidade

O **VMAF** (*Video Multi-Method Assessment Fusion*) é uma métrica de qualidade visual que a Netflix desenvolveu com investigadores universitários e publicou como [projeto de código aberto no GitHub](https://github.com/Netflix/vmaf). Os seus modelos combinam medições da imagem para estimar como os espectadores avaliariam a qualidade do vídeo. São treinados com avaliações recolhidas em condições controladas. Uma textura que perde detalhe ou um céu onde aparecem faixas de cor podem baixar a pontuação.

O HWEncoderX escolhe o modelo VMAF em função do ecrã de destino e da gama dinâmica do resultado (SDR ou HDR). Se uma regra converter HDR para SDR, aplicam-se o modelo e os limites SDR. A partir de 48 fotogramas por segundo, usa a variante para taxas de fotogramas elevadas.

Num filme de 90 minutos, o HWEncoderX recolhe seis amostras distribuídas pelo vídeo. Alinha os fotogramas e compara o original consigo próprio e com cada versão comprimida. Para uma TV 4K, apresenta ambas as imagens a 3840 × 2160 durante a análise. Em HDR10+ e Dolby Vision 8.1, mede a camada HDR compatível e verifica os metadados em separado.

A perda de cada fotograma é a pontuação de referência menos a do resultado. Se a diferença for negativa, conta como zero. Passar de 98 para 94 significa perder 4 pontos. A **média** resume a cena. O **percentil 95 (P95)** ajuda a detetar perdas que a média pode ocultar. Um P95 de 7 pontos significa que pelo menos 95% dos fotogramas medidos perderam 7 pontos ou menos.

## Origem dos limites

O VMAF fornece as pontuações. O HWEncoderX fixa a perda aceitável com base em [testes de compressão com três GPU](validacion-perfiles-gpu.md). Em cada cena, a média e o P95 têm de ficar dentro dos respetivos limites. A pior média e o pior P95 podem surgir em cenas diferentes. Os valores são pontos VMAF e o seu cumprimento indica que as amostras passaram no teste.

| Ecrã / Modelo | Objetivo SDR | Objetivo HDR |
| --- | ---: | ---: |
| Full HD · 3H | 3,5 / 7 | 5 / 9 |
| 4K à distância habitual · 3H | 6 / 9 | 7,5 / 11 |
| 4K de perto · 1,5H | 3 / 6 | 4 / 8 |

Em 4K à distância habitual, o limite de perda média em SDR é de 6 pontos. Com um limite de 4,5 pontos, testado com NVIDIA no vídeo de teste 1, a poupança de vídeo do excerto passou de 94,67% para 91,04%. A perda média máxima desceu de 5,95 para 4,34 pontos. Esta comparação mostra o espaço que custou conservar mais detalhe nesse excerto.

<span id="um-vídeo-em-três-ecrãs"></span>

## O mesmo vídeo em três condições de visualização

Uma amostra H.264 de 1920 × 960 convertida para HEVC com Intel Quick Sync (ICQ 14) ocupou menos 30,69%.

| Ecrã / Modelo | Perda média / P95 | Limite SDR | Resultado |
| --- | ---: | ---: | --- |
| Full HD · 3H | 3,40 / 4,30 | 3,5 / 7 | Cumpre ambos |
| 4K à distância habitual · 3H | 6,52 / 7,63 | 6 / 9 | Excede o limite da média |
| 4K de perto · 1,5H | 5,89 / 7,16 | 3 / 6 | Excede ambos |

Se o vídeo for visto numa TV 4K à distância habitual, o modo percetual procura outra definição. Se escolher Full HD, esta definição cumpre os dois limites. A poupança no ficheiro completo depende das restantes cenas, das faixas de áudio e das legendas.

## Configurar uma regra

1. Em **Perfil de conversão**, abra uma regra com **Converter vídeo** ou **Recomprimir vídeo**.
2. Ative **Modo percetual** e escolha o **Ecrã de destino**: **Full HD · 1080p**, **4K · Distância habitual**, **4K · Visualização próxima** ou **Personalizado**, que pede a resolução do ecrã, as polegadas e a distância.
3. Em **Converter vídeo**, deixe **Resolução de saída** em **Original**. **Recomprimir vídeo** não mostra esse campo e conserva sempre a resolução. Um filme 1080p para uma TV 4K continua em 1080p, e a análise simula a sua reprodução em 4K. Na conversão para SDR, **Automática · Segundo a visualização** permite que a análise escolha também uma resolução inferior.
4. Guarde a regra e use **Ficheiros → Testar definições** para examinar uma cena antes de processar o vídeo completo.

A análise dura até 90 segundos por vídeo e precisa de [espaço temporário no disco do contentor](guia-hwencoderx.md#espaço-livre).

### Se nenhuma definição cumprir os limites

| Vídeo | Resultado |
| --- | --- |
| Vídeo independente | É ignorado e o original é mantido. |
| **Recomprimir vídeo** em H.265 com um filtro de áudio que elimina faixas | O vídeo é copiado intacto com as faixas escolhidas. O resultado só é guardado se ocupar menos espaço. |
| Título de uma ISO | É guardada a melhor opção medida, com um aviso. |

Numa ISO, é preferido o resultado mais pequeno que cumpre os limites e poupa espaço. Se os limites só forem cumpridos com ficheiros maiores, é escolhido o mais pequeno deles. Se nenhuma opção os cumprir, é escolhida a de melhor qualidade entre as que poupam espaço ou, se todas aumentarem o tamanho, a de melhor qualidade medida. Se o tempo da análise se esgotar, a escolha é feita entre as opções já medidas. Quando não há nenhuma medição utilizável, é aplicado **Dar prioridade à qualidade**.

## Fontes e medições

- [Toward a Better Quality Metric for the Video Community · Netflix](https://netflixtechblog.com/toward-a-better-quality-metric-for-the-video-community-7ed94e752a30)
- [VMAF v1 · Netflix](https://netflixtechblog.com/vmaf-v1-good-is-not-good-enough-60d7e4244ea8)
- [VMAF · SDR / HDR · 1080p / 4K](https://github.com/Netflix/vmaf/blob/159f2da61118d3b9f20f0ae39cf6bfa7a6057a82/resource/doc/models_v1.md)
- [HWEncoderX · Modo percetual](https://github.com/MacRimi/HWEncoderX/blob/main/hwencoderx/perceptual.py#L14-L24) · [D / H](https://github.com/MacRimi/HWEncoderX/blob/main/hwencoderx/profiles.py#L28-L43)
- [Testes com três GPU](validacion-perfiles-gpu.md)
