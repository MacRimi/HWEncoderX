# Validação dos perfis de GPU do HWEncoderX

O modo percetual pode escolher uma definição diferente para a mesma cena consoante o ecrã. No vídeo de teste 5, uma amostra reduziu o tamanho em 30,69% e cumpriu os limites de Full HD. Em 4K à distância habitual, a perda média excedeu o limite em 0,52 pontos.

[Modo percetual](modo-perceptual.md)

O banco de testes utilizou três GPU em dois equipamentos. No equipamento principal foram testadas a NVIDIA Quadro P1000 com NVENC e a Intel Alder Lake-P GT1 (UHD Graphics) com Quick Sync. No segundo foi testada a AMD Rembrandt Radeon 680M com VAAPI.

## Hardware e ambiente

| GPU | Motor de codificação | Controlador registado | Ambiente de teste |
| --- | --- | --- | --- |
| NVIDIA Quadro P1000 (Pascal) | NVENC HEVC P6 | nvidia 580.173.02 | LXC, origem e destino em NAS |
| Intel Alder Lake-P GT1 (UHD Graphics) | Quick Sync HEVC (QSV) | i915 | LXC, origem e destino em NAS |
| AMD Rembrandt Radeon 680M | VAAPI HEVC | amdgpu | LXC, origem e destino em armazenamento local |

<span id="fontes-e-configurações"></span>

### Fontes e definições

| Fonte | Formato | Tamanho (GiB) | Resolução | Gama dinâmica | Duração do contentor | Taxa de bits de vídeo original | Faixas de áudio/legendas | Excerto solicitado |
| --- | --- | ---: | --- | --- | ---: | ---: | ---: | --- |
| Vídeo de teste 1 | MKV · HEVC | 91,57 | 3840 × 2160 · 10 bits | SDR | 02:06:50 | 92,13 Mbps | 8 / 3 | 00:31:42 · 15 s |
| Vídeo de teste 2 | MKV · HEVC | 91,46 | 3840 × 2160 · 10 bits | HDR10 | 02:56:47 | 64,20 Mbps | 5 / 7 | 00:44:11 · 15 s |
| Vídeo de teste 3 | MKV · HEVC | 58,43 | 3840 × 2160 · 10 bits | Dolby Vision 8.1 | 01:30:01 | 87,46 Mbps | 3 / 8 | 00:22:30 · 15 s |
| Vídeo de teste 4 | MKV · AVC | 3,59 | 1920 × 1080 · 8 bits | SDR | 01:04:03 | 7,82 Mbps | 2 / 3 | 00:22:31 · 15 s |
| Vídeo de teste 5 | MKV · AVC | 3,40 | 1920 × 960 · 8 bits | SDR | 00:47:50 | 8,89 Mbps | 2 / 3 | 00:11:57 · 15 s |

### Avaliação da qualidade

Cada teste compara fotogramas alinhados. A perda por fotograma é a diferença entre a referência e o resultado, com um mínimo de zero. As tabelas mostram os máximos da média e do P95 por cena. Em 4K foi usado o modelo 3H, exceto nas colunas de 4K próxima, que usam o de 1,5H. A tabela do vídeo de teste 4 corresponde a um ecrã Full HD (3H). A verificação do HDR inclui o sinal de base e um controlo independente dos metadados.

## Resultados dos filmes completos

Sete recompressões no modo Padrão. A poupança total inclui as faixas copiadas, enquanto a poupança de vídeo mede apenas os pacotes de vídeo. As seis janelas de 24 fotogramas situaram-se entre 10% e 85% da duração. Os tempos incluem a leitura e a escrita no NAS ou no disco local.

### Tamanho e taxa de bits

| Vídeo | GPU | Definição Padrão | Original (GiB) | Saída (GiB) | Poupança total | Poupança de vídeo | Vídeo original → saída (Mbps) |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| Vídeo de teste 1 | NVIDIA P1000 | CQ 23 | 91,57 | 31,88 | 65,19% | 73,21% | 92,13 → 24,68 |
| Vídeo de teste 1 | Intel QSV | VBR 20,27 Mbps | 91,57 | 27,95 | 69,47% | 78,02% | 92,13 → 20,25 |
| Vídeo de teste 2 | NVIDIA P1000 | CQ 22 | 91,46 | 48,31 | 47,17% | 55,75% | 64,20 → 28,41 |
| Vídeo de teste 2 | Intel QSV | VBR 32,74 Mbps | 91,46 | 53,33 | 41,69% | 49,26% | 64,20 → 32,57 |
| Vídeo de teste 3 | NVIDIA P1000 | CQ 20 | 58,43 | 40,73 | 30,29% | 32,18% | 87,46 → 59,31 |
| Vídeo de teste 3 | Intel QSV | VBR 69,97 Mbps | 58,43 | 46,74 | 20,01% | 21,27% | 87,46 → 68,86 |
| Vídeo de teste 3 | AMD 680M | VBR 76,96 Mbps | 58,43 | 50,92 | 12,86% | 13,67% | 87,46 → 75,50 |

### Qualidade, integridade e desempenho

| Vídeo | GPU | Média de 6 cenas | Pior média | Pior P95 | Cenas | Faixas (áudio / legendas) | HDR verificado | Tempo total (min) | Velocidade de codificação |
| --- | --- | ---: | ---: | ---: | ---: | --- | --- | ---: | ---: |
| Vídeo de teste 1 | NVIDIA P1000 | 2,46 | 2,81 | 2,98 | 6/6 | 8 / 3 · íntegras | SDR | 64,8 | 2,52× |
| Vídeo de teste 1 | Intel QSV | 2,52 | 2,85 | 3,64 | 6/6 | 8 / 3 · íntegras | SDR | 93,3 | 1,63× |
| Vídeo de teste 2 | NVIDIA P1000 | 4,98 | 7,76 | 9,00 | 6/6 | 5 / 7 · íntegras | Sim · HDR10 | 142,2 | 2,25× |
| Vídeo de teste 2 | Intel QSV | 3,66 | 6,11 | 8,53 | 6/6 | 5 / 7 · íntegras | Sim · HDR10 | 260,8 | 1,14× |
| Vídeo de teste 3 | NVIDIA P1000 | 6,50 | 8,49 | 8,76 | 6/6 | 3 / 8 · íntegras | Sim · Dolby Vision | 200,8 | 2,08× |
| Vídeo de teste 3 | Intel QSV | 5,25 | 7,39 | 9,28 | 6/6 | 3 / 8 · íntegras | Sim · Dolby Vision | 181,5 | 1,22× |
| Vídeo de teste 3 | AMD 680M | 5,73 | 7,42 | 7,73 | 6/6 | 3 / 8 · íntegras | Sim · Dolby Vision | 67,2 | 2,29× |

<span id="perda-por-cena-para-cada-filme"></span>

### Perda por cena em cada filme

Cada célula mostra a perda média / P95 nos mesmos instantes do vídeo.

#### Vídeo de teste 1

| Posição | Tempo (s) | NVIDIA P1000 | Intel QSV |
| --- | ---: | ---: | ---: |
| 10% | 761,010 | 2,32 / 2,61 | 2,33 / 2,77 |
| 25% | 1902,484 | 1,99 / 2,59 | 1,94 / 3,08 |
| 40% | 3043,958 | 2,74 / 2,98 | 2,85 / 3,54 |
| 55% | 4185,431 | 2,50 / 2,73 | 2,81 / 3,62 |
| 70% | 5326,905 | 2,38 / 2,49 | 2,33 / 2,96 |
| 85% | 6468,379 | 2,81 / 2,92 | 2,85 / 3,64 |

#### Vídeo de teste 2

| Posição | Tempo (s) | NVIDIA P1000 | Intel QSV |
| --- | ---: | ---: | ---: |
| 10% | 1060,726 | 5,33 / 7,64 | 4,23 / 8,53 |
| 25% | 2651,774 | 1,76 / 3,68 | 1,05 / 3,28 |
| 40% | 4242,780 | 4,77 / 5,28 | 2,96 / 3,99 |
| 55% | 5833,828 | 5,01 / 6,86 | 3,63 / 4,64 |
| 70% | 7424,876 | 7,76 / 9,00 | 6,11 / 6,75 |
| 85% | 9015,924 | 5,23 / 5,60 | 3,97 / 4,79 |

#### Vídeo de teste 3

| Posição | Tempo (s) | NVIDIA P1000 | Intel QSV | AMD 680M |
| --- | ---: | ---: | ---: | ---: |
| 10% | 540,165 | 8,49 / 8,76 | 7,39 / 9,28 | 7,42 / 7,73 |
| 25% | 1350,391 | 6,69 / 6,82 | 5,39 / 6,91 | 6,15 / 6,95 |
| 40% | 2160,575 | 6,61 / 7,09 | 5,41 / 6,89 | 5,59 / 5,76 |
| 55% | 2970,801 | 6,25 / 6,77 | 5,21 / 6,36 | 5,97 / 6,45 |
| 70% | 3781,027 | 5,57 / 7,37 | 4,30 / 6,31 | 4,72 / 6,04 |
| 85% | 4591,212 | 5,42 / 8,12 | 3,81 / 8,29 | 4,55 / 7,67 |

<span id="comparando-modos-em-clipes-uhd-hevc"></span>

## Comparação dos modos em excertos HEVC UHD

Os resultados dos excertos dizem respeito ao vídeo. CQ, ICQ e QP são escalas próprias de cada motor. VBR indica a taxa de bits pretendida. Nos modos automáticos, a perda é medida como referência. O modo percetual aplica os limites de cada ecrã.

### Vídeo de teste 1 · 4K SDR

| GPU | Modo | Definição testada | Poupança de vídeo | Perda média máxima | P95 | Objetivo percetual |
| --- | --- | --- | ---: | ---: | ---: | --- |
| NVIDIA NVENC | Qualidade | CQ 20 | 60,22% | 1,99 | 2,16 | — |
| NVIDIA NVENC | Padrão | CQ 23 | 73,98% | 2,48 | 2,67 | — |
| NVIDIA NVENC | Compressão | CQ 26 | 84,11% | 3,18 | 3,44 | — |
| NVIDIA NVENC | Percetual | CQ 32 | 94,67% | 5,95 | 6,33 | Cumprido |
| Intel QSV | Qualidade | VBR 30,40 Mbps | 67,74% | 1,84 | 2,45 | — |
| Intel QSV | Padrão | VBR 20,27 Mbps | 78,48% | 2,32 | 2,74 | — |
| Intel QSV | Compressão | VBR 16,58 Mbps | 82,21% | 2,58 | 3,04 | — |
| Intel QSV | Percetual | ICQ 18 | 93,30% | 5,47 | 6,69 | Cumprido |
| AMD VAAPI | Qualidade | QP 15 | 71,52% | 2,51 | 2,57 | — |
| AMD VAAPI | Padrão | QP 18 | 85,72% | 3,38 | 3,50 | — |
| AMD VAAPI | Compressão | QP 22 | 90,57% | 4,39 | 4,64 | — |
| AMD VAAPI | Percetual | QP 25 | 94,01% | 5,67 | 6,01 | Cumprido |

### Vídeo de teste 2 · 4K HDR10

| GPU | Modo | Definição testada | Poupança de vídeo | Perda média máxima | P95 | Objetivo percetual |
| --- | --- | --- | ---: | ---: | ---: | --- |
| NVIDIA NVENC | Qualidade | CQ 18 | 19,90% | 0,61 | 2,46 | — |
| NVIDIA NVENC | Padrão | CQ 22 | 51,10% | 2,03 | 5,04 | — |
| NVIDIA NVENC | Compressão | CQ 24 | 62,93% | 3,51 | 7,86 | — |
| NVIDIA NVENC | Percetual | CQ 25 | 67,23% | 4,36 | 9,48 | Cumprido |
| Intel QSV | Qualidade | VBR 43,65 Mbps | 38,82% | 1,02 | 3,49 | — |
| Intel QSV | Padrão | VBR 32,74 Mbps | 54,18% | 1,75 | 5,65 | — |
| Intel QSV | Compressão | VBR 25,68 Mbps | 64,04% | 3,16 | 8,89 | — |
| Intel QSV | Percetual | ICQ 11 | 71,86% | 4,92 | 9,85 | Cumprido |
| AMD VAAPI | Qualidade | QP 14 | 51,67% | 2,29 | 5,87 | — |
| AMD VAAPI | Padrão | QP 16 | 60,33% | 3,67 | 6,67 | — |
| AMD VAAPI | Compressão | QP 18 | 72,19% | 5,74 | 9,68 | — |
| AMD VAAPI | Percetual | QP 19 | 74,81% | 6,49 | 9,99 | Cumprido |

### Vídeo de teste 3 · 4K DV 8.1

| GPU | Modo | Definição testada | Poupança de vídeo | Perda média máxima | P95 | Objetivo percetual |
| --- | --- | --- | ---: | ---: | ---: | --- |
| NVIDIA NVENC | Qualidade | CQ 18 | 1,75% | 6,66 | 7,19 | — |
| NVIDIA NVENC | Padrão | CQ 20 | 29,19% | 8,34 | 8,84 | — |
| NVIDIA NVENC | Compressão | CQ 22 | 44,57% | 9,27 | 9,90 | — |
| NVIDIA NVENC | Percetual | CQ 19 | 14,44% | 7,34 | 8,05 | Cumprido |
| Intel QSV | Qualidade | VBR 79,59 Mbps | 9,68% | 6,02 | 8,55 | — |
| Intel QSV | Padrão | VBR 69,97 Mbps | 19,91% | 6,76 | 9,65 | — |
| Intel QSV | Compressão | VBR 64,72 Mbps | 26,06% | 7,07 | 9,69 | — |
| Intel QSV | Percetual | VBR 64,72 Mbps | 26,06% | 7,07 | 9,69 | Cumprido |
| AMD VAAPI | Qualidade | VBR 83,96 Mbps | 6,96% | 7,35 | 8,24 | — |
| AMD VAAPI | Padrão | VBR 76,96 Mbps | 12,04% | 7,46 | 8,21 | — |
| AMD VAAPI | Compressão | VBR 64,72 Mbps | 24,41% | 8,60 | 9,44 | — |
| AMD VAAPI | Percetual | VBR 79,22 Mbps | 10,04% | 7,40 | 7,95 | Cumprido |

<span id="configurações-para-as-fontes-de-alta-taxa-testadas"></span>

### Parâmetros aplicados às fontes de alta taxa de bits testadas

Os valores SDR continuam em vigor. A revisão 27 alterou os de HDR10 e Dolby Vision: os atuais constam de [Valores selecionados e comparação com o perfil anterior](#valores-selecionados-e-comparação-com-o-perfil-anterior).

| GPU / sinal | Qualidade | Padrão | Compressão |
| --- | ---: | ---: | ---: |
| NVIDIA SDR | CQ 20 | CQ 23 | CQ 26 |
| NVIDIA HDR10 | CQ 18 | CQ 22 | CQ 24 |
| NVIDIA Dolby Vision | CQ 18 | CQ 20 | CQ 22 |
| Intel SDR | VBR 33% | VBR 22% | VBR 18% |
| Intel HDR10 | VBR 68% | VBR 51% | VBR 40% |
| Intel Dolby Vision | VBR 91% | VBR 80% | VBR 74% |
| AMD SDR | QP 15 | QP 18 | QP 22 |
| AMD HDR10 | QP 14 | QP 16 | QP 18 |
| AMD Dolby Vision | VBR 96% | VBR 88% | VBR 74% |

Os valores da Intel correspondem ao Quick Sync. Ao conservar Dolby Vision em Alder Lake-P com o motor automático, a aplicação prefere VAAPI se esse percurso passar no teste da GPU. Nesse caso, os modos automáticos recomprimem as fontes de alta taxa de bits a partir de QP 16, 18 e 20.

<span id="conversão-hd-avc-para-hevc-vídeo-de-teste-4"></span>

## Conversão de AVC HD para HEVC · Vídeo de teste 4

| GPU | Modo | Valor | Poupança de vídeo | Perda média máxima | P95 | Objetivo percetual |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| NVIDIA P1000 | Qualidade | CQ 25 | 12,42% | 7,81 | 8,04 | — |
| NVIDIA P1000 | Padrão | CQ 26 | 23,29% | 8,27 | 8,91 | — |
| NVIDIA P1000 | Compressão | CQ 29 | 54,91% | 10,40 | 10,71 | — |
| NVIDIA P1000 | Percetual | CQ 25 | 12,42% | 7,81 | 8,04 | Não cumprido |
| Intel QSV | Qualidade | ICQ 13 | 36,95% | 8,68 | 10,12 | — |
| Intel QSV | Padrão | ICQ 14 | 48,76% | 9,27 | 10,43 | — |
| Intel QSV | Compressão | ICQ 16 | 63,95% | 10,76 | 12,13 | — |
| Intel QSV | Percetual | ICQ 11 | 8,55% | 7,53 | 9,52 | Não cumprido |
| AMD 680M | Qualidade | QP 17 | 4,64% | 7,22 | 7,82 | — |
| AMD 680M | Padrão | QP 18 | 51,72% | 8,97 | 9,41 | — |
| AMD 680M | Compressão | QP 20 | 61,01% | 9,84 | 10,34 | — |
| AMD 680M | Percetual | QP 17 | 4,64% | 7,22 | 7,82 | Não cumprido |

<span id="avaliação-perceptiva-do-conteúdo-hd-em-monitores-4k"></span>

## Avaliação percetual de conteúdos HD em ecrãs 4K

As mesmas 18 codificações foram avaliadas em duas janelas de 24 fotogramas para cada ecrã. No vídeo 5 com Intel ICQ 14, a média passou de 3,40 em Full HD para 6,52 em 4K à distância habitual.

| Vídeo | GPU | Definição fixa | Poupança na amostra | Full HD média/P95 | 4K habitual média/P95 | 4K próxima média/P95 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Vídeo de teste 4 | NVIDIA P1000 | 24 | -1,61% | 7,26/7,73 | 9,43/9,76 | 12,49/12,77 |
| Vídeo de teste 4 | NVIDIA P1000 | 25 | 12,42% | 7,81/8,04 | 10,19/10,37 | 13,74/14,19 |
| Vídeo de teste 4 | NVIDIA P1000 | 26 | 23,29% | 8,27/8,91 | 10,80/11,50 | 14,43/15,20 |
| Vídeo de teste 4 | Intel QSV | 11 | 8,55% | 7,53/9,52 | 9,64/12,49 | 12,22/14,89 |
| Vídeo de teste 4 | Intel QSV | 13 | 36,95% | 8,68/10,12 | 11,16/13,60 | 14,33/16,63 |
| Vídeo de teste 4 | Intel QSV | 14 | 48,76% | 9,27/10,43 | 12,07/14,13 | 15,58/17,72 |
| Vídeo de teste 4 | AMD 680M | 16 | -7,55% | 6,26/6,58 | 7,76/7,98 | 10,36/10,92 |
| Vídeo de teste 4 | AMD 680M | 17 | 4,64% | 7,22/7,82 | 8,83/9,20 | 11,64/11,84 |
| Vídeo de teste 4 | AMD 680M | 18 | 51,72% | 8,97/9,41 | 11,53/12,35 | 14,98/15,26 |
| Vídeo de teste 5 | NVIDIA P1000 | 23 | 7,83% | 3,84/4,31 | 7,28/7,57 | 7,16/7,56 |
| Vídeo de teste 5 | NVIDIA P1000 | 24 | 21,74% | 4,22/4,48 | 7,81/8,54 | 7,85/8,14 |
| Vídeo de teste 5 | NVIDIA P1000 | 26 | 44,82% | 5,00/5,23 | 8,84/9,44 | 9,33/9,98 |
| Vídeo de teste 5 | Intel QSV | 12 | -5,52% | 2,72/3,57 | 5,61/7,03 | 4,58/6,04 |
| Vídeo de teste 5 | Intel QSV | 14 | 30,69% | 3,40/4,30 | 6,52/7,63 | 5,89/7,16 |
| Vídeo de teste 5 | Intel QSV | 16 | 56,56% | 4,24/5,15 | 7,53/8,78 | 7,26/8,46 |
| Vídeo de teste 5 | AMD 680M | 16 | -25,06% | 2,77/3,07 | 5,70/6,21 | 4,79/5,08 |
| Vídeo de teste 5 | AMD 680M | 17 | -6,59% | 3,21/3,51 | 6,26/6,73 | 5,67/5,99 |
| Vídeo de teste 5 | AMD 680M | 18 | 46,18% | 4,02/4,42 | 7,32/7,54 | 7,06/7,38 |

<span id="validação-da-pesquisa-perceptiva"></span>

### Validação da pesquisa percetual

Das 18 pesquisas, apenas uma cumpriu ambos os limites e reduziu o tamanho. Manter o original indica que a pesquisa não encontrou uma alternativa válida no tempo disponível.

| Vídeo | GPU | Ecrã | Resultado | Tempo de análise |
| --- | --- | --- | --- | ---: |
| Vídeo de teste 5 | NVIDIA P1000 | Full HD | Manter o original | 18,5 s |
| Vídeo de teste 5 | NVIDIA P1000 | 4K habitual | Manter o original | 26,9 s |
| Vídeo de teste 5 | NVIDIA P1000 | 4K próxima | Manter o original | 31,1 s |
| Vídeo de teste 5 | Intel QSV | Full HD | Poupança de 30,69% | 12,5 s |
| Vídeo de teste 5 | Intel QSV | 4K habitual | Manter o original | 24,3 s |
| Vídeo de teste 5 | Intel QSV | 4K próxima | Manter o original | 32,5 s |
| Vídeo de teste 4 | NVIDIA P1000 | Full HD | Manter o original | 18,7 s |
| Vídeo de teste 4 | NVIDIA P1000 | 4K habitual | Manter o original | 29,0 s |
| Vídeo de teste 4 | NVIDIA P1000 | 4K próxima | Manter o original | 34,7 s |
| Vídeo de teste 4 | Intel QSV | Full HD | Manter o original | 30,9 s |
| Vídeo de teste 4 | Intel QSV | 4K habitual | Manter o original | 40,1 s |
| Vídeo de teste 4 | Intel QSV | 4K próxima | Manter o original | 48,9 s |
| Vídeo de teste 5 | AMD 680M | Full HD | Manter o original | 11,4 s |
| Vídeo de teste 5 | AMD 680M | 4K habitual | Manter o original | 23,3 s |
| Vídeo de teste 5 | AMD 680M | 4K próxima | Manter o original | 35,7 s |
| Vídeo de teste 4 | AMD 680M | Full HD | Manter o original | 15,5 s |
| Vídeo de teste 4 | AMD 680M | 4K habitual | Manter o original | 28,6 s |
| Vídeo de teste 4 | AMD 680M | 4K próxima | Manter o original | 35,4 s |

## Segunda calibração HDR10 e Dolby Vision · revisão 27

A revisão 27 compara as definições anteriores e as novas em excertos HDR10 e Dolby Vision. Os resultados dos vídeos completos correspondem aos perfis anteriores. A poupança agregada refere-se aos bytes de vídeo.

<span id="configurações-selecionadas-e-comparação-com-o-perfil-anterior"></span>

### Valores selecionados e comparação com o perfil anterior

| Sinal | GPU | Modo | Definição anterior → nova | Poupança de vídeo | Perda média máxima | P95 máximo |
| --- | --- | --- | --- | ---: | ---: | ---: |
| HDR10 | NVIDIA P1000 | Qualidade | CQ 18 → CQ 18 | 20,73 → 20,73% | 5,18 → 5,18 | 5,96 → 5,96 |
| HDR10 | NVIDIA P1000 | Padrão | CQ 22 → CQ 19 | 54,44 → 30,80% | 7,79 → 5,79 | 9,07 → 6,68 |
| HDR10 | NVIDIA P1000 | Compressão | CQ 24 → CQ 21 | 66,93 → 47,51% | 8,74 → 7,13 | 10,64 → 8,08 |
| HDR10 | Intel QSV | Qualidade | VBR 68% → VBR 68% | 35,75 → 35,75% | 5,51 → 5,51 | 5,84 → 5,84 |
| HDR10 | Intel QSV | Padrão | VBR 51% → VBR 60% | 51,67 → 43,18% | 6,11 → 5,81 | 6,40 → 6,39 |
| HDR10 | Intel QSV | Compressão | VBR 40% → VBR 40% | 62,12 → 62,12% | 6,86 → 6,86 | 7,36 → 7,36 |
| HDR10 | AMD 680M | Qualidade | QP 14 → QP 8 | 67,31 → 17,63% | 9,03 → 4,84 | 10,07 → 5,72 |
| HDR10 | AMD 680M | Padrão | QP 16 → QP 10 | 75,69 → 37,65% | 10,70 → 5,98 | 11,91 → 7,08 |
| HDR10 | AMD 680M | Compressão | QP 18 → QP 11 | 86,36 → 47,71% | 12,73 → 6,96 | 13,44 → 8,30 |
| Dolby Vision | NVIDIA P1000 | Qualidade | CQ 18 → CQ 18 | 8,54 → 8,54% | 9,92 → 9,92 | 12,17 → 12,17 |
| Dolby Vision | NVIDIA P1000 | Padrão | CQ 20 → CQ 19 | 29,97 → 21,39% | 11,36 → 10,34 | 13,86 → 12,37 |
| Dolby Vision | NVIDIA P1000 | Compressão | CQ 22 → CQ 20 | 48,61 → 29,97% | 13,52 → 11,36 | 16,20 → 13,86 |
| Dolby Vision | Intel QSV | Qualidade | VBR 91% → VBR 91% | 9,60 → 9,60% | 8,89 → 8,89 | 10,64 → 10,64 |
| Dolby Vision | Intel QSV | Padrão | VBR 80% → VBR 85% | 20,07 → 15,23% | 9,63 → 9,00 | 11,93 → 10,54 |
| Dolby Vision | Intel QSV | Compressão | VBR 74% → VBR 80% | 25,90 → 20,07% | 10,15 → 9,63 | 13,89 → 11,93 |
| Dolby Vision | AMD 680M | Qualidade | VBR 96% → VBR 96% | 6,17 → 6,17% | 9,33 → 9,33 | 11,06 → 11,06 |
| Dolby Vision | AMD 680M | Padrão | VBR 88% → VBR 90% | 13,86 → 11,90% | 10,06 → 9,85 | 12,18 → 11,78 |
| Dolby Vision | AMD 680M | Compressão | VBR 74% → VBR 80% | 27,72 → 21,46% | 11,30 → 10,78 | 13,27 → 13,34 |

<span id="resultados-da-segunda-calibração"></span>

### Tabela completa de resultados da segunda calibração

| Sinal | GPU | Definição | Poupança agregada | Perda média máxima | P95 máximo |
| --- | --- | --- | ---: | ---: | ---: |
| HDR10 | NVIDIA P1000 | CQ 18 | 20,73% | 5,18 | 5,96 |
| HDR10 | NVIDIA P1000 | CQ 19 | 30,80% | 5,79 | 6,68 |
| HDR10 | NVIDIA P1000 | CQ 20 | 41,65% | 6,34 | 7,28 |
| HDR10 | NVIDIA P1000 | CQ 21 | 47,51% | 7,13 | 8,08 |
| HDR10 | NVIDIA P1000 | CQ 22 | 54,44% | 7,79 | 9,07 |
| HDR10 | NVIDIA P1000 | CQ 23 | 60,70% | 8,01 | 9,54 |
| HDR10 | NVIDIA P1000 | CQ 24 | 66,93% | 8,74 | 10,64 |
| HDR10 | Intel QSV | VBR 40% | 62,12% | 6,86 | 7,36 |
| HDR10 | Intel QSV | VBR 51% | 51,67% | 6,11 | 6,40 |
| HDR10 | Intel QSV | VBR 54% | 48,80% | 6,11 | 6,50 |
| HDR10 | Intel QSV | VBR 58% | 45,07% | 5,98 | 6,40 |
| HDR10 | Intel QSV | VBR 60% | 43,18% | 5,81 | 6,39 |
| HDR10 | Intel QSV | VBR 68% | 35,75% | 5,51 | 5,84 |
| HDR10 | AMD 680M | QP 8 | 17,63% | 4,84 | 5,72 |
| HDR10 | AMD 680M | QP 9 | 26,16% | 5,31 | 6,20 |
| HDR10 | AMD 680M | QP 10 | 37,65% | 5,98 | 7,08 |
| HDR10 | AMD 680M | QP 11 | 47,71% | 6,96 | 8,30 |
| HDR10 | AMD 680M | QP 12 | 53,46% | 7,55 | 8,61 |
| HDR10 | AMD 680M | QP 13 | 60,31% | 8,28 | 9,39 |
| HDR10 | AMD 680M | QP 14 | 67,31% | 9,03 | 10,07 |
| HDR10 | AMD 680M | QP 15 | 71,40% | 9,71 | 10,91 |
| HDR10 | AMD 680M | QP 16 | 75,69% | 10,70 | 11,91 |
| HDR10 | AMD 680M | QP 17 | 78,58% | 11,74 | 12,28 |
| HDR10 | AMD 680M | QP 18 | 86,36% | 12,73 | 13,44 |
| Dolby Vision | NVIDIA P1000 | CQ 18 | 8,54% | 9,92 | 12,17 |
| Dolby Vision | NVIDIA P1000 | CQ 19 | 21,39% | 10,34 | 12,37 |
| Dolby Vision | NVIDIA P1000 | CQ 20 | 29,97% | 11,36 | 13,86 |
| Dolby Vision | NVIDIA P1000 | CQ 21 | 39,34% | 12,62 | 15,18 |
| Dolby Vision | NVIDIA P1000 | CQ 22 | 48,61% | 13,52 | 16,20 |
| Dolby Vision | Intel QSV | VBR 74% | 25,90% | 10,15 | 13,89 |
| Dolby Vision | Intel QSV | VBR 78% | 21,90% | 9,68 | 12,00 |
| Dolby Vision | Intel QSV | VBR 80% | 20,07% | 9,63 | 11,93 |
| Dolby Vision | Intel QSV | VBR 85% | 15,23% | 9,00 | 10,54 |
| Dolby Vision | Intel QSV | VBR 88% | 12,36% | 9,26 | 11,38 |
| Dolby Vision | Intel QSV | VBR 91% | 9,60% | 8,89 | 10,64 |
| Dolby Vision | AMD 680M | VBR 74% | 27,72% | 11,30 | 13,27 |
| Dolby Vision | AMD 680M | VBR 80% | 21,46% | 10,78 | 13,34 |
| Dolby Vision | AMD 680M | VBR 88% | 13,86% | 10,06 | 12,18 |
| Dolby Vision | AMD 680M | VBR 90% | 11,90% | 9,85 | 11,78 |
| Dolby Vision | AMD 680M | VBR 92% | 9,82% | 9,82 | 11,98 |
| Dolby Vision | AMD 680M | VBR 96% | 6,17% | 9,33 | 11,06 |

<span id="comparação-de-alvos-perceptivos-para-4k-à-distância-normal-de-visualização"></span>

## Comparação de objetivos percetuais em 4K à distância habitual

Os limites atuais de 4K à distância habitual (6/9 em SDR e 7,5/11 em HDR) foram comparados com limites mais exigentes (4,5/7 e 6/9). Cada célula combina a poupança de vídeo do excerto e a perda média máxima / P95 máximo.

| Vídeo | GPU | 6/9 · 7,5/11 · poupança e perda média/P95 | 4,5/7 · 6/9 · poupança e perda média/P95 |
| --- | --- | --- | --- |
| Vídeo de teste 1 | NVIDIA P1000 | 94,67% · 5,95/6,33 | 91,04% · 4,34/4,41 |
| Vídeo de teste 1 | Intel QSV | 93,30% · 5,47/6,69 | 88,69% · 4,22/5,27 |
| Vídeo de teste 1 | AMD 680M | 94,01% · 5,67/6,01 | 90,57% · 4,39/4,64 |
| Vídeo de teste 2 | NVIDIA P1000 | 59,61% · 7,20/9,77 | 37,16% · 5,34/7,54 |
| Vídeo de teste 2 | Intel QSV | 61,33% · 7,96/11,90 (rejeitado) | Manter o original |
| Vídeo de teste 2 | AMD 680M | 64,03% · 8,83/11,91 (rejeitado) | 48,37% · 6,64/9,39 (rejeitado) |
| Vídeo de teste 3 | NVIDIA P1000 | Manter o original | Manter o original |
| Vídeo de teste 3 | Intel QSV | Manter o original | Manter o original |
| Vídeo de teste 3 | AMD 680M | Manter o original | Manter o original |

Em dois vídeos completos com NVIDIA e os limites mais exigentes, o vídeo 1 poupou 68,81% (3,11/3,37) e o vídeo 2 poupou 35,93% (6,36/7,31). No segundo, uma verificação independente aos 70% da duração excedeu o limite médio de 6 pontos.

As medições descrevem as cenas analisadas. Uma avaliação noutras posições pode detetar perdas diferentes. A poupança de uma amostra também não permite prever o tamanho final.
