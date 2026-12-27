# Validação dos perfis de GPU do HWEncoderX

O banco de testes utilizou três GPU em dois sistemas. O sistema principal usou uma NVIDIA Quadro P1000 com NVENC e uma Intel Alder Lake-P GT1 (UHD Graphics) com Quick Sync. O segundo usou uma AMD Rembrandt Radeon 680M com VAAPI.

## 1. Resumo

Foram realizadas sete recompressões completas de três vídeos 4K HEVC de 10 bits no modo Automático · Padrão. Comparamos 36 combinações de GPU e modo em clipes de três fontes UHD e 12 em um clipe AVC HD. Os resultados preservaram resolução, taxa de quadros, faixa dinâmica, áudio e legendas. Todos os sete controlos de integridade aprovados, incluindo HDR10 e Dolby Vision 8.1, sempre que aplicável. Seis posições por filme deram 42 medidas.

- O Vídeo de teste 1 apresentou economias substanciais com baixas perdas. A NVIDIA poupou 65,19% do tamanho do arquivo e a Intel poupou 69,47%. Ambas as versões pareciam idênticas na revisão visual.
- Para Vídeo de teste 2, A NVIDIA poupou 47,17% e a Intel poupou 41,69%. A Intel teve uma perda média máxima mais baixa nas seis cenas (6,11 versus 7,76).
- Vídeo de teste 3 era a fonte mais exigente. A NVIDIA poupou 30,29%, Intel 20,01% e AMD 12,86%. Intel e AMD tiveram perdas médias máximas semelhantes de 7,39 e 7,42 pontos. NVIDIA alcançou 8.49.
- Os perfis Standard UHD SDR deram resultados consistentes. HDR10 e Dolby Vision exigem um equilíbrio entre economia e detalhes, particularmente em NVIDIA em cenas exigentes.
- A validação identificou e corrigiu um erro de precisão na verificação de sincronização de áudio. Os dados de origem copiados permaneceram intactos.

Os resultados descrevem essas GPUs, drivers, fontes e configurações. A seção 9 detalha as configurações da revisão 27. As medições de comprimento total correspondem aos perfis listados para cada teste.

## 2. Âmbito e metodologia

### Hardware e ambiente

| GPU | Codificador | Controlador | Ambiente de ensaio |
| --- | --- | --- | --- |
| NVIDIA Quadro P1000 (Pascal) | NVENC HEVC P6 | nvidia 580.173.02 | LXC com entrada e saída no NAS |
| Intel Alder Lake-P GT1 (UHD Graphics) | Quick Sync HEVC (QSV) | i915 | LXC com entrada e saída no NAS |
| AMD Rembrandt Radeon 680M | VAAPI HEVC | amdgpu | LXC com entrada e saída locais |

Os testes usaram Jellyfin FFmpeg 7.1.4 com MKVToolNix, dovi_tool e hdr10plus_tool para reconstruir e verificar HDR. Os testes HEVC de 8 bits e 10 bits passaram pela AMD usando hardware QP e VBR. O QVBR limitado permanece não verificado. Os testes Intel passaram adaptativos de 10 bits HEVC VBR. O módulo do kernel identifica o driver para Intel e AMD.

NVIDIA e Intel usaram o perfil 24 para seis codificações de comprimento completo. AMD usou o perfil diagnóstico 26. A calibração AMD aplica-se a Rembrandt / Radeon 680M. Testes usaram filas e pastas separadas com os arquivos de origem montados somente leitura.

### Fontes e configurações

| Origem | Formato | Tamanho (GiB) | Resolução | Intervalo dinâmico | Duração do recipiente | Taxa de bits de vídeo original | Faixas de áudio e legendas | Clip solicitado |
| --- | --- | ---: | --- | --- | ---: | ---: | ---: | --- |
| Vídeo de teste 1 | MKV · HEVC | 91,57 | 3840 × 2160 · 10 bits | SDR | 02:06:50 | 92,13 Mbps | 8 / 3 | 00:31:42 · 15 s |
| Vídeo de teste 2 | MKV · HEVC | 91,46 | 3840 × 2160 · 10 bits | HDR10 | 02:56:47 | 64,20 Mbps | 5 / 7 | 00:44:11 · 15 s |
| Vídeo de teste 3 | MKV · HEVC | 58,43 | 3840 × 2160 · 10 bits | Dolby Vision 8.1 | 01:30:01 | 87,46 Mbps | 3 / 8 | 00:22:30 · 15 s |
| Vídeo de teste 4 | MKV · AVC | 3,59 | 1920 × 1080 · 8 bits | SDR | 01:04:03 | 7,82 Mbps | 2 / 3 | 00:22:31 · 15 s |
| Vídeo de teste 5 | MKV · AVC | 3,40 | 1920 × 960 · 8 bits | SDR | 00:47:50 | 8,89 Mbps | 2 / 3 | 00:11:57 · 15 s |

As fontes de comprimento total são candidatos de alta taxa de bits para a recompressão UHD HEVC. Todos os testes retiveram MKV, resolução original, profundidade de 10 bits e cada faixa. Os filtros de imagem, escala, limites de compressão e modo perceptivo foram desativados. Cada codificador usou o mesmo clipe de vídeo-somente. O alinhamento de teclado deu 372, 384 e 408 quadros, com duração de 15,515, 16,058 e 17,141 segundos.

### Avaliação da qualidade

1. Cada clipe é copiado com o vídeo original. Cada GPU processa o mesmo bloco no modo selecionado. Verificamos dimensões, contagem de quadros e alcance dinâmico. Os metadados HDR são restaurados e verificados.
2. Decodificamos o original e a saída sequencialmente e comparamos quadros idênticos. Medimos o original contra si mesmo e contra a saída. Isso produz perda relativa usando os modelos SDR e HDR VMAF do projeto para 4K à distância de visualização normal (`3d0h`).
3. Para cada filme extraímos 24 quadros alinhados em seis posições, 10%, 25%, 40%, 55%, 70% e 85% de sua duração. Cada comparação usa o mesmo decodificador para ambas as versões, QSV no sistema principal e VAAPI no AMD. A decodificação pode diferir ligeiramente entre os sistemas. A análise HDR mede a camada de base compatível e verifica os metadados dinâmicos separadamente.
4. Para cada frame calculamos `max(0, VMAF_reference - VMAF_result)`. Registramos a média e o percentil 95 (P95) dessas perdas. As comparações utilizam a pior média e pior P95 em seis posições. Perda menor indica maior fidelidade sob o modelo. A medição abrange as cenas amostradas.
5. Para HDR, verificamos os hashes SHA-256, contagens e timing de pacotes para cada faixa copiada. Para SDR usamos FFmpeg streamhash para cada faixa. Línguas, bandeiras, profundidade de bits, resolução e sinalização de alcance dinâmico são preservadas.

O HWEncoderX utiliza metas internas de qualidade. A referência Standard UHD SDR é de 4,5 perdas médias e 7 P95. Para UHD HDR/DV os valores são 6 e 9. Os alvos perceptivos de distância normal são 6/9 para SDR e 7,5/11 para HDR. As predefinições automáticas usam configurações calibradas e esses critérios orientam sua revisão. O modo perceptivo mede a fonte e seleciona as configurações com base em suas cenas. H.264 para HEVC utiliza referências separadas.

## 3. Resultados dos filmes completos

### Tamanho e taxa de bits

| Vídeo | GPU | Configuração padrão | Original (GiB) | Saída (GiB) | Total das poupanças | Poupança de vídeo | Original → vídeo de saída (Mbps) |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| Vídeo de teste 1 | NVIDIA P1000 | CQ 23 | 91,57 | 31,88 | 65,19 % | 73,21 % | 92,13 → 24,68 |
| Vídeo de teste 1 | Intel QSV | VBR 20,27 Mbps | 91,57 | 27,95 | 69,47 % | 78,02 % | 92,13 → 20,25 |
| Vídeo de teste 2 | NVIDIA P1000 | CQ 22 | 91,46 | 48,31 | 47,17 % | 55,75 % | 64,20 → 28,41 |
| Vídeo de teste 2 | Intel QSV | VBR 32,74 Mbps | 91,46 | 53,33 | 41,69 % | 49,26 % | 64,20 → 32,57 |
| Vídeo de teste 3 | NVIDIA P1000 | CQ 20 | 58,43 | 40,73 | 30,29 % | 32,18 % | 87,46 → 59,31 |
| Vídeo de teste 3 | Intel QSV | VBR 69,97 Mbps | 58,43 | 46,74 | 20,01 % | 21,27 % | 87,46 → 68,86 |
| Vídeo de teste 3 | AMD 680M | VBR 76,96 Mbps | 58,43 | 50,92 | 12,86 % | 13,67 % | 87,46 → 75,50 |

One GiB equals 2³⁰ bytes and Mbps means 10⁶ bits per second. As economias totais incluem áudio, legendas e sobrecarga de contêiner.

### Qualidade, integridade e desempenho

| Vídeo | GPU | Média em 6 cenas | Pior média | Pior P95 | Cenas | Faixas (áudio / legendas) | HDR verificado | Tempo total (min) | Velocidade de codificação |
| --- | --- | ---: | ---: | ---: | ---: | --- | --- | ---: | ---: |
| Vídeo de teste 1 | NVIDIA P1000 | 2,46 | 2,81 | 2,98 | 6/6 | 8 / 3 · intacto | SDR | 64,8 | 2,52× |
| Vídeo de teste 1 | Intel QSV | 2,52 | 2,85 | 3,64 | 6/6 | 8 / 3 · intacto | SDR | 93,3 | 1,63× |
| Vídeo de teste 2 | NVIDIA P1000 | 4,98 | 7,76 | 9,00 | 6/6 | 5 / 7 · intacto | Sim · HDR10 | 142,2 | 2,25× |
| Vídeo de teste 2 | Intel QSV | 3,66 | 6,11 | 8,53 | 6/6 | 5 / 7 · intacto | Sim · HDR10 | 260,8 | 1,14× |
| Vídeo de teste 3 | NVIDIA P1000 | 6,50 | 8,49 | 8,76 | 6/6 | 3 / 8 · intactos | Sim · Visão Dolby | 200,8 | 2,08× |
| Vídeo de teste 3 | Intel QSV | 5,25 | 7,39 | 9,28 | 6/6 | 3 / 8 · intactos | Sim · Visão Dolby | 181,5 | 1,22× |
| Vídeo de teste 3 | AMD 680M | 5,73 | 7,42 | 7,73 | 6/6 | 3 / 8 · intactos | Sim · Visão Dolby | 67,2 | 2,29× |

Os tempos de fila incluem análise inicial, codificação, restauração HDR e verificação. A velocidade vem do estado final da codificação. Os tempos NVIDIA e Intel incluem o trabalho de E/S do NAS e GPU concorrente. O AMD usou o disco local. A transferência inicial de Vídeo de teste 3 para AMD levou 89 minutos sobre uma ligação de 100 Mbps. As transferências e os controlos de recuperação adicionais foram cronometrados separadamente. A tabela mede o fluxo de trabalho como um todo. Registros periódicos usam relógios diferentes em cada sistema. O tempo total de fila e a velocidade de codificação relatada são as medidas mais confiáveis.

### Perda por cena para cada filme

Cada célula mostra perda média / P95 para as mesmas posições de vídeo.

#### Vídeo de teste 1

| Posição | Tempo (s) | NVIDIA P1000 | Intel QSV |
| --- | ---: | ---: | ---: |
| 10 % | 761,010 | 2,32 / 2,61 | 2,33 / 2,77 |
| 25 % | 1902,484 | 1,99 / 2,59 | 1,94 / 3,08 |
| 40 % | 3043,958 | 2,74 / 2,98 | 2,85 / 3,54 |
| 55 % | 4185,431 | 2,50 / 2,73 | 2,81 / 3,62 |
| 70 % | 5326,905 | 2,38 / 2,49 | 2,33 / 2,96 |
| 85 % | 6468,379 | 2,81 / 2,92 | 2,85 / 3,64 |

#### Vídeo de teste 2

| Posição | Tempo (s) | NVIDIA P1000 | Intel QSV |
| --- | ---: | ---: | ---: |
| 10 % | 1060,726 | 5,33 / 7,64 | 4,23 / 8,53 |
| 25 % | 2651,774 | 1,76 / 3,68 | 1,05 / 3,28 |
| 40 % | 4242,780 | 4,77 / 5,28 | 2,96 / 3,99 |
| 55 % | 5833,828 | 5,01 / 6,86 | 3,63 / 4,64 |
| 70 % | 7424,876 | 7,76 / 9,00 | 6,11 / 6,75 |
| 85 % | 9015,924 | 5,23 / 5,60 | 3,97 / 4,79 |

#### Vídeo de teste 3

| Posição | Tempo (s) | NVIDIA P1000 | Intel QSV | AMD 680M |
| --- | ---: | ---: | ---: | ---: |
| 10 % | 540,165 | 8,49 / 8,76 | 7,39 / 9,28 | 7,42 / 7,73 |
| 25 % | 1350,391 | 6,69 / 6,82 | 5,39 / 6,91 | 6,15 / 6,95 |
| 40 % | 2160,575 | 6,61 / 7,09 | 5,41 / 6,89 | 5,59 / 5,76 |
| 55 % | 2970,801 | 6,25 / 6,77 | 5,21 / 6,36 | 5,97 / 6,45 |
| 70 % | 3781,027 | 5,57 / 7,37 | 4,30 / 6,31 | 4,72 / 6,04 |
| 85 % | 4591,212 | 5,42 / 8,12 | 3,81 / 8,29 | 4,55 / 7,67 |

## 4. Comparando modos em clipes UHD HEVC

CQ (NVIDIA), ICQ (Intel) e QP (AMD) são escalas específicas do codificador. VBR é a variável alvo bitrate em Mbps calculado a partir da fonte completa bitrate de vídeo. As economias aqui se aplicam aos clipes de vídeo. As últimas medições alinhadas para cada configuração incluem testes antes da revisão final do perfil. Os resultados da NVIDIA Dolby Vision para CQ 18/20/22 são agrupados pelo valor testado, correspondendo à qualidade, padrão e compressão na revisão 24.

### Vídeo de teste 1 · 4K SDR

| GPU | Modo | Configuração testada | Poupança de vídeo | Perda média máxima | P95 | Objectivo perceptivo |
| --- | --- | --- | ---: | ---: | ---: | --- |
| NVIDIA NVENC | Qualidade | CQ 20 | 60,22 % | 1,99 | 2,16 | — |
| NVIDIA NVENC | Padrão | CQ 23 | 73,98 % | 2,48 | 2,67 | — |
| NVIDIA NVENC | Compressão | CQ 26 | 84,11 % | 3,18 | 3,44 | — |
| NVIDIA NVENC | Perceptivo | CQ 32 | 94,67 % | 5,95 | 6,33 | Met |
| Intel QSV | Qualidade | VBR 30,40 Mbps | 67,74 % | 1,84 | 2,45 | — |
| Intel QSV | Padrão | VBR 20,27 Mbps | 78,48 % | 2,32 | 2,74 | — |
| Intel QSV | Compressão | VBR 16,58 Mbps | 82,21 % | 2,58 | 3,04 | — |
| Intel QSV | Perceptivo | ICQ 18 | 93,30 % | 5,47 | 6,69 | Met |
| AMD VAAPI | Qualidade | QP 15 | 71,52 % | 2,51 | 2,57 | — |
| AMD VAAPI | Padrão | QP 18 | 85,72 % | 3,38 | 3,50 | — |
| AMD VAAPI | Compressão | QP 22 | 90,57 % | 4,39 | 4,64 | — |
| AMD VAAPI | Perceptivo | QP 25 | 94,01 % | 5,67 | 6,01 | Met |

### Vídeo de teste 2 · 4K HDR10

| GPU | Modo | Configuração testada | Poupança de vídeo | Perda média máxima | P95 | Objectivo perceptivo |
| --- | --- | --- | ---: | ---: | ---: | --- |
| NVIDIA NVENC | Qualidade | CQ 18 | 19,90 % | 0,61 | 2,46 | — |
| NVIDIA NVENC | Padrão | CQ 22 | 51,10 % | 2,03 | 5,04 | — |
| NVIDIA NVENC | Compressão | CQ 24 | 62,93 % | 3,51 | 7,86 | — |
| NVIDIA NVENC | Perceptivo | CQ 25 | 67,23 % | 4,36 | 9,48 | Met |
| Intel QSV | Qualidade | VBR 43,65 Mbps | 38,82 % | 1,02 | 3,49 | — |
| Intel QSV | Padrão | VBR 32,74 Mbps | 54,18 % | 1,75 | 5,65 | — |
| Intel QSV | Compressão | VBR 25,68 Mbps | 64,04 % | 3,16 | 8,89 | — |
| Intel QSV | Perceptivo | ICQ 11 | 71,86 % | 4,92 | 9,85 | Met |
| AMD VAAPI | Qualidade | QP 14 | 51,67 % | 2,29 | 5,87 | — |
| AMD VAAPI | Padrão | QP 16 | 60,33 % | 3,67 | 6,67 | — |
| AMD VAAPI | Compressão | QP 18 | 72,19 % | 5,74 | 9,68 | — |
| AMD VAAPI | Perceptivo | QP 19 | 74,81 % | 6,49 | 9,99 | Met |

### Vídeo de teste 3 · 4K DV 8.1

| GPU | Modo | Configuração testada | Poupança de vídeo | Perda média máxima | P95 | Objectivo perceptivo |
| --- | --- | --- | ---: | ---: | ---: | --- |
| NVIDIA NVENC | Qualidade | CQ 18 | 1,75 % | 6,66 | 7,19 | — |
| NVIDIA NVENC | Padrão | CQ 20 | 29,19 % | 8,34 | 8,84 | — |
| NVIDIA NVENC | Compressão | CQ 22 | 44,57 % | 9,27 | 9,90 | — |
| NVIDIA NVENC | Perceptivo | CQ 19 | 14,44 % | 7,34 | 8,05 | Met |
| Intel QSV | Qualidade | VBR 79,59 Mbps | 9,68 % | 6,02 | 8,55 | — |
| Intel QSV | Padrão | VBR 69,97 Mbps | 19,91 % | 6,76 | 9,65 | — |
| Intel QSV | Compressão | VBR 64,72 Mbps | 26,06 % | 7,07 | 9,69 | — |
| Intel QSV | Perceptivo | VBR 64,72 Mbps | 26,06 % | 7,07 | 9,69 | Met |
| AMD VAAPI | Qualidade | VBR 83,96 Mbps | 6,96 % | 7,35 | 8,24 | — |
| AMD VAAPI | Padrão | VBR 76,96 Mbps | 12,04 % | 7,46 | 8,21 | — |
| AMD VAAPI | Compressão | VBR 64,72 Mbps | 24,41 % | 8,60 | 9,44 | — |
| AMD VAAPI | Perceptivo | VBR 79,22 Mbps | 10,04 % | 7,40 | 7,95 | Met |

### Interpretar a calibração

- O Vídeo de teste 1 apresenta uma margem de poupança substancial. Os três modos seguem a ordem esperada de poupança e perda. Para NVENC e QSV, a economia de vídeo padrão de comprimento completo está perto dos resultados do clipe. Todos os três codificadores alcançaram o alvo perceptivo na amostra com economia acima de 93%. As economias de amostra podem diferir dos resultados de duração completa.
- Para Vídeo de teste 2, todos os três perfis padrão atendem ao alvo perceptivo no clipe. A cena mais exigente na análise completa altera o resultado na NVIDIA. Os 36 testes suportam perfis separados por GPU e sinal para SDR e HDR.
- Em Vídeo de teste 3, o NVENC CQ 18 salvou apenas 1,75% do vídeo na amostra. O CQ 20 economizou 29,19% com maior perda. O QSV com ICQ 3 produziu um arquivo 90,28% maior no primeiro teste, enquanto o ICQ 6 aumentou em 25,27%. O modo perceptivo QSV anterior selecionou o ICQ 8 com economia de 0,21% e perda máxima de 7,18. A revisão 24 VBR obteve 26,06% com 7,07 pontos e P95 de 9,69. Isso suporta o Quick Sync VBR adaptativo para UHD de alta densidade.
- No Radeon, o QP funcionou melhor do que o uso de bitrates Intel para SDR e HDR10. No Dolby Vision, o QP 14 aumentou o tamanho em 17,75%. Calibrado VBR evitou esse aumento na amostra. Modo perceptivo salvou 10,04% com perda máxima de 7,40. As novas configurações de AMD retêm QP para SDR e HDR10 e usam VBR para Dolby Vision denso quando disponível.

### Configurações para as fontes de alta taxa testadas

| GPU / sinal | Qualidade | Padrão | Compressão |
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

As percentagens de VBR expressam a taxa de bits de vídeo- alvo como uma fração da taxa de bits- fonte. O código aplica as configurações às fontes de alta densidade e ajusta- as de acordo com bits por pixel por quadro.

## 5. Conversão HD AVC para HEVC

| GPU | Modo | Valor | Poupança de vídeo | Perda média máxima | P95 | Objectivo perceptivo |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| NVIDIA P1000 | Qualidade | CQ 25 | 12,42 % | 7,81 | 8,04 | — |
| NVIDIA P1000 | Padrão | CQ 26 | 23,29 % | 8,27 | 8,91 | — |
| NVIDIA P1000 | Compressão | CQ 29 | 54,91 % | 10,40 | 10,71 | — |
| NVIDIA P1000 | Perceptivo | CQ 25 | 12,42 % | 7,81 | 8,04 | Errou. |
| Intel QSV | Qualidade | ICQ 13 | 36,95 % | 8,68 | 10,12 | — |
| Intel QSV | Padrão | ICQ 14 | 48,76 % | 9,27 | 10,43 | — |
| Intel QSV | Compressão | ICQ 16 | 63,95 % | 10,76 | 12,13 | — |
| Intel QSV | Perceptivo | ICQ 11 | 8,55 % | 7,53 | 9,52 | Errou. |
| AMD 680M | Qualidade | QP 17 | 4,64 % | 7,22 | 7,82 | — |
| AMD 680M | Padrão | QP 18 | 51,72 % | 8,97 | 9,41 | — |
| AMD 680M | Compressão | QP 20 | 61,01 % | 9,84 | 10,34 | — |
| AMD 680M | Perceptivo | QP 17 | 4,64 % | 7,22 | 7,82 | Errou. |

A referência é Vídeo de teste 4, com um clipe de 15 segundos solicitado às 00:22:31. O bloco atual tem 432 quadros, dura 18.018 segundos e contém 12.133.049 bytes de vídeo. A taxa de bits de vídeo fonte completa é de 7.82 Mbps. Esta fonte HD previamente compactada oferece economias diferentes da recompressão UHD.

A verificação final isolada das três predefinições e modo perceptivo em P1000 e Intel usou revisão 24 e a mesma referência que AMD. O padrão CQ 26, ICQ 14 e QP 18 economizaram 23,29%, 48,76% e 51,72%, com perdas máximas de 8,27, 9,27 e 8,97. Neste clipe desafiador, nenhum atingiu tanto o alvo perceptivo HD (3.5/7) quanto o objetivo de economia. As linhas perceptuais mostram o candidato de teste disponível e o alvo perdido. Em Vídeo de teste 5, o ICQ 14 salvou 30,69% com uma perda de 3,21 e P95 de 4,30, atingindo o alvo. Mantenha configurações separadas para conversão AVC e recompressão UHD.

Os testes de qualidade iniciais Priorizar com CQ 19 e ICQ 7 aumentou o tamanho em 94,52% e 54,39%. Os padrões revisados evitar essas configurações para esta classe. Em Radeon, Priorizar a compressão mudou de QP 22 (68,14% de economia, 11,00 de perda) para QP 20 (61,01% de economia, 9,84 de perda) após testar valores intermediários.

## 6. Verificação de áudio HDR

Durante a verificação de Vídeo de teste 2 e Vídeo de teste 3, a subtração de pontos flutuantes fez com que algumas recompressões falhassem. MKVToolNix pode mudar certas datas de pacotes DTS em até 3 ms. Através de um longo filme, uma diferença exata de 3 ms pode ser representada como 3,000000000156 ms, desencadeando incorretamente a condição > 0,003.

A verificação completa da NVIDIA para Vídeo de teste 2 cobriu cinco faixas de áudio e sete legendas. Ele identificou 486 falsas rejeições em pacotes DTS, com diferenças máximas de exatamente 3.000 μs, contagens idênticas e hashes correspondentes em cada faixa. Vídeo de teste 3 em AMD mostrou oito falsas rejeições de DTS com a mesma diferença exata. Os resultados da Intel para Vídeo de teste 2 e Vídeo de teste 3 foram recuperados repetindo a verificação completa.

A nova função `hdr.timeline_matches` compara timestamps inteiros de microsegundo na precisão ffsprobe. Ele mantém a tolerância de 3 ms para restauração HDR e 2 ms, quando anteriormente aplicável. Cópia verificação, recompressão HDR e amostras usá-lo. Um teste de regressão cobre o limite exato e os valores para além dele. Hash, contagem de pacotes e verificação de metadados HDR permanecem ativos. Os arquivos recuperados só foram publicados após verificação de todas as faixas, metadados e timing.

A primeira execução completa do AMD foi repetida porque a saída temporária tinha sido limpa após a falha. Testes posteriores mantiveram arquivos temporários isolados para verificação explícita, permitindo a recuperação de códigos acabados. A segunda execução do AMD e as recuperações Intel/NVIDIA validaram a correção em arquivos completos.

## 7. Conclusões de calibração e revisão proposta

### Configuração a reter

- Mantenha os valores atuais de NVENC e QSV para a recompressão de alta taxa de bits UHD SDR HEVC. Os filmes completos mostram perdas máximas de 2,81 e 2,85 pontos, com economia de vídeo de 73,21% e 78,02%. Ambos foram revisados visualmente. Os perfis de AMD SDR realizados de forma consistente em clipes. Um teste completo de AMD SDR expandiria a cobertura.
- Mantenha as configurações separadas por codificador e alcance dinâmico, conserve geometria, profundidade de bits e faixas e mantenha controles específicos de Quick Sync e Radeon Dolby Vision VBR. Mantenha AMD QP para SDR/HDR10 nos sistemas Rembrandt testados.
- Inclua a correção de precisão da data na revisão 26 após revisão.

### Configurações para posterior teste

| Fonte / GPU | Observação de comprimento total | Ensaio proposto |
| --- | --- | --- |
| Vídeo de teste 2 · NVENC | 47,17% poupanças, pior média 7,76 / P95 9.00. A média excede a referência padrão de HDR de 6/9. | Compare o CQ 21 e 20 ao CQ 22 com 7424.876 s (70%) e outra cena desafiadora. Mantenha o ajuste que reduz a perda mantendo as economias adequadas. |
| Vídeo de teste 2 · QSV | 41.69 h., 6.11 / 8.53. está muito perto do HDR de referência padrão. | Comece com VBR 51% e teste 53-55% para recuperar a margem de 0,11 ponto na cena em 70%. |
| Vídeo de teste 3 · NVENC | 30.29% de poupança, 8.49 / 8.76. A maior redução do Dolby Vision e a maior perda média dos três codificadores. | Teste CQ 19 contra 20 a 540.165 s (10%). O estudo perceptivo anterior selecionou CQ 19 e atingiu 7,5/11 com menor economia. |
| Vídeo de teste 3 · QSV | 20.01, 7.39 / 9.28. Atende ao objetivo específico 4K utilizado, com margem reduzida. | Compare a VBR 88% a 80% e, se necessário, 91%. Mantenha o ajuste atendendo ao alvo de fidelidade escolhido. |
| Vídeo de teste 3 · Radeon | 12.86% de poupança, 7.42 / 7.73. Metadados e faixas são preservados. Aumentando a taxa de bits de 88% para 96% mal melhora a amostra. | Mantener 88 % como referencia de equilibrio y revisar el perceptual por escena. Probar la zona intermedia y verificar si el aumento de bitrate mejora realmente el detalle. |

Estas configurações são candidatos para a próxima revisão. Teste-os em cenas exigentes para equilibrar a compressão e a qualidade.

### Limitações do estudo

- Três GPUs específicas foram medidas. Novas revisões de hardware e driver exigem seus próprios testes.
- Os três modos automáticos e o modo perceptivo foram comparados em 36 ensaios de Clip HEVC UHD e 12 ensaios de CVA HD.
- O Radeon completou a fonte Dolby Vision. Os resultados SDR e HDR10 são para clipes. Os tempos de processamento refletem diferenças na restauração de E/S e metadados.
- Medições de camada de base HDR e verificações de metadados do Dolby Vision fornecem evidências objetivas. A avaliação subjetiva depende do modo de TV e de exibição. Vídeo de teste 1 foi revisado visualmente.
- As economias dependem da taxa de bits fonte, conteúdo, grão, movimento, faixa dinâmica e faixas retidas. Os resultados de comprimento total podem diferir das amostras.

## 8. Verificação dos resultados

Todas as sete saídas passaram a contagem de pacotes, hash de faixa retida e verificação de tempo. A cópia AMD também passou o tamanho e verificação SHA-256. Seções 3 a 5 dão medições para filmes e clipes.

Os vídeos e registros brutos pertencem ao ambiente de teste. Este relatório publica as medições e configurações.

## 9. Segunda calibração HDR10 e Dolby Vision · revisão 27

82 ensaios de recompressão válidos de UHD HEVC usaram dois clipes adicionais de Vídeo de teste 2 (HDR10, 64,20 Mbps) e dois de Vídeo de teste 3 (Dolby Vision 8.1, 87,46 Mbps). As cenas foram de 10% e 70% de Vídeo de teste 2 e 10% e 85% de Vídeo de teste 3, correspondendo aos testes de comprimento total. Cada clipe contém 377 a 387 quadros, aproximadamente 16 segundos. Foram comparadas duas janelas de 24 quadros por clipe, no instante verificado e cinco segundos depois. Todas as 82 saídas passaram no quadro, resolução, profundidade e verificação de metadados HDR. Utilizamos o método VMAF e o modelo 4K da seção 2. As economias combinadas usam bytes de vídeo totais em ambos os clipes. Perda média e P95 mostram o pior de quatro janelas para cada configuração.

Os quadros finais de alguns clipes tinham cadência irregular na fronteira do GOP. Quatro execuções iniciais do QSV com reordenamento de quadros falharam porque os valores do DTS não eram monotônicos. Eles foram repetidos com `qsv_no_b_frames`. Os resultados do QSV aqui usam esse caminho de exemplo. Os testes de comprimento total anteriores usaram reordenamento de quadros adaptativos. Todas as quatro amostras utilizaram o mesmo método QSV. São necessários novos testes completos antes de comparar essas economias com a seção 3.

### Configurações selecionadas e comparação com o perfil anterior

| Sinal | GPU | Modo | Anterior → nova configuração | Poupança de vídeo | Perda média máxima | Máximo P95 |
| --- | --- | --- | --- | ---: | ---: | ---: |
| HDR10 | NVIDIA P1000 | Qualidade | CQ 18 → CQ 18 | 20,73 → 20,73 % | 5,18 → 5,18 | 5,96 → 5,96 |
| HDR10 | NVIDIA P1000 | Padrão | CQ 22 → CQ 19 | 54,44 → 30,80 % | 7,79 → 5,79 | 9,07 → 6,68 |
| HDR10 | NVIDIA P1000 | Compressão | CQ 24 → CQ 21 | 66,93 → 47,51 % | 8,74 → 7,13 | 10,64 → 8,08 |
| HDR10 | Intel QSV | Qualidade | VBR 68 % → VBR 68 % | 35,75 → 35,75 % | 5,51 → 5,51 | 5,84 → 5,84 |
| HDR10 | Intel QSV | Padrão | VBR 51 % → VBR 60 % | 51,67 → 43,18 % | 6,11 → 5,81 | 6,40 → 6,39 |
| HDR10 | Intel QSV | Compressão | VBR 40 % → VBR 40 % | 62,12 → 62,12 % | 6,86 → 6,86 | 7,36 → 7,36 |
| HDR10 | AMD 680M | Qualidade | QP 14 → QP 8 | 67,31 → 17,63 % | 9,03 → 4,84 | 10,07 → 5,72 |
| HDR10 | AMD 680M | Padrão | QP 16 → QP 10 | 75,69 → 37,65 % | 10,70 → 5,98 | 11,91 → 7,08 |
| HDR10 | AMD 680M | Compressão | QP 18 → QP 11 | 86,36 → 47,71 % | 12,73 → 6,96 | 13,44 → 8,30 |
| Dolby Vision | NVIDIA P1000 | Qualidade | CQ 18 → CQ 18 | 8,54 → 8,54 % | 9,92 → 9,92 | 12,17 → 12,17 |
| Dolby Vision | NVIDIA P1000 | Padrão | CQ 20 → CQ 19 | 29,97 → 21,39 % | 11,36 → 10,34 | 13,86 → 12,37 |
| Dolby Vision | NVIDIA P1000 | Compressão | CQ 22 → CQ 20 | 48,61 → 29,97 % | 13,52 → 11,36 | 16,20 → 13,86 |
| Dolby Vision | Intel QSV | Qualidade | VBR 91 % → VBR 91 % | 9,60 → 9,60 % | 8,89 → 8,89 | 10,64 → 10,64 |
| Dolby Vision | Intel QSV | Padrão | VBR 80 % → VBR 85 % | 20,07 → 15,23 % | 9,63 → 9,00 | 11,93 → 10,54 |
| Dolby Vision | Intel QSV | Compressão | VBR 74 % → VBR 80 % | 25,90 → 20,07 % | 10,15 → 9,63 | 13,89 → 11,93 |
| Dolby Vision | AMD 680M | Qualidade | VBR 96 % → VBR 96 % | 6,17 → 6,17 % | 9,33 → 9,33 | 11,06 → 11,06 |
| Dolby Vision | AMD 680M | Padrão | VBR 88 % → VBR 90 % | 13,86 → 11,90 % | 10,06 → 9,85 | 12,18 → 11,78 |
| Dolby Vision | AMD 680M | Compressão | VBR 74 % → VBR 80 % | 27,72 → 21,46 % | 11,30 → 10,78 | 13,27 → 13,34 |

- Padrão HDR10. NVIDIA CQ 19, Intel VBR 60% e AMD QP 10 atendem a referência 6/9 em todas as quatro janelas, com economia de cerca de 31%, 43% e 38%. A inteligência em 58% também atingiu 5,98 pontos. A configuração de 60% dá uma pequena margem de fidelidade. AMD precisa de uma redução maior na QP do que a proposta inicialmente. A compressão utiliza QP 11 porque QP 12 excede ligeiramente a média de perda de referência de 7,5.
- Dolby Vision. Os novos valores reduzem a perda medida mantendo uma economia positiva em ambos os clipes. Na segunda janela a 85% da Vídeo de teste 3, mesmo os modos de fidelidade mais elevados excedem a média padrão de perda de referência de 6 pontos. Taxas de bits próximas ao original dão retornos decrescentes. A análise perceptual por arquivo mantém seus alvos originais e pontos de partida. NVIDIA CQ 20 é preferível ao CQ 21 para compressão nesta janela. Intel VBR 80% melhora P95 mais de 78%. AMD VBR 90% equilibra qualidade e economia melhores que 92%.
- As alterações aplicam-se à recompressão automática UHD HEVC HDR de fontes de alta densidade e seus pontos de interpolação. SDR, conversão AVC e configurações perceptuais mantêm perfis separados.
- A revisão 27 está pronta para revisão. Estas medidas cobrem clipes. Os resultados de comprimento acima usam perfis anteriores.

### Resultados da segunda calibração

| Sinal | GPU | Configuração | Poupança combinada | Perda média máxima | Máximo P95 |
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

## Avaliação perceptiva do conteúdo HD em monitores 4K

A análise perceptual independente utiliza uma tela de reprodução 3840 × 2160 e o modelo VMAF para a distância de visualização selecionada quando o alvo é 4K. Ambos os sinais são instalados na mesma tela usando Lanczos, com barras onde a proporção de aspecto requer. A resolução original preserva as dimensões codificadas. Medições completas de perfil HD e automáticas mantêm sua calibração anterior.

Os testes utilizaram os vídeos de teste 4 e 5 em AVC SDR. Comparamos 18 codificadores HEVC da GPU com duas janelas alinhadas de 24 quadros por arquivo, cada uma sob três condições de exibição. Os critérios de perda média/P95 são 3,5/7 para Full HD, 6/9 para 4K à distância normal e 3/6 para close 4K.

| Vídeo | GPU | Configuração fixa | Poupança de amostras | Média HD completa/P95 | 4K média de distância normal/P95 | Média de fechamento de 4K/P95 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Vídeo de teste 4 | NVIDIA P1000 | 24 | -1,61 % | 7,26/7,73 | 9,43/9,76 | 12,49/12,77 |
| Vídeo de teste 4 | NVIDIA P1000 | 25 | 12,42 % | 7,81/8,04 | 10,19/10,37 | 13,74/14,19 |
| Vídeo de teste 4 | NVIDIA P1000 | 26 | 23,29 % | 8,27/8,91 | 10,80/11,50 | 14,43/15,20 |
| Vídeo de teste 4 | Intel QSV | 11 | 8,55 % | 7,53/9,52 | 9,64/12,49 | 12,22/14,89 |
| Vídeo de teste 4 | Intel QSV | 13 | 36,95 % | 8,68/10,12 | 11,16/13,60 | 14,33/16,63 |
| Vídeo de teste 4 | Intel QSV | 14 | 48,76 % | 9,27/10,43 | 12,07/14,13 | 15,58/17,72 |
| Vídeo de teste 4 | AMD 680M | 16 | -7,55 % | 6,26/6,58 | 7,76/7,98 | 10,36/10,92 |
| Vídeo de teste 4 | AMD 680M | 17 | 4,64 % | 7,22/7,82 | 8,83/9,20 | 11,64/11,84 |
| Vídeo de teste 4 | AMD 680M | 18 | 51,72 % | 8,97/9,41 | 11,53/12,35 | 14,98/15,26 |
| Vídeo de teste 5 | NVIDIA P1000 | 23 | 7,83 % | 3,84/4,31 | 7,28/7,57 | 7,16/7,56 |
| Vídeo de teste 5 | NVIDIA P1000 | 24 | 21,74 % | 4,22/4,48 | 7,81/8,54 | 7,85/8,14 |
| Vídeo de teste 5 | NVIDIA P1000 | 26 | 44,82 % | 5,00/5,23 | 8,84/9,44 | 9,33/9,98 |
| Vídeo de teste 5 | Intel QSV | 12 | -5,52 % | 2,72/3,57 | 5,61/7,03 | 4,58/6,04 |
| Vídeo de teste 5 | Intel QSV | 14 | 30,69 % | 3,40/4,30 | 6,52/7,63 | 5,89/7,16 |
| Vídeo de teste 5 | Intel QSV | 16 | 56,56 % | 4,24/5,15 | 7,53/8,78 | 7,26/8,46 |
| Vídeo de teste 5 | AMD 680M | 16 | -25,06 % | 2,77/3,07 | 5,70/6,21 | 4,79/5,08 |
| Vídeo de teste 5 | AMD 680M | 17 | -6,59 % | 3,21/3,51 | 6,26/6,73 | 5,67/5,99 |
| Vídeo de teste 5 | AMD 680M | 18 | 46,18 % | 4,02/4,42 | 7,32/7,54 | 7,06/7,38 |

No vídeo de teste 5, Intel ICQ 14 reduziu o tamanho em 30,69%. A perda média em HD total de 3,40 atinge o objetivo de 3,5. A simulação de uma tela 4K à distância normal eleva a perda média para 6,52 pontos, acima do alvo de 6. Isto mostra por que a tela de exibição importa para fontes HD.

### Validação da pesquisa perceptiva

O otimizador foi executado em ambos os clipes com três GPUs e três condições de exibição. Os resultados descrevem a economia de amostra real e o alvo medido.

| Vídeo | GPU | Visualização | Resultado | Tempo de análise |
| --- | --- | --- | --- | ---: |
| Vídeo de teste 5 | NVIDIA P1000 | Full HD | Manter original | 18,5 s |
| Vídeo de teste 5 | NVIDIA P1000 | 4K à distância normal | Manter original | 26,9 s |
| Vídeo de teste 5 | NVIDIA P1000 | 4K de perto | Manter original | 31,1 s |
| Vídeo de teste 5 | Intel QSV | Full HD |  30,69 % | 12,5 s |
| Vídeo de teste 5 | Intel QSV | 4K à distância normal | Manter original | 24,3 s |
| Vídeo de teste 5 | Intel QSV | 4K de perto | Manter original | 32,5 s |
| Vídeo de teste 4 | NVIDIA P1000 | Full HD | Manter original | 18,7 s |
| Vídeo de teste 4 | NVIDIA P1000 | 4K à distância normal | Manter original | 29,0 s |
| Vídeo de teste 4 | NVIDIA P1000 | 4K de perto | Manter original | 34,7 s |
| Vídeo de teste 4 | Intel QSV | Full HD | Manter original | 30,9 s |
| Vídeo de teste 4 | Intel QSV | 4K à distância normal | Manter original | 40,1 s |
| Vídeo de teste 4 | Intel QSV | 4K de perto | Manter original | 48,9 s |
| Vídeo de teste 5 | AMD 680M | Full HD | Manter original | 11,4 s |
| Vídeo de teste 5 | AMD 680M | 4K à distância normal | Manter original | 23,3 s |
| Vídeo de teste 5 | AMD 680M | 4K de perto | Manter original | 35,7 s |
| Vídeo de teste 4 | AMD 680M | Full HD | Manter original | 15,5 s |
| Vídeo de teste 4 | AMD 680M | 4K à distância normal | Manter original | 28,6 s |
| Vídeo de teste 4 | AMD 680M | 4K de perto | Manter original | 35,4 s |

No vídeo de teste 5, Intel ICQ 14 atingiu o alvo Full HD com 30,69% de economia. Na distância normal de 4K, o ICQ 13 salvou 13,67%, mas perdeu 6,21 pontos na janela mais exigente (alvo 6). O ICQ 12 perdeu 5,72 pontos, mas o clipe cresceu 5,52%. O otimizador pulou a conversão.

Nós também testamos o caminho de episódio completo no Intel QSV, usando cinco janelas em todo o tempo de execução 47:50 do vídeo de teste 5. A análise terminou em 17,3 segundos dentro do orçamento de 90 segundos. Nenhuma configuração atingiu objetivos de qualidade e economia. O ICQ 3 obteve perda de 3,97/6,55 com crescimento estimado de 262,2% nas janelas. O original foi retido e o episódio completo foi deixado sem codificação.

A nova tela perceptual passou em 223 testes Python e na suíte UI. As rotas NVIDIA e Intel foram verificadas com revisão de 24 perfis.

## Comparação de alvos perceptivos para 4K à distância normal de visualização

Nove pares de filmes e GPU foram comparados em ambientes isolados. O teste incluiu 30 otimizadores em cinco clipes, três GPUs e dois alvos, com duas tentativas de cadência irregular. Cada busca tinha um limite de 90 segundos. O SDR comparou o actual objectivo 6/9 com 4,5/7. HDR10 e Dolby Vision compararam 7,5/11 a 6/9. Os valores são perda média máxima e P95 em pontos VMAF.

Utilizamos o clipe Vídeo de teste 1 original e o segundo clipe de calibração de Vídeo de teste 2 a 10% e 70% e Vídeo de teste 3 a 10% e 85%. O SHA-256 verificou todos os cinco ficheiros nos sistemas. Cada clipe foi otimizado de forma independente. A avaliação posterior utilizou duas janelas alinhadas de 24 quadros por clipe. Os testes HDR mediram a cena selecionada e outra janela cinco segundos depois. Resolução, profundidade, alcance, timeline e metadados foram verificados.

| Vídeo | GPU | Corrente · poupança e perda média/P95 | Proposta · poupança e perda média/P95 |
| --- | --- | --- | --- |
| Vídeo de teste 1 | NVIDIA P1000 | 94,67 % · 5,95/6,33 | 91,04 % · 4,34/4,41 |
| Vídeo de teste 1 | Intel QSV | 93,30 % · 5,47/6,69 | 88,69 % · 4,22/5,27 |
| Vídeo de teste 1 | AMD 680M | 94,01 % · 5,67/6,01 | 90,57 % · 4,39/4,64 |
| Vídeo de teste 2 | NVIDIA P1000 | 59,61 % · 7,20/9,77 | 37,16 % · 5,34/7,54 |
| Vídeo de teste 2 | Intel QSV | 61,33 % · 7,96/11,90 (rejeitado) | Manter original |
| Vídeo de teste 2 | AMD 680M | 64,03 % · 8,83/11,91 (rejeitado) | 48,37 % · 6,64/9,39 (rejeitado) |
| Vídeo de teste 3 | NVIDIA P1000 | Manter original | Manter original |
| Vídeo de teste 3 | Intel QSV | Manter original | Manter original |
| Vídeo de teste 3 | AMD 680M | Manter original | Manter original |

As três GPUs alcançaram ambos os alvos para o Vídeo de teste 1. A proposta resultou em 91,04% de poupança na NVIDIA, 90,57% na AMD e 88,69% na Intel. Para Vídeo de teste 2, apenas a NVIDIA preencheu os critérios em ambas as cenas. A perda média máxima caiu de 7,20 para 5,34 e P95 de 9,77 para 7,54, com economia de 22,45 pontos percentuais. As cenas usaram configurações diferentes. O teste de comprimento total utilizou uma configuração ao longo de todo.

Verificações independentes encontraram alvos perdidos que a busca automática não tinha visto. O clipe HDR10 a 10% em AMD atingiu 6,64/9,39 contra um alvo de 6/9. A Intel repetiu a cena de 70% com a reordenação de B-frame desabilitada no ICQ porque os valores de DTS não eram monotônicos no final do clipe. O recipiente de ensaio aplicou esta salvaguarda. Algumas pesquisas de Intel e NVIDIA atingiram o limite de 90 segundos. Casos ignorados indicam que nenhuma saída válida foi encontrada dentro desse orçamento.

### Resultados completos com o objetivo proposto

**Vídeo de teste 1 · NVIDIA P1000**. Codificado e verificado. Poupança total 68,81%, CQ 24, perda média máxima 3,11 e máxima P95 3,37 em 6 cenas. Ambos os limites foram cumpridos.

**Vídeo de teste 2 · NVIDIA P1000**. Codificado e verificado. Poupança total 35,93%, CQ 20, perda média máxima 6,36 e máxima P95 7,31 em 6 cenas. A cena em 70% excedeu o limite médio de perda de 6 pontos. O otimizador mediu seis posições diferentes e selecionou o CQ 20 com perda máxima de 5,52 pontos. A avaliação independente em 70% encontrou 6,36 pontos. Calibração anterior com CQ 19 atingiu 5,79/6,68 em ambas as cenas exigentes. É um candidato para outro julgamento completo.

Para a Vídeo de teste 3, a reserva de espaço da fila AMD excedeu a capacidade disponível. O otimizador foi executado diretamente no original somente de leitura em seis posições. Todos os três candidatos falharam ambos os limites na terceira posição, que o otimizador testou primeiro. A menor perda média foi de 7,05 e P95 de 11,83. A análise levou 27,6 segundos e o original foi retido.

### Verificação de áudio e legendas

Para o Vídeo de teste 1, as verificações cobriram oito faixas de áudio e três faixas de legendas usando hashes, contagens de pacotes e comparações de timing. A diferença máxima foi de 0 μs. Um diagnóstico independente repetiu a verificação usando microssegundos inteiros.

A saída HDR10 de Vídeo de teste 2 falhou na verificação do temporizador de ponto flutuante. Verificação independente encontrou 546 falsas rejeições em três faixas DTS. Os hashes de pacotes e as contagens foram verificados em cinco faixas de áudio e sete legendas. A diferença máxima em relação ao vídeo foi de exatamente 3.000 μs, dentro do limite de 3 ms. O resultado foi recuperado em fila isolada e os metadados do HDR10 foram validados. A seção 6 descreve a correção inteira de microsegundo.

Em comparação com os testes anteriores NVIDIA Standard, Vídeo de teste 1 economizou 3,62 pontos percentuais a mais com um aumento de 0,30 na perda média máxima. Vídeo de teste 2 economizou 11,24 pontos percentuais menos e reduziu a perda média máxima em 1,40. Esses testes excluíram codificações de comprimento total com o alvo perceptivo anterior.

Os alvos 4K de distância normal permanecem 6/9 para SDR e 7,5/11 para HDR.
