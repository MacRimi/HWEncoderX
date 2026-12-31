<div class="intro" markdown="1">

<div class="intro-feature" markdown="1">

O HWEncoderX converte e recomprime vídeos com a GPU do servidor. O modo percetual usa o VMAF para comparar cenas do original com as versões comprimidas e procura a maior poupança que respeita os limites de qualidade para o ecrã e a distância de visualização.

[Modo percetual](modo-perceptual.md){ .md-button .md-button--primary }

</div>

<div class="intro-links" markdown="1">

- [Preparar o servidor](guia-hwencoderx.md#preparar-o-servidor)
- [Processar o primeiro vídeo](guia-hwencoderx.md#processar-o-primeiro-vídeo)
- [Atualizar o HWEncoderX](guia-hwencoderx.md#atualizar-o-hwencoderx)

</div>

</div>

## O que pretende fazer?

<div class="grid cards" markdown="1">

-   **[Converter de H.264 para H.265](guia-hwencoderx.md#exemplos-de-regras)**

    Escolher o codec de saída, manter a resolução original e selecionar as faixas de áudio e as legendas.

-   **[Trabalhar com várias GPU](guia-hwencoderx.md#várias-gpu-em-simultâneo)**

    Converter um vídeo em cada placa, reservar uma para outra aplicação e escolher as que cada regra utiliza.

-   **[Controlar a fila](guia-hwencoderx.md#fila-de-trabalhos)**

    Analisar a pasta, pausar, cancelar o que está em espera e repetir os trabalhos falhados.

-   **[Calcular a distância e os limites de qualidade](modo-perceptual.md)**

    Indicar as polegadas do televisor e a distância a partir do sofá para saber que modelo VMAF se aplica.

-   **[Processar uma ISO de Blu-ray ou UHD](guia-hwencoderx.md#imagens-iso)**

    Escolher os títulos de um disco não cifrado e identificar os episódios de uma série.

-   **[Identificar filmes e episódios](guia-hwencoderx.md#catálogo-e-metadados)**

    Consultar o TMDB, rever as correspondências e guardar as fichas e as capas junto do vídeo.

</div>

## Perguntas frequentes

- [Dar permissões às pastas](guia-hwencoderx.md#permissões-das-pastas)
- [Saber por que motivo um vídeo é ignorado](guia-hwencoderx.md#vídeos-ignorados)
- [Comparar o original e o resultado](guia-hwencoderx.md#comparador)
- [Receber notificações do Telegram](guia-hwencoderx.md#telegram)
- [Mudar o idioma da interface e das fichas](guia-hwencoderx.md#idiomas)
- [Resolver ocorrências](guia-hwencoderx.md#resolução-de-problemas)

## Resultados dos testes

O [relatório de validação](validacion-perfiles-gpu.md) reúne os resultados de filmes completos e excertos em três GPU: uma NVIDIA Quadro P1000, uma Intel Alder Lake-P GT1 (UHD Graphics) e uma AMD Rembrandt Radeon 680M.
