<div class="intro" markdown="1">

# Documentação do HWEncoderX 4

O modo percetual do HWEncoderX ajusta a compressão de cada vídeo ao ecrã e à distância a que o vê. A GPU testa várias definições em cenas do original. O HWEncoderX procura o ficheiro mais pequeno dentro dos limites de qualidade.

[Modo percetual](modo-perceptual.md){ .md-button .md-button--primary }
[Preparar o servidor](guia-hwencoderx.md#preparar-o-servidor){ .md-button }
[Atualizar para o HWEncoderX 4.0](guia-hwencoderx.md#atualizar-para-o-hwencoderx-40){ .md-button }
[Processar o primeiro vídeo](guia-hwencoderx.md#primeiro-trabalho){ .md-button }

</div>

## O que pretende fazer?

<div class="grid cards" markdown="1">

-   **[Converter H.264 em H.265](guia-hwencoderx.md#regras-de-exemplo)**

    Escolha o codec de saída, mantenha a resolução original e selecione as faixas de áudio e legendas.

-   **[Processar uma ISO de Blu-ray ou UHD](guia-hwencoderx.md#imagens-iso)**

    Revise os títulos em um disco não criptografado e veja como o HWEncoderX identifica e organiza episódios.

-   **[Calcule a distância e verifique os limites de qualidade](modo-perceptual.md)**

    Introduza o tamanho do televisor e a distância a partir do sofá para ver o modelo VMAF aplicado.

-   **[Identificar filmes e episódios](guia-hwencoderx.md#catálogo-e-metadados)**

    Configure o TMDB, reveja correspondências e salve metadados e trabalhos de arte ao lado do vídeo.

</div>

## Tarefas comuns

- [Alterar a linguagem de interface e metadados](guia-hwencoderx.md#idiomas)
- [Compare o original e o resultado](guia-hwencoderx.md#comparador)
- [Receber notificações do Telegram](guia-hwencoderx.md#telegram)
- [Resolver problemas na fila e GPU](guia-hwencoderx.md#resolução-de-problemas)

## Resultados dos ensaios

O [relatório de validação](validacion-perfiles-gpu.md) apresenta os resultados de filmes completos e excertos testados em três GPU. Os testes utilizaram NVIDIA Quadro P1000, Intel Alder Lake-P GT1 (UHD Graphics) e AMD Rembrandt Radeon 680M.
