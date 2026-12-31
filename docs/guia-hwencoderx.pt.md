# HWEncoderX · Guia de usuário e administrador

HWEncoderX processa vídeos e imagens Blu-ray ou UHD ISO na pasta de entrada. Ele mantém o original, verifica o resultado e armazena-o na pasta de saída. Use o navegador para gerenciar a fila e revisar vídeos processados.

[Preparar o servidor](#preparar-o-servidor) · [Atualizar o HWEncoderX](#atualizar-o-hwencoderx) · [Idiomas](#idiomas) · [Regras de conversão](#regras-de-conversão) · [Qualidade e tamanho](#qualidade-e-tamanho) · [Imagens ISO](#imagens-iso) · [Catálogo e metadados](#catálogo-e-metadados) · [Resolução de problemas](#resolução-de-problemas)

## Preparar o servidor

O HWEncoderX está disponível para Linux amd64 no [Docker Hub](https://hub.docker.com/r/macrimi/hwencoderx) e no [GitHub Container Registry](https://github.com/MacRimi/HWEncoderX/pkgs/container/hwencoderx). Use o Docker Compose ou instale um LXC nativo com o **OCI manager Apps do ProxMenux** no Proxmox VE 9.1 ou posterior.

Os dois registos publicam a mesma imagem. Os exemplos usam `macrimi/hwencoderx:latest`. Para usar o GitHub, substitua por `ghcr.io/macrimi/hwencoderx:latest`. A interface web inicia sem GPU e permite consultar ficheiros e alterar as definições. Para processar vídeos, precisa de uma GPU compatível. Se usar um NAS, confirme a montagem antes de iniciar.

No primeiro arranque, o HWEncoderX cria a conta `admin` com a palavra-passe definida em `HWENCODERX_ADMIN_PASSWORD`. Use entre 8 e 256 caracteres. Pode gerar uma palavra-passe com `openssl rand -hex 32`.

| Função | Caminho no contentor | Exemplo no servidor |
| --- | --- | --- |
| Originais | `/input`, somente leitura | `./data/input` |
| Resultados | `/output`, leitura e escrita | `./data/output` |
| Configuração, fila e cache | `/config`, leitura e escrita | `./data/config` |

O utilizador da aplicação (UID 10001) precisa de acesso à GPU e das permissões indicadas na tabela. Mantenha `/config` ao atualizar. Contém a fila em `/config/queue.sqlite3`, as credenciais em `/config/providers.json` e as imagens em `/config/artwork`.

### Docker Compose

Na pasta do projeto, copie [.env.example](https://github.com/MacRimi/HWEncoderX/blob/main/.env.example) para `.env`. Defina `HWENCODERX_ADMIN_PASSWORD`, `INPUT_PATH`, `OUTPUT_PATH` e `HWENCODERX_IMAGE=macrimi/hwencoderx:latest`. Para aceder a partir de outro dispositivo, defina `BIND_ADDRESS` com o endereço IP local do servidor.

Para Intel ou AMD, adicione `COMPOSE_FILE=compose.yaml:compose.dri.yaml` ao `.env` e defina os grupos video e render. Para iniciar apenas a interface web, utilize a configuração base.

```bash
docker compose pull
docker compose up -d --no-build
```

Para NVIDIA, configure o NVIDIA Container Toolkit, o ambiente de execução NVIDIA e a especificação CDI no anfitrião. Inclua [compose.nvidia.yaml](https://github.com/MacRimi/HWEncoderX/blob/main/compose.nvidia.yaml).

```bash
docker compose -f compose.yaml -f compose.nvidia.yaml pull
docker compose -f compose.yaml -f compose.nvidia.yaml up -d --no-build
```

### ProxMenux · OCI manager Apps

No nó Proxmox, abra o [OCI manager Apps](https://proxmenux.com/pt/docs/oci-manager/) e escolha instalar uma imagem fora do catálogo. Selecione a opção para colar um ficheiro Compose no terminal, cole este bloco e prima Ctrl+D.

```yaml
services:
  hwencoderx:
    image: macrimi/hwencoderx:latest
    user: "10001:10001"
    ports:
      - "8098:8098"
    environment:
      HWENCODERX_ADMIN_PASSWORD: ${HWENCODERX_ADMIN_PASSWORD}
```

1. Deixe o caminho de `.env` em branco e introduza a palavra-passe inicial quando o assistente pedir `HWENCODERX_ADMIN_PASSWORD`. Escolha a **instalação avançada**.
2. Em **caminhos adicionais**, monte as pastas do nó em `/input` e `/output`. Defina `/input` como só de leitura. Crie um volume persistente para `/config`.
3. Para iniciar apenas a interface web, ignore a atribuição de dispositivos. Em [dispositivos](https://proxmenux.com/pt/docs/oci-manager/hardware/), adicione o nó de renderização Intel ou AMD (por exemplo, `/dev/dri/renderD128`) ou selecione o ambiente NVIDIA com as bibliotecas do controlador do anfitrião. Reveja as permissões antes de criar o contentor LXC.

No navegador, abra a porta `8098` no endereço `BIND_ADDRESS` para Docker ou no IP do LXC para ProxMenux. Inicie sessão e verifique a GPU na secção de aceleração GPU. Para aceder de fora da rede local, use HTTPS com um proxy inverso.

### Administradores

Inicie sessão como `admin` com a palavra-passe inicial. Em **Definições → Administradores**, selecione **Alterar palavra-passe** junto ao seu nome, introduza a nova palavra-passe duas vezes e guarde. Todas as sessões dessa conta serão encerradas. Inicie sessão com a nova palavra-passe.

Pode adicionar administradores e eliminar outras contas. Use **Terminar sessão** no menu lateral. Os hashes das palavras-passe ficam em `/config/admins.json`. Após a criação do ficheiro, pode retirar a palavra-passe inicial de `.env`.

## Atualizar o HWEncoderX

<span id="atualizar-para-o-hwencoderx-40"></span>

Para continuar a usar a versão 3, defina `macrimi/hwencoderx:3.0` na configuração anterior.

### A partir da versão 3

1. Se usar `latest`, suspenda as atualizações automáticas. Guarde o ficheiro Compose ou o comando de arranque anterior e anote os caminhos de `/input` e `/output`. Aguarde a conclusão do trabalho em curso e pare a v3. `docker compose stop` (Compose) · `docker stop hwencoderx` (Docker).
2. Instale a 4.0 numa nova pasta seguindo [Preparar o servidor](#preparar-o-servidor). Monte os originais em `/input` em modo de só leitura. Escolha uma pasta de saída separada, fora da pasta de entrada. Se os caminhos coincidiam, mantenha as cópias `_HEVC` fora da entrada para evitar processá-las novamente.
3. Crie um volume persistente para `/config` e defina a palavra-passe inicial em `HWENCODERX_ADMIN_PASSWORD`. Com Compose, use os ficheiros da 4.0 e defina `HWENCODERX_IMAGE=macrimi/hwencoderx:latest` em `.env`. Com [`docker run`](https://github.com/MacRimi/HWEncoderX#docker-run), escolha outro nome, como `hwencoderx-v4`, para manter o contentor anterior.
4. Inicie sessão na porta `8098` e verifique a GPU. Volte a criar as regras no **perfil de conversão** e configure o Telegram nas **definições**. Teste um vídeo antes de ativar o modo automático.

Para voltar à v3, pare a 4.0 e reinicie o contentor anterior com `docker compose start` no projeto original ou com `docker start hwencoderx` se usou esse nome.

### A partir de uma imagem 4.0 anterior

Aguarde a conclusão dos trabalhos, pare o serviço e faça uma cópia de `/config`. Mantenha as montagens e as definições da GPU. Se `/config/admins.json` existir, mantenha as contas. Se usava a chave partilhada, substitua `HWENCODERX_TOKEN` por `HWENCODERX_ADMIN_PASSWORD` e defina uma nova palavra-passe antes de iniciar.

Use os ficheiros Compose atualizados e repita os comandos de transferência e arranque de [Preparar o servidor](#preparar-o-servidor). Com `docker run`, recrie o contentor com as mesmas montagens. No ProxMenux, edite o ambiente do LXC antes de atualizar a imagem.

## Idiomas

Use o seletor na parte superior direita para alterar a linguagem da interface sem recarregar. O menu destaca a linguagem ativa. Use as setas para navegar, Enter para confirmar e Escapar para fechar. Datas, separadores decimais, nomes de países e nomes de línguas também se adaptam. O navegador lembra-se da escolha. Na sua primeira visita, o HWEncoderX utiliza o primeiro idioma de navegador suportado e volta para o espanhol.

| Língua | Código da interface | Localização do TMDB |
| --- | --- | --- |
| Español | es | es-ES |
| English | en | en-US |
| Deutsch | de | de-DE |
| Français | fr | fr-FR |
| Italiano | it | it-IT |
| Português | pt | pt-PT |
| Slovenčina | sk | sk-SK |
| Svenska | sv | sv-SE |

### O que muda quando você seleciona um idioma

- **Interface.** Menus, controles e mensagens mudam quando as traduções estão disponíveis. Arquivo, regras e nomes de dispositivos são dados. Ferramentas externas podem retornar mensagens técnicas em sua língua original.
- **Processado.** As pesquisas e metadados do TMDB usam o idioma do navegador. A biblioteca obtém correspondências confirmadas pelo ID do TMDB. Você pode ver o registro salvo enquanto a tradução é carregada. A cache evita consultas repetidas na atualização.
- **Novas tarefas.** Seleções manuais e varreduras de navegador usam o idioma selecionado quando você adiciona o trabalho. As varreduras automáticas usam o idioma ativo quando você ativa o modo automático. Novos registros confirmados usam o idioma da consulta.
- **Os ficheiros existentes.** A alteração da interface preserva os caminhos, as correspondências confirmadas, os ficheiros NFO e as obras de arte. Dois navegadores podem mostrar títulos diferentes para o mesmo filme. Os metadados pessoais e os ficheiros NFO locais mantêm o texto original.
- **Áudio e legendas.** Cada regra seleciona estas faixas separadamente. Você pode usar a interface em inglês e manter apenas áudio espanhol.

Se o TMDB não tiver uma tradução, o registro pode mostrar o título original, uma descrição vazia ou dados existentes. A disponibilidade varia por filme e episódio.

## Primeiro trabalho

1. Abra a aceleração da GPU e verifique se o cartão está pronto. Use a opção Verificar a GPU para repetir os testes após atualizar o driver ou a imagem.
2. No perfil de conversão, crie uma regra e selecione os formatos de entrada e codecs. Defina a operação, qualidade e faixas.
3. Vá para Arquivos e selecione Atualizar. Abra um vídeo para rever seus detalhes. Use as configurações de Teste para comparar um clipe ou Processo para filar o arquivo.
4. Siga o trabalho em Atividade. Quando terminar, abra a linha em Concluído para ver os detalhes de registro e processamento.
5. Em Processado, reveja o resultado, economia e status de identificação. Baixe o arquivo ou inicie uma nova versão.

Analisar a pasta nas filas de Atividade arquivos elegíveis. Atualizar nos arquivos atualiza o inventário. Verificação automática do modo para novos arquivos a cada 30 segundos. Desligar isso para novas varreduras e permite que as tarefas em fila de espera terminem.

A fila agrupa trabalhos em Active, Completed, Issues and Skipped. Os problemas mostram erros e cancelamentos. O Skiped inclui arquivos excluídos por regras ou critérios de economia.

## Regras de conversão

As regras activas são executadas de cima para baixo. A primeira regra correspondente ao formato de entrada, codec, faixa dinâmica, tamanho e limites de taxa de bits aplica-se. Se nenhum corresponder, o HWEncoderX usa o perfil padrão ou ignora o arquivo de acordo com sua preferência.

| Operação | Resultado | Exemplo |
| --- | --- | --- |
| Converter vídeo | Codifique com o codec selecionado e configure filtros, resolução e cor | H.264 a H.265 |
| Recomprimir o vídeo | Recodificar com as propriedades originais do codec e do vídeo | HEVC 4K a HEVC 4K |
| Manter o vídeo | Copie o vídeo com as faixas e o recipiente selecionados | Remover faixas de áudio indesejadas de um arquivo MKV |

### Regras de exemplo

| Regra | Entrada | Operação |
| --- | --- | --- |
| H.264 a H.265 | MKV com H.264 | Converter para HEVC em MKV na resolução original |
| Blu-ray AVC | ISO com H.264 | Converter para HEVC em MKV com áudio e legendas selecionados |
| UHD | ISO ou MKV com HEVC | Recomprimir e preservar o alcance dinâmico |
| Escolher idiomas | MKV com o codec que deseja manter | Manter as faixas de vídeo e filtro |

Defina a resolução de saída em Converter vídeo. Mantenha original preserva as dimensões do vídeo. Limites de resolução respeitam a proporção de aspecto. Para o material entrelaçado, verifique desentrelaçamento e teste um clipe antes de processar a série.

### Faixas e contentores

MKV suporta mais tipos de áudio e legendas. Uma pista MP4 incompatível pode exigir MKV. HWEncoderX copia faixas selecionadas em seus codecs originais. Se um filtro remove todas as faixas de áudio válidas, o aplicativo pede que você reveja a seleção.

Cada faixa é filtrada pela sua língua declarada. As faixas com uma língua desconhecida são mantidas. Você pode adicionar códigos de linguagem no perfil. Se o áudio padrão estiver excluído, o primeiro áudio retido com uma língua conhecida pode tornar- se o padrão.

## Qualidade e tamanho

**Automatic · Standard usa os valores iniciais para o tipo de codificador e vídeo**. Priorizar a qualidade favorece detalhes. Priorizar a compressão busca maiores economias. Manual permite que você escolha o valor do codificador. O mesmo número tem significados diferentes em Intel QSV, NVIDIA NVENC e AMD VAAPI.

As economias dependem do material, compressão anterior, GPU e faixas retidas. Para comparar os resultados, use uma cena representativa da mesma fonte.

### Modo percetual

O modo percetual do HWEncoderX usa o VMAF para adaptar a conversão ou a recompressão de cada vídeo ao ecrã e à distância a que o vê. A GPU codifica cenas do original com várias definições. O motor de codificação compara as amostras e procura a definição que poupa mais espaço dentro dos limites de qualidade.

**[Calcule a distância e verifique os limites de qualidade](modo-perceptual.md)**

Se nenhuma definição reduzir o vídeo H.265 dentro dos limites de qualidade, o HWEncoderX verifica o filtro de áudio. Se o filtro remover faixas, copia o vídeo original e guarda as faixas selecionadas apenas se o ficheiro final for menor. Se mantiver todas as faixas de áudio, ignora a tarefa.

### Alvos de compressão

- **Redução de taxa de bits original.** Uma redução de 25% em um vídeo de 20 Mbps define um alvo de vídeo de 15 Mbps.
- **Taxa de bits média máxima.** Defina um alvo de vídeo em Mbps.
- **Tamanho total máximo.** Inclui vídeo, faixas retidas e o recipiente.

O motor mede o resultado e regista se o objetivo foi atingido. Para vídeos individuais, descarta o resultado se o tamanho ou a taxa de bits do vídeo aumentar. O modo percetual também exige um ficheiro mais pequeno e a qualidade pretendida nas amostras. Os títulos ISO seguem as regras da secção seguinte.

### Comparador

Abra um vídeo em Arquivos e selecione as configurações de Teste. Escolha a cena, duração e operação. Ambas as versões usam o mesmo clipe somente de vídeo. O corte pode se alinhar com os quadros de chaves. Compare quadros, reproduza os clipes ou baixe- os. As economias para uma amostra podem diferir do filme completo.

## Imagens ISO

1. Coloque o Blu-ray ou UHD ISO na pasta de entrada e habilite o ISO na regra aplicável.

    !!! note "Nota"
        **HWEncoderX** só aceita imagens ISO não cifradas. Não decifra discos nem remove proteções contra cópia.

2. Selecione os codecs de entrada a aceitar. Uma ISO HEVC requer uma regra aceitando HEVC.
3. Abra a ISO não criptografada em Arquivos. Reveja os títulos, áudio e legendas sugeridos. Você também pode mostrar todos os títulos e escolher quais processar.
4. Selecione o processo usando o perfil. A digitalização automática seleciona títulos sugeridos que correspondem aos codecs habilitados.

O motor extrai cada título para um ficheiro temporário e aplica a primeira regra de correspondência. Mantenha as cópias de vídeo do fluxo original. Converta e Recomprima, produza uma codificação verificada, mesmo que a saída cresça ou não o alvo perceptivo. A tarefa reporta o aviso.

A análise perceptual prefere a menor opção que atenda ao alvo e economiza espaço. Se apenas resultados maiores atenderem ao alvo, ele escolhe o menor deles. Se nenhum atender ao alvo, ele favorece a maior qualidade medida entre os resultados menores. Se todos crescerem, ele escolhe a melhor qualidade medida. Quando a análise se esgota, o trabalho relata que ele usou Priorize a qualidade.

### Identificação do episódio

O sistema interpreta o nome do disco, consulta o TMDB, lê os títulos na tela e pode usar um índice específico de edição. O índice corresponde à lista de reprodução, tamanho e duração a uma estação e episódio. A ordem de disco pode diferir da ordem de transmissão.

Uma série identificada é organizada por show e temporada. Por exemplo

```text
Series/Serie 01/
  Temporada 01/
    Serie 01 S01E06.mkv
```

Quando uma partida é incerta, o título aguarda identificação em Processed. Abra o registro e confirme o episódio. Os índices de edição são armazenados em `/config/disc-index/`.

## Catálogo e metadados

As imagens oficiais dos dois registos incluem a chave de aplicação do HWEncoderX para o TMDB. Pode pesquisar filmes e episódios e obter fichas e capas sem uma conta TMDB ou chave pessoal. A chave do projeto é pública e pode ser extraída da imagem. O servidor consulta o TMDB no idioma selecionado e reutiliza as imagens em cache. Em **Definições → Catálogo e metadados**, pode ver o estado do TMDB e **Verificar ligação**. O campo da chave só aparece se o servidor não tiver acesso.

- **Automático · Título e ano exatos.** Correspondências verificadas permitem a organização de saída e exportação de metadados. Resultados ambíguos requerem revisão.
- **Revisão em Processado.** Abra o registro, procure pelo título, verifique o ano e especifique a estação e o episódio para uma série. Confirme a correspondência e escolha quando exportar ou organizar.

Exportar metadados cria arquivos e imagens NFO ao lado do vídeo. Organizar grupos de saída o resultado pelo conteúdo e exportar o registro. Bibliotecas compatíveis podem ler esses arquivos separados.

O aplicativo preserva arquivos e imagens NFO existentes. Ele armazena e reutiliza cartazes e fotos de episódios. Atualizar as buscas de metadados por correspondências pendentes e atualiza registros que precisam de uma nova revisão de catálogo.

Dados e obras de arte vêm do TMDB. O HWEncoderX usa a API TMDB e não é endossado ou certificado pelo TMDB.

### Assistência com IA

AI é opcional. Em Configurações, configure um provedor de Completações de Chat HTTPS, seu modelo e chave de API. Salve as configurações, verifique a conexão e habilite a assistência de IA. Em **Modelo**, escolha um modelo do fornecedor. Se a lista estiver indisponível, introduza o nome manualmente.

A IA sugere um título e ano a partir do nome do ficheiro. Ela ajuda as pesquisas manuais e a identificação ISO quando a pesquisa regular falha. O TMDB fornece o registo confirmado. O reconhecimento de texto no ecrã é executado localmente. A solicitação de IA envia o nome do ficheiro.

### Telegram

Em Definições → notificações de Telegram, insira o token bot e o chat ou ID do canal. Selecione eventos, habilite notificações e salve. Ao ativar as notificações pela primeira vez, o bot envia uma mensagem de boas-vindas com o logótipo do HWEncoderX. Pode guardá-lo e usá-lo como foto de perfil do bot em @BotFather. Selecione **Enviar teste** para o receber novamente.

Uma mensagem de conclusão pode incluir obras de arte, formatos, GPU, tamanhos de entrada e saída e a mudança de tamanho. Um lote de títulos ISO produz um resumo quando termina. As notificações usam os registros do servidor e as mensagens do Telegram estão em espanhol.

## Aceleração da GPU e HDR

O HWEncoderX testa cada GPU com o driver e codificador instalados. As opções disponíveis dependem do dispositivo e do arquivo. Em Configurações, escolha uma GPU ou use a atribuição automática. Cada GPU física pode processar um trabalho de vídeo de cada vez. Intel QSV e VAAPI podem compartilhar o mesmo cartão.

A conversão requer decodificação, filtragem e codificação compatíveis. O modo de cópia retém o vídeo sem recodificação. A aceleração da GPU mostra atividade, recursos e detalhes de compatibilidade. A calibração opcional usa clipes da biblioteca.

Para HDR10, HDR10+ e Dolby Vision, verifique o caminho de preservação disponível. Dolby Vision 8.1 e HDR10+ requerem HevC de 10 bits verificados em MKV. Perfis com camadas de realce podem exigir Manter o vídeo. Para conversão SDR, escolha um método de mapeamento de tom. Verifique o intervalo de saída nos detalhes do resultado.

## Resolução de problemas

| Sintomas | Verificar |
| --- | --- |
| A pasta parece vazia | Verifique a montagem do NAS, o caminho de entrada e as permissões. Selecione Atualizar. |
| Um vídeo não entra na fila | Reveja a primeira regra de correspondência, codecs, formatos, intervalo e limiares. |
| Uma ISO não é processada | Verifique se a ISO e o codec para cada título estão habilitados. Revise os títulos sugeridos. |
| O registro aparece em outra língua | Aguarde a tradução para carregar. Verifique TMDB e disponibilidade de dados para esse idioma. |
| Um filme ainda precisa de identificação. | Confirmar o título e ano em Processed. Para uma série, também verifique a temporada e episódio. |
| Falha ao preservar o HDR | Verifique o caminho e os detalhes de erro disponíveis em Problemas. |
| As poupanças aparecem sem espaço livre adicional | A redução compara os tamanhos de saída com os originais retidos. |
| Os gráficos mostram zero | Verifique se há trabalhos ativos. As métricas de transcodificação refletem a atividade atual. |

## Manutenção dos idiomas

O seletor está em `hwencoderx/static/index.html`. O script `i18n.js` carrega os dicionários JSON de `static/locales/` e usa o espanhol como idioma de origem. Mantenha os marcadores como `{v1}` e verifique as etiquetas de acessibilidade.

A API recebe `X-HWEncoderX-Language`. O módulo `catalog.py` associa o código de idioma à localização de TMDB. O módulo `library.py` guarda as traduções em `localized_catalog`, separadas das fichas confirmadas. A transferência decorre em segundo plano. Em caso de falha temporária, o sistema tenta novamente após cinco minutos.

Para adicionar um idioma, crie uma opção, o dicionário JSON e uma entrada em `catalog.LANGUAGES`. Verifique a mudança de idioma, a memorização, as mensagens dinâmicas e a visualização móvel. Teste um filme e um episódio com TMDB e metadados locais.

```bash
python -m unittest discover -s tests
node tests/test_gpu_ui.cjs
```

A validação do perfil da GPU abrange testes e medições de qualidade. A referência técnica explica a implantação, dependências e variáveis de configuração. [Validação do perfil da GPU](validacion-perfiles-gpu.md) [Referência técnica](https://github.com/MacRimi/HWEncoderX/blob/main/TECHNICAL.md)
