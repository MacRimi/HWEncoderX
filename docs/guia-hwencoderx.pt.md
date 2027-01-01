# HWEncoderX · Guia de utilização e administração

O HWEncoderX converte vídeos e imagens ISO de Blu-ray e UHD com a GPU do servidor. Lê os originais de uma pasta, verifica cada resultado e guarda-o noutra. Os originais nunca são modificados nem eliminados.

O guia segue a ordem de utilização: instalar a aplicação, converter o primeiro vídeo, criar regras e deixar a fila a trabalhar com uma ou várias GPU. Para resolver uma mensagem específica, consulte [Resolução de problemas](#resolução-de-problemas).

## Preparar o servidor

No final desta secção, a aplicação responde na porta 8098, lê os originais e pode guardar os resultados. Há duas formas de a instalar:

- **No Proxmox VE 9.1 ou posterior**, a partir do catálogo do [OCI manager Apps do ProxMenux](#proxmenux-oci-manager-apps). É criado um contentor LXC, sem necessidade de Docker.
- **Num servidor Linux amd64 com Docker**, através do [Docker Compose](#docker-compose).

Em ambos os casos são usadas três pastas:

| Conteúdo | Caminho no contentor | Acesso |
| --- | --- | --- |
| Originais | `/input` | Só leitura |
| Resultados | `/output` | Leitura e escrita |
| Configuração, fila, contas e capas | `/config` | Leitura e escrita |

A entrada e a saída têm de ser pastas independentes: nenhuma pode estar dentro da outra. A pasta `/config` mantém-se nas atualizações e convém incluí-la nas cópias de segurança.

A interface funciona sem GPU e permite consultar ficheiros, alterar definições e usar a operação **Manter vídeo**. Para converter ou recomprimir é necessária uma GPU compatível com Intel Quick Sync, NVIDIA NVENC ou VAAPI.

### ProxMenux OCI manager Apps

O HWEncoderX é uma aplicação do catálogo. O assistente propõe todos os valores e só pede as pastas, a rede e a GPU.

**Antes de começar**

- A pasta dos vídeos tem de estar acessível no nó Proxmox. Se estiver num NAS, monte primeiro a partilha no nó.
- Para usar placas NVIDIA, instale no nó o controlador e o NVIDIA Container Toolkit. O [instalador da NVIDIA do ProxMenux](https://proxmenux.com/pt/docs/oci-manager/hardware/) prepara ambos.

**Instalação**

1. No menu do ProxMenux, abra **OCI manager Apps (Technology Preview)** e escolha **Aplicações de pesquisa**. Escreva `HWEncoderX` e selecione a aplicação. Também está em **Todos os pedidos**, na categoria **Multimédia e streaming**. Se não aparecer, use **Atualizar catálogo**.
2. Escolha **Instalar com as configurações padrão**.
3. Responda às perguntas do assistente:

    | Pergunta | O que indicar |
    | --- | --- |
    | **Armazenamento para o contêiner e seus dados** | O armazenamento do Proxmox onde é criado o contentor. Só aparece se houver vários. |
    | **Localização da máquina para /input** | A pasta do nó com os originais. O valor proposto é `/mnt/oci-shared/hwencoderx/input`. É montada só para leitura. |
    | **Onde conservar /output** | **Volume do recipiente (incluído em backups)** cria um disco de 128 GB, com o tamanho editável. **Diretório da máquina (não incluído nos backups do Proxmox)** guarda os resultados numa pasta do nó, por exemplo a do NAS. |
    | Endereço IPv4 | DHCP ou um endereço fixo. |
    | **GPU para processamento de vídeo** | As placas que o contentor recebe, de acordo com a tabela seguinte. |
    | **Iniciar com Proxmox** e **Iniciar quando terminar** | Se o contentor arranca com o nó e no fim da instalação. |
    | Vigilância | Se o ProxMenux reinicia a aplicação quando esta falha. |

4. Se o assistente propuser dar acesso à pasta de saída, aceite. Se avisar que o HWEncoderX não consegue ler os originais, anote o caminho e aplique as [permissões das pastas](#permissões-das-pastas).
5. Verifique o **Resumo da instalação** e confirme.

No final são apresentados o endereço da aplicação, o utilizador `admin` e a respetiva **Senha**, gerada aleatoriamente. Guarde-a para o [primeiro acesso](#administradores).

**Que GPU escolher**

O assistente só apresenta as opções que o nó permite e propõe a mais completa.

| Opção | Placas que o contentor recebe |
| --- | --- |
| **Intel Quick Sync / AMD VA-API** | Todas as Intel e AMD |
| **NVIDIA NVENC** | Todas as NVIDIA do nó |
| **Intel / AMD + NVIDIA** | Todas as anteriores |
| **Apenas interface web (sem GPU)** | Nenhuma. Podem ser adicionadas mais tarde. |

Se uma placa NVIDIA tiver de ficar livre para outra aplicação, [reserve-a no HWEncoderX](#reservar-uma-gpu).

**Instalar com configurações avançadas** permite ainda escolher a palavra-passe inicial, os núcleos, a memória, o tamanho dos discos, a rede e que placas Intel ou AMD são atribuídas. Os valores predefinidos são um contentor sem privilégios com 2 núcleos, 2 GB de memória, 8 GB de disco para o sistema e um volume de 8 GB para `/config`.

A mesma aplicação pode ser instalada a partir do separador **Menux** do ProxMenux Monitor.

### Docker Compose

A imagem é publicada no [Docker Hub](https://hub.docker.com/r/macrimi/hwencoderx) como `macrimi/hwencoderx:latest` e no [GitHub Container Registry](https://github.com/MacRimi/HWEncoderX/pkgs/container/hwencoderx) como `ghcr.io/macrimi/hwencoderx:latest`. É a mesma em ambos os registos.

**Preparar a pasta de instalação**

```bash
mkdir -p ~/hwencoderx
cd ~/hwencoderx
mkdir -p data/input data/output data/config
sudo chown 10001:10001 data/output data/config
(umask 077; set -C; printf 'HWENCODERX_ADMIN_PASSWORD=%s\n' "$(openssl rand -hex 32)" > .env)
```

O comando guarda a palavra-passe inicial de `admin` em `.env`. Pode definir nesse ficheiro os caminhos e os identificadores de grupo do servidor. Se mudar a pasta de saída, dê ao utilizador 10001 permissão para escrever nela.

| Variável | Valor |
| --- | --- |
| `HWENCODERX_ADMIN_PASSWORD` | Palavra-passe inicial de `admin`, entre 8 e 256 caracteres |
| `BIND_ADDRESS` | Endereço IP do servidor na rede local. Com `127.0.0.1` só é possível aceder a partir do próprio servidor. |
| `INPUT_PATH`, `OUTPUT_PATH` | Pastas dos originais e dos resultados |
| `MEDIA_GID` | Grupo numérico que pode ler os originais |
| `RENDER_GID`, `VIDEO_GID` | Grupos numéricos dos dispositivos Intel e AMD, obtidos com `stat -c '%n %g' /dev/dri/*` |

Para usar as suas pastas de vídeo, adicione estas linhas a `.env` e ajuste os caminhos.

```dotenv
INPUT_PATH=/srv/media/originals
OUTPUT_PATH=/srv/media/converted
```

Escolha o separador correspondente ao seu equipamento e copie o exemplo completo para um ficheiro chamado `compose.yaml`, junto de `.env`.

=== "Intel / AMD"

    ```yaml
    --8<-- "intel-amd.yaml"
    ```

=== "NVIDIA"

    ```yaml
    --8<-- "nvidia.yaml"
    ```

=== "Intel / AMD + NVIDIA"

    ```yaml
    --8<-- "mixed.yaml"
    ```

=== "Apenas interface web (sem GPU)"

    ```yaml
    --8<-- "web.yaml"
    ```

A NVIDIA requer o controlador, o NVIDIA Container Toolkit e a respetiva especificação CDI no servidor. O Compose limita a aplicação a 2 núcleos e 2 GB de memória. Com várias GPU, aumente `HWENCODERX_CPUS` e `HWENCODERX_MEMORY`.

**Transfira a imagem e inicie a aplicação**

```bash
docker compose pull
docker compose up -d
```

### Permissões das pastas

O HWEncoderX é executado com um utilizador sem privilégios, que tem de poder ler os originais e escrever na saída. O número desse utilizador depende da instalação:

| Instalação | Utilizador visto a partir do servidor |
| --- | --- |
| Docker | `10001` |
| ProxMenux, contentor sem privilégios | `110001` |

Num contentor sem privilégios, o Proxmox soma 100000 ao número de cada utilizador. Por isso, o utilizador 10001 da aplicação é o 110001 do nó.

As regras ACL dão acesso a esse utilizador sem alterar o proprietário nem as permissões dos restantes. No nó Proxmox, substitua os caminhos e execute estes comandos. Se faltar `setfacl`, instale o pacote `acl`.

```bash
# Leitura dos originais
setfacl -R -m u:110001:rX /mnt/videos
setfacl -R -d -m u:110001:rX /mnt/videos

# Leitura e escrita na saída
setfacl -R -m u:110001:rwX /mnt/convertidos
setfacl -R -d -m u:110001:rwX /mnt/convertidos
```

A segunda linha de cada par aplica a mesma permissão aos ficheiros que forem adicionados depois. Com Docker, use `10001` em vez de `110001`.

Tenha em conta estes casos:

- **Pastas superiores.** O utilizador tem de poder atravessar todas as pastas do caminho. Se uma delas estiver fechada, adicione `setfacl -m u:110001:x` a essa pasta.
- **Partilhas CIFS/SMB.** As permissões são definidas ao montar a partilha, com as opções `uid=110001,gid=110001` ou com `file_mode` e `dir_mode`.
- **Partilhas NFS.** As permissões são atribuídas no NAS.
- **ZFS.** O conjunto de dados precisa de `acltype=posixacl`.

As pastas que o ProxMenux cria durante a instalação têm o proprietário correto.

### Administradores

Abra `http://` seguido do endereço do servidor e da porta `8098`. Entre como `admin` com a palavra-passe inicial.

Em **Definições → Administradores**:

- Junto à sua conta, selecione **Alterar palavra-passe**. Introduza duas vezes a nova palavra-passe (8–256 caracteres) e selecione **Guardar**. Todas as sessões dessa conta terminam. Volte a entrar com o mesmo nome de utilizador e a nova palavra-passe.
- **Adicionar administrador** cria outra conta com as mesmas permissões.
- **Eliminar** retira uma conta e fecha as respetivas sessões. Não aparece na conta com que iniciou sessão.

A palavra-passe inicial só é usada enquanto não existir `/config/admins.json`. A sessão fecha-se 30 minutos depois de fechar ou ocultar a página e, no máximo, ao fim de 12 horas.

### Acesso por HTTPS

Para entrar a partir do exterior da rede local, publique a aplicação através de um proxy inverso com HTTPS e defina `HWENCODERX_SECURE_COOKIES=1`. Com esta variável, o navegador só envia a sessão por ligações cifradas. Deixa de ser possível iniciar sessão no acesso direto por `http://`.

- **ProxMenux.** Abra **Gerenciar aplicativos OCI instalados**, escolha o HWEncoderX, **Modificar: editar recursos, rede, caminhos e GPU** e **Variáveis**.
- **Docker Compose.** Adicione a variável a `.env` e repita `docker compose up -d`.

`FORWARDED_ALLOW_IPS` indica o endereço do proxy. Com Docker, use o que o contentor vê: o gateway da respetiva rede Docker, se o proxy estiver no servidor, ou o IP do contentor do proxy. Assim, a aplicação reconhece o endereço real de cada visitante quando limita as tentativas de acesso.

<span id="primeiro-trabalho"></span>

## Processar o primeiro vídeo

Este percurso converte um único ficheiro e permite avaliar o resultado antes de processar toda a biblioteca.

1. Em **Aceleração GPU**, confirme que a placa aparece como **Livre**. **Verificar GPU** repete os testes, por exemplo depois de mudar o controlador.
2. Em **Perfil de conversão**, reveja o perfil predefinido: codec de saída, qualidade e faixas. Prima **Guardar perfil** se alterar alguma coisa.
3. Em **Ficheiros**, prima **Atualizar** e abra um vídeo.
4. Prima **Testar definições** para [comparar uma cena](#comparador), ou **Processar** para converter o vídeo completo.
5. Acompanhe o progresso em **Atividade**. No final, o vídeo passa para **Concluídos**.
6. Em **Processados**, abra o resultado para ver a poupança, as faixas e a ficha. A partir daí é possível transferi-lo ou usar **Processar novamente**.

O ficheiro de saída indica o formato no nome, por exemplo `Filme_HEVC_SDR.mkv`. Se dois originais tiverem o mesmo nome, como `Filme.avi` e `Filme.mkv`, o segundo resultado é numerado. Uma nova versão também não substitui a anterior.

Se o título e o ano coincidirem exatamente com os do TMDB, o resultado é guardado na pasta do respetivo filme ou série com o nome do [catálogo](#catálogo-e-metadados).

**Redução líquida** compara o tamanho dos resultados com o dos respetivos originais. O disco não ganha espaço enquanto ambos forem mantidos.

## Regras de conversão

As regras permitem tratar cada tipo de vídeo de forma diferente, por exemplo converter H.264 e deixar intacto o vídeo HEVC. São criadas em **Perfil de conversão** com **+ Nova regra**.

Cada ficheiro percorre as regras ativas de cima para baixo e usa a primeira que corresponder. **Se nenhuma regra corresponder** decide o que acontece aos restantes: **Usar perfil predefinido** ou **Ignorar ficheiro**.

Uma regra tem duas partes:

1. **Ficheiros a processar.** Contentores e codecs de entrada, gama dinâmica, tamanho e taxa de bits. **Ignorar vídeos que já cumprem o perfil** evita recodificar o que já tem o formato escolhido. Não atua com o modo percetual nem com um objetivo de compressão: nesses casos, desmarque em **Codecs de vídeo de entrada** os que não quiser processar.
2. **O que fazer com eles.** A operação, o formato de saída, a qualidade, as faixas e as [GPU](#várias-gpu-em-simultâneo).

| Operação | Resultado | Exemplo |
| --- | --- | --- |
| **Converter vídeo** | Codifica no codec escolhido e permite alterar a resolução, a cor e os filtros | H.264 para H.265 |
| **Recomprimir vídeo** | Codifica de novo com o codec e as características do original | HEVC 4K para HEVC 4K |
| **Manter vídeo** | Copia o vídeo sem recodificar e aplica a seleção de faixas e contentor | Eliminar faixas de áudio de um MKV |

As alterações aplicam-se aos próximos trabalhos e às novas tentativas. Um vídeo que já está na fila mantém a regra e as GPU que tinha quando foi adicionado. Nos títulos de uma ISO, a regra e as GPU são escolhidas quando estes são extraídos. Para lhe aplicar as novas, use **Cancelar em fila** e depois **Voltar a pôr na fila** em **Ocorrências**.

<span id="regras-de-exemplo"></span>

### Exemplos de regras

| Regra | Entrada | Operação e saída |
| --- | --- | --- |
| H.264 para H.265 | MKV com H.264 | **Converter vídeo**, HEVC, MKV, resolução original |
| Blu-ray | ISO com H.264 | **Converter vídeo**, HEVC, MKV, idiomas escolhidos |
| UHD | ISO ou MKV com HEVC | **Recomprimir vídeo**, que conserva a gama dinâmica |
| Selecionar idiomas | MKV com qualquer codec | **Manter vídeo** e filtrar faixas |

**Da regra ao primeiro teste: MKV H.265 com o áudio no seu idioma**

1. Em **Perfil de conversão** → **+ Nova regra**, dê um nome à regra. Selecione apenas MKV e H.265 / HEVC na entrada. Coloque esta regra acima de outras mais gerais que também aceitem estes ficheiros.
2. Selecione **Recomprimir vídeo**, ative **Modo percetual** e indique o ecrã e a distância de visualização. Em Áudio, selecione **Filtrar por idioma** e o seu idioma. Configure as legendas em separado. Selecione **Guardar regra**.
3. Em **Ficheiros**, atualize a lista, abra um MKV correspondente e verifique o nome da regra. Com **Testar definições**, compare uma cena com movimento. Verifique detalhe e tamanho, processe esse ficheiro e confirme as faixas de áudio na saída antes de ativar o modo automático.

Num MKV HEVC completo, se nenhum ajuste satisfizer os critérios de qualidade e poupança mas o filtro remover uma faixa de áudio, o vídeo original é copiado com as faixas selecionadas. O resultado só é guardado se for mais pequeno. Se não houver áudio a retirar, o ficheiro é ignorado. Para títulos ISO, consulte a secção sobre imagens de disco.

| Objetivo | Operação | Qualidade e tamanho |
| --- | --- | --- |
| Adaptar ao ecrã | **Converter vídeo** / **Recomprimir vídeo** | **Modo percetual** escolhe a qualidade e desativa o controlo de qualidade e o limite de compressão. |
| Escolher a qualidade | **Converter vídeo** / **Recomprimir vídeo** | Predefinição automática ou qualidade manual, com um objetivo de compressão compatível opcional. |
| Reduzir o bitrate de vídeo em 25% | **Converter vídeo** / **Recomprimir vídeo** | Desative o modo percetual, escolha a redução do bitrate e introduza 25. Desative o modo de qualidade para aplicar apenas esse objetivo. |
| Retirar faixas sem recodificar | **Manter vídeo** | Escolha o contentor e os idiomas. Os ajustes de qualidade e bitrate não se aplicam. |

As opções disponíveis dependem da GPU, do codec e da profundidade de cor. A qualidade manual só pode ser combinada com um objetivo se a GPU o permitir.

**Resolução de saída** está disponível em **Converter vídeo**. **Original** mantém as dimensões, enquanto os limites como 1080p respeitam a proporção. Reduzir a resolução de um vídeo HDR converte-o para SDR. Para gravações de televisão ou DVD com linhas horizontais nos movimentos, ative **Desentrelaçar** e teste um excerto.

### Faixas e contentores

Em **Áudio e legendas**, é possível manter todas as faixas ou **Filtrar por idioma**. O filtro usa o idioma declarado no ficheiro e mantém sempre as faixas sem idioma conhecido. Se o áudio predefinido for excluído, é substituído pela primeira faixa de áudio mantida com idioma identificado.

As faixas mantidas são copiadas sem recodificar. O contentor determina quais são compatíveis:

| Contentor | Áudio | Legendas |
| --- | --- | --- |
| **MKV** | Quase todos os formatos. O áudio LPCM de Blu-ray e DVD é guardado como PCM padrão, sem perdas. | As de texto e as gráficas de Blu-ray e DVD. As de texto de MP4 são guardadas como SRT. |
| **MP4** | AAC, AC-3, E-AC-3, MP3 e ALAC | Texto de MP4 |

O MKV não suporta teletexto, CEA-608, TTML nem XSUB. Se uma faixa escolhida não for compatível com o contentor, o trabalho não continua e a mensagem indica qual é. A solução é escolher MKV ou excluir o idioma dessa faixa.

### Vídeos ignorados

Um vídeo ignorado não é um erro: a aplicação verificou que não deve ou não convém processá-lo. Em **Ficheiros**, o filtro **Ignorados** mostra o motivo de cada um. **Atividade → Ignorados** contém apenas os que são excluídos depois de entrarem na fila, por exemplo porque a saída ocupa mais do que o original.

| Motivo | O que verificar |
| --- | --- |
| Contentor, codec de entrada ou gama dinâmica desativados | **Ficheiros a processar**, na regra ou no perfil |
| Tamanho ou taxa de bits de entrada fora da condição | Os limites de **Tamanho e taxa de bits de entrada** |
| **Recomprimir vídeo** não está disponível para o codec | Use **Converter vídeo** para esse codec. Em **Codecs de vídeo de entrada** aparece esbatido. |
| Nenhuma regra corresponde ao ficheiro | **Se nenhuma regra corresponder** |
| Já cumpre o perfil de saída | **Ignorar vídeos que já cumprem o perfil** |
| O ficheiro já contém apenas as faixas escolhidas | Não há faixas para eliminar |
| A saída ocupa mais ou excede a taxa de bits de vídeo do original | A qualidade escolhida é alta para esse ficheiro. Experimente **Dar prioridade à compressão** ou o modo percetual. |
| Nenhuma definição cumpre o objetivo de qualidade e reduz o tamanho | O original já está muito comprimido para esse ecrã e essa distância |

Para processar um ficheiro que as regras excluem, altere a regra ou o perfil, prima **Atualizar** em **Ficheiros** e depois **Processar**. Se o vídeo tiver sido ignorado depois de entrar na fila, o botão é **Tentar novamente**.

<span id="aceleração-da-gpu-e-hdr"></span>

## Várias GPU em simultâneo

Com várias placas, o HWEncoderX converte um vídeo em cada uma. Não é preciso configurar nada: **Aceleração GPU** deteta e testa todas as que o contentor recebe, mesmo que sejam de fabricantes diferentes.

**Vídeos em simultâneo** aparece quando há mais do que uma placa. **Automático · Um por GPU** usa todas as que estão ativadas. Um número menor limita a carga do servidor. Cada GPU converte um só vídeo, pelo que um número superior ao de placas não acrescenta trabalhos.

| Estado | Significado |
| --- | --- |
| **Livre** | Aguarda um trabalho compatível. |
| **A converter** | Processa um vídeo. |
| **Reservada** | Não recebe novos trabalhos. |
| **Não disponível** | Não responde ou não passa no teste de codificação. |
| **A verificar…** | As suas funções estão a ser testadas ou há uma calibração em curso. |

A GPU que fica livre assume o trabalho mais antigo que consegue fazer. Um vídeo que precise de uma placa ocupada não detém os restantes. **Manter vídeo** e a extração de títulos ISO não usam a GPU e são processados um de cada vez.

### Reservar uma GPU

Reservar uma placa deixa-a livre para outra aplicação, como um servidor multimédia. Em **Aceleração GPU**, desligue o respetivo interruptor. Se estiver a converter, termina o vídeo em curso e não recebe mais.

A reserva mantém-se até o interruptor voltar a ser ligado. Com todas as placas reservadas, a fila aguarda.

### Escolher as GPU de um perfil

Por predefinição, cada vídeo usa a primeira GPU livre e compatível. Para enviar um tipo de vídeo para placas específicas, abra a regra ou o perfil predefinido e mude **GPU de processamento** para **Escolher GPU**. Selecione uma ou várias.

Um exemplo é enviar os vídeos HDR para a placa mais potente e deixar os restantes em **Automático · Qualquer GPU ativada**. Os vídeos de uma regra só usam as GPU selecionadas. Se estiverem reservadas ou não responderem, os vídeos aguardam.

A opção aparece com duas ou mais placas e não é apresentada em **Manter vídeo**.

### Se uma GPU deixar de responder

Quando uma conversão falha, a aplicação testa a placa com um vídeo gerado:

- **A placa não responde.** O trabalho volta à fila e continua noutra GPU compatível. A placa passa a **Não disponível**, é verificada a cada poucos minutos e volta a receber trabalhos assim que responde. O Telegram avisa de ambas as mudanças se **Ocorrências** estiver ativado.
- **A placa funciona.** O problema está no ficheiro ou nas definições. Se falhar ao preparar a conversão, é tentado outro percurso compatível e, se nenhum servir, o vídeo passa para **Ocorrências**. Se falhar durante a conversão, passa diretamente para **Ocorrências**.

Um mesmo trabalho volta à fila por este motivo duas vezes, no máximo.

### Adicionar ou retirar placas

Ao mudar as placas do servidor, atribua-as também ao contentor:

- **ProxMenux.** Abra **Gerenciar aplicativos OCI instalados**, escolha o HWEncoderX e **Modificar: editar recursos, rede, caminhos e GPU**. Em **Aceleração**, selecione a opção adequada. Depois use **Rever e aplicar** e confirme. No mesmo ecrã, **Núcleos de CPU** e **RAM em MiB** permitem dar mais recursos a um contentor com várias GPU.
- **Docker Compose.** Para mudar de GPU, ajuste `compose.yaml` e execute `docker compose up -d`.

## Fila de trabalhos

A fila guarda os vídeos pendentes e distribui-os pelas GPU. É controlada a partir de **Atividade**, que separa os trabalhos em **Ativos**, **Concluídos**, **Ocorrências** e **Ignorados**.

### Adicionar vídeos

| Forma | Quando convém |
| --- | --- |
| **Ficheiros → Processar** | Para um vídeo específico |
| **Analisar pasta** | Para adicionar de uma só vez tudo o que corresponde às regras |
| **Modo automático** | Para processar os vídeos novos sem intervenção. Procura a cada 30 segundos. |

**Analisar pasta** abre uma janela de confirmação com a pasta, o número de ficheiros e os perfis que serão aplicados. **Adicionar à fila** inicia a análise. Os vídeos que já constam do histórico não são repetidos.

Um ficheiro que esteja a ser copiado é adicionado após 30 segundos sem alterações. Desativar o modo automático interrompe a procura, e os trabalhos que já estão na fila continuam.

### Pausar, cancelar e repetir

- **Pausar fila.** Os vídeos em curso terminam e não começa mais nenhum. A pausa mantém-se após um reinício. **Retomar fila** continua o processamento. As comparações de **Testar definições** são geradas mesmo com a fila em pausa.
- **Cancelar em fila.** Retira todos os trabalhos em espera, após confirmação. Os que estão em curso continuam. Para interromper um deles, use **Cancelar** na respetiva linha.
- **Repetir falhados.** Em **Ocorrências**, volta a adicionar os trabalhos com erro ou interrompidos cujo original não mudou.
- **Voltar a pôr na fila.** Em **Ocorrências**, recupera os trabalhos cancelados cujo original não mudou.

### Trabalhos em espera

Quando um trabalho não pode começar, **Atividade** mostra o aviso **A fila está à espera.** ou, se estiverem a ser convertidos outros vídeos, **Há vídeos em espera.** Por baixo aparece o motivo do primeiro trabalho que não pode começar: falta espaço, as GPU estão reservadas ou não respondem, ou a placa não tem memória livre. Os restantes continuam.

Se a pasta de entrada estiver vazia ou não estiver disponível, ou se a de saída não responder, toda a fila aguarda. Em todos os casos, os trabalhos começam sozinhos quando o motivo desaparece.

### Espaço livre

Antes de começar, cada trabalho verifica o espaço da pasta de saída:

| Trabalho | Espaço livre aproximado |
| --- | --- |
| Conversão habitual | 1,2 vezes o tamanho do original |
| HEVC em MKV que conserva HDR10, HDR10+ ou Dolby Vision | 3,5 vezes o tamanho do original |
| Título de uma ISO | O tamanho do título, além do indicado acima |

O modo percetual também precisa de espaço temporário em `/tmp`, no disco do contentor: cerca de 3 GB por análise e até 5 GB em vídeos 4K de 50 ou 60 fotogramas por segundo. As análises são feitas uma de cada vez, pelo que esta quantidade não aumenta com o número de GPU. O disco de 8 GB proposto pelo ProxMenux tem em conta essa utilização.

Se faltar espaço, o trabalho aguarda. Só falha quando precisa de mais do que cabe em todo o disco de saída.

### Reinícios e falhas de energia

Os trabalhos que aguardavam continuam na fila depois de reiniciar o contentor ou de uma falha de energia. O que acontece aos que estavam em curso depende do modo:

| Modo automático | Conversão interrompida |
| --- | --- |
| Ativado | Volta à fila e começa do início, duas vezes no máximo |
| Desativado | Passa para **Ocorrências**, onde se pode usar **Repetir falhados** |

Os ficheiros incompletos são eliminados no arranque. Um resultado guardado antes da falha conta como concluído. As amostras de **Testar definições** não são retomadas.

### Verificações antes de guardar

Um resultado só aparece na pasta de saída quando está completo. Antes disso, é verificado que:

- a duração, o final do vídeo e o número de fotogramas correspondem ao original;
- estão presentes todas as faixas escolhidas;
- os metadados HDR são conservados, se o perfil o pedir;
- o original não mudou durante a conversão.

Os ficheiros existentes nunca são substituídos, nem mesmo em discos exFAT ou partilhas de rede sem ligações físicas.

## Qualidade e tamanho

O objetivo é reduzir o tamanho sem uma perda visível. Há três formas de escolher a qualidade, da mais simples à que oferece mais controlo:

| Forma | O que faz |
| --- | --- |
| **Modo percetual** | Mede cenas de cada vídeo e procura a definição adequada ao ecrã indicado |
| **Automático** | Aplica uma definição de partida consoante a GPU, o codec e a resolução. **Padrão** equilibra qualidade e tamanho, **Dar prioridade à qualidade** conserva mais detalhe e **Dar prioridade à compressão** reduz mais. |
| **Manual · Controlo de qualidade** | Permite escolher o valor do codificador. O mesmo número tem efeitos diferentes em Intel, NVIDIA e AMD. |

A poupança depende do original, da sua compressão anterior, da GPU e das faixas mantidas. Um vídeo independente cujo resultado ocupe mais do que o original, ou aumente a taxa de bits de vídeo, é ignorado.

### Codecs de saída

**Codec de saída** oferece três formatos ao converter um vídeo:

| Codec | Quando escolher | GPU necessária |
| --- | --- | --- |
| H.264 | Para leitores e televisores antigos | Intel, AMD ou NVIDIA com codificador H.264 |
| HEVC (H.265) | Equilíbrio entre tamanho e compatibilidade. É o único que conserva o HDR. | Intel, AMD ou NVIDIA com codificador HEVC |
| AV1 | Maior compressão, com uma GPU e um leitor recentes. Não conserva o HDR: um original HDR tem de ser convertido para SDR. | Intel Arc ou Core Ultra · NVIDIA RTX 40 ou posterior · AMD Radeon RX 7000 ou posterior, e gráficos integrados como a Radeon 780M |

O HWEncoderX verifica cada codec com um teste real e nunca usa a CPU em substituição. Se a GPU não puder criar um formato, a opção aparece desativada. Muitas GPU reproduzem AV1 mas não o podem criar. **Recomprimir vídeo** mantém o codec do original e está disponível para H.264, HEVC e AV1, se a GPU os puder criar. Com outro codec, a regra não se aplica a esse vídeo e é usada a seguinte. Se nenhuma o aceitar, é ignorado. Para o processar, use **Converter vídeo**. **Aceleração GPU** indica **Testado** ou **Não disponível** para cada codec.

As GPU da bancada de testes não criam AV1. Antes de converter uma coleção para este formato, verifique o tamanho e a imagem de uma cena com **Testar definições**.

### Comparador

**Testar definições** permite ver o efeito de um perfil numa cena antes de processar o vídeo. O vídeo tem de durar pelo menos 3 segundos e é necessária uma GPU que não esteja reservada.

1. Em **Ficheiros**, abra um vídeo e prima **Testar definições**. A janela abre com as definições da regra correspondente ou com as do perfil predefinido. **Começar do zero** limpa-as e **Voltar às definições guardadas** recupera-as. Com uma regra de **Manter vídeo**, é preciso escolher a operação.
2. Escolha a **Cena** e uma duração de 3 a 45 segundos. As cenas escuras, com grão ou com muito movimento são as mais exigentes.
3. Prima **Gerar comparação**. O original e o resultado são apresentados sobre o mesmo excerto, sem áudio.
4. Se o resultado for satisfatório, **Processar** converte o vídeo completo com essas definições. Para testar outras, abra **Configurar o perfil de saída** e gere outra comparação. Se a amostra ocupar mais ou não alcançar o objetivo de qualidade, **Alterar definições** abre essa mesma secção.

A poupança apresentada corresponde a essa cena e pode variar no vídeo completo. As amostras são temporárias e não contam para a poupança total.

### Modo percetual

O modo percetual responde a uma pergunta: até que ponto se pode comprimir este vídeo sem que se note num determinado ecrã e a uma determinada distância. Compara cenas do original com várias versões comprimidas através do VMAF e escolhe a mais pequena que respeita os limites de qualidade.

Ative-o na regra e indique o **Ecrã de destino**. Enquanto está ativo, é o próprio modo que escolhe a qualidade, em substituição dos objetivos de compressão.

A página [Modo percetual](modo-perceptual.md) permite calcular a distância, mostra os limites e explica o que acontece quando nenhuma definição os cumpre.

<span id="alvos-de-compressão"></span>

### Objetivos de compressão

**Objetivo de compressão (opcional)** fixa um limite quando o tamanho importa mais do que a qualidade:

- **Redução da taxa de bits de vídeo (%).** Uma redução de 25% num vídeo de 20 Mbps estabelece um objetivo de 15 Mbps.
- **Taxa de bits média objetivo (Mbps).** Fixa a taxa de bits do vídeo.
- **Tamanho total objetivo (GB).** Inclui o vídeo, as faixas mantidas e o contentor.

O resultado indica se o objetivo foi alcançado.

### HDR e Dolby Vision

**Cor e gama dinâmica** decide se o HDR do original é conservado ou convertido para SDR, para ecrãs que não o suportem.

| Original | Conservar ao converter ou recomprimir | Outras opções |
| --- | --- | --- |
| HDR10 e HLG | Com HEVC de 10 bits e resolução original | Converter para SDR |
| HDR10+ e Dolby Vision 8.1 | Com HEVC de 10 bits, MKV e resolução original | Converter para SDR ou deixar apenas HDR10 |
| Dolby Vision 5 e perfis 8 diferentes do 8.1, como o 8.4 | Não disponível | Converter para SDR ou **Manter vídeo** |
| Dolby Vision 7 e outros perfis | Não disponível | **Manter vídeo** |

Cada GPU é testada em separado e as opções dependem dos testes em que passa. **Aceleração GPU → Compatibilidade e diagnóstico** mostra os pormenores.

## Imagens ISO

Uma imagem ISO de Blu-ray ou UHD contém vários títulos: o filme, os episódios de uma série ou os extras. O HWEncoderX extrai os escolhidos e processa-os como vídeos independentes.

!!! note "Nota"
    O **HWEncoderX** só suporta imagens ISO não cifradas. Não decifra discos nem elimina proteções anticópia.

1. Na regra ou no perfil, ative **ISO** nos contentores de entrada e selecione o codec dos títulos. Um UHD usa normalmente HEVC e um Blu-ray, H.264.
2. Copie a ISO para a pasta de entrada. Em **Ficheiros**, clique no nome da ISO para abrir a janela **Analisar ISO**. O botão **Processar** da lista adiciona diretamente os títulos sugeridos.
3. Reveja os títulos sugeridos, com a duração, as faixas de áudio e as legendas. **Mostrar os … títulos** apresenta também os restantes.
4. Prima **Processar segundo o perfil**.

A análise da pasta e o modo automático adicionam os títulos sugeridos cujo codec está ativado.

O resultado de uma ISO é guardado sempre que passa nas verificações, mesmo que ocupe mais do que o original ou não alcance o objetivo de qualidade. O trabalho mostra o aviso correspondente. Para copiar o vídeo sem recodificar, use **Manter vídeo**.

<span id="identificação-do-episódio"></span>

### Identificação dos episódios

No disco de uma série, a ordem dos títulos pode ser diferente da ordem de emissão. Para os relacionar, a aplicação usa o nome do disco, o TMDB, os textos apresentados no próprio vídeo e, se existir, um índice da edição guardado em `/config/disc-index/`.

Os episódios identificados são organizados por série e temporada:

```text
Series/Serie 01/
  Temporada 01/
    Serie 01 S01E06.mkv
```

Sem uma correspondência segura, o título fica pendente em **Processados**. Abra a respetiva ficha e confirme o episódio.

## Catálogo e metadados

O catálogo acrescenta título, descrição e capa a cada resultado e pode organizar a pasta de saída para um servidor multimédia. Os dados provêm do TMDB. As imagens oficiais incluem o acesso, sem necessidade de conta nem de chave própria. **Verificar ligação**, em **Definições → Catálogo e metadados**, confirma que funciona.

**Identificação de vídeos após a conversão** oferece duas opções. Depois de escolher, prima **Guardar definições**:

- **Automática · Título e ano exatos.** É a opção predefinida. Se a correspondência for segura, organiza o resultado e guarda a respetiva ficha. Os casos duvidosos ficam pendentes de revisão.
- **Rever em Processados.** Cada identificação é confirmada manualmente, exceto os títulos de uma ISO reconhecidos com segurança e os vídeos que já têm um ficheiro NFO.

Para identificar um vídeo, abra-o em **Processados**, procure o título e verifique o ano. Numa série, indique também a temporada e o episódio. Com a ficha confirmada:

- **Exportar metadados** cria o ficheiro NFO e as imagens junto do vídeo.
- **Organizar saída** coloca-o também na pasta do respetivo filme ou série.

Os NFO e as imagens já existentes são mantidos. **Atualizar metadados** repete a pesquisa dos vídeos pendentes.

O HWEncoderX usa a API do TMDB, mas não é certificado nem patrocinado pelo TMDB.

<span id="assistência-com-ia"></span>

### Ajuda com IA

A IA é opcional e ajuda com os nomes de ficheiro difíceis: propõe um título e um ano para pesquisar no TMDB, que fornece a ficha. É usada ao identificar uma ISO, se a pesquisa normal falhar, e nas pesquisas manuais: em **Processados**, abra o vídeo, expanda **Identificar ou alterar ficha** e prima **Ajuda com IA**. A identificação automática dos restantes vídeos não a utiliza.

1. Em **Definições** → **Catálogo e metadados**, abra **Configurar o fornecedor de IA**. Para usar Gemini, crie uma chave no [Google AI Studio](https://aistudio.google.com/apikey), cole-a em **Chave de API** e indique `https://generativelanguage.googleapis.com/v1beta/openai` como URL. O HWEncoderX acrescenta os caminhos dos modelos e de Chat Completions.
2. Selecione **Atualizar modelos** e escolha um modelo de texto acessível com a sua chave. Se o fornecedor não devolver uma lista, selecione **Introduzir modelo manualmente** e introduza o identificador exato indicado pelo fornecedor.
3. Selecione **Guardar fornecedor** e depois **Verificar IA**. Se o teste falhar, verifique o URL base, a chave e o acesso ao modelo. Quando o teste passar, ative **Ajuda com IA** e selecione **Guardar definições**.
4. Em **Processados**, abra um vídeo com um nome difícil de interpretar, expanda **Identificar ou alterar ficha** e selecione **Ajuda com IA**. A pesquisa mostra o título sugerido e as correspondências que o TMDB encontrar. Verifique o ano antes de escolher a ficha.

Também pode usar outro fornecedor HTTPS compatível com Chat Completions. Se o botão de ajuda não aparecer nos vídeos processados, confirme a configuração do TMDB e guarde a ativação do assistente.

Cada consulta envia ao fornecedor o nome do ficheiro. O vídeo não sai do servidor.

### Telegram

As notificações permitem acompanhar a fila sem abrir a aplicação.

**Criar o bot e escolher o destino dos avisos**

1. No Telegram, abra [@BotFather](https://t.me/BotFather), envie `/newbot` e escolha um nome e um nome de utilizador para o bot. Guarde o token fornecido pelo BotFather para o HWEncoderX.
2. **Conversa privada:** abra o novo bot e envie `/start`. **Canal:** adicione o bot como administrador com permissão para publicar e publique uma nova mensagem no canal. Para um canal público, pode introduzir diretamente o nome de utilizador, por exemplo `@meu_canal`, no HWEncoderX.

Para obter o ID numérico da conversa ou do canal, execute este bloco num terminal com Python 3 e introduza o token quando solicitado. Localize o destino e copie o número completo, incluindo o sinal negativo se existir. Se o destino não aparecer, envie para lá uma nova mensagem e repita o comando. [Telegram Bot API](https://core.telegram.org/bots/api#getupdates)

```bash
--8<-- "telegram-chat-id.sh"
```

**Ligar o HWEncoderX e verificar a entrega**

1. Em **Definições → Notificações do Telegram**, abra **Configurar bot e notificações**.
2. Introduza o **Token do bot** e o **ID do chat ou canal**.
3. Selecione as notificações: **Concluídos**, **Ocorrências** e **Identificação pendente**.
4. Ative as notificações, prima **Guardar Telegram** e depois **Enviar teste**.

Confirme que a mensagem de teste chega ao destino escolhido. Se não chegar, verifique o ID e confirme que iniciou a conversa privada ou deu ao bot permissão para publicar no canal.

A notificação de um vídeo concluído inclui os formatos, a GPU, o tamanho e a poupança. Um lote de títulos de uma ISO gera um único resumo. **Ocorrências** inclui também os vídeos ignorados depois de entrarem na fila, e avisa quando uma GPU deixa de responder e quando recupera. As notificações são enviadas em espanhol. A mensagem de boas-vindas e a de teste usam o idioma da interface.

A mensagem de boas-vindas contém o logótipo do HWEncoderX, que pode ser usado como fotografia do bot no @BotFather.

## Idiomas

O seletor no canto superior direito muda o idioma da interface, das datas e das fichas do catálogo. A escolha é guardada em cada navegador. Na primeira visita é usado o primeiro idioma compatível do navegador ou, se não houver nenhum, o inglês.

Os idiomas disponíveis são espanhol, inglês, alemão, francês, italiano, português, eslovaco e sueco.

<span id="o-que-muda-quando-você-seleciona-um-idioma"></span>

### O que muda ao escolher um idioma

- **Interface.** Mudam os menus e as mensagens. Os nomes de ficheiros, regras e dispositivos mantêm-se, tal como algumas mensagens técnicas de ferramentas externas.
- **Processados.** As fichas do TMDB são apresentadas no idioma escolhido. Se faltar a tradução, aparece o título original ou os dados disponíveis.
- **Novos trabalhos.** As fichas são guardadas no idioma do navegador que adiciona o trabalho. O modo automático usa o idioma com que foi ativado.
- **Ficheiros existentes.** Os caminhos, os NFO e as capas guardados não mudam.
- **Áudio e legendas.** Dependem de cada regra, não do idioma da interface.

## Atualizar o HWEncoderX

A atualização substitui a aplicação e mantém a configuração, a fila, as contas e os vídeos. O contentor é parado durante o processo: prima primeiro **Pausar fila** e aguarde que terminem os vídeos em curso. Depois, **Retomar fila** continua com os restantes. Para voltar a uma imagem anterior, é necessário restaurar a cópia de segurança de `/config` feita antes da atualização.

**Com o ProxMenux**

1. Em **OCI manager Apps (Technology Preview)**, abra **Gerenciar aplicativos OCI instalados** e escolha o HWEncoderX.
2. Selecione **Atualizar a imagem com a configuração salva** e confirme.

O ProxMenux cria uma cópia de segurança, substitui o sistema do contentor e verifica se a aplicação arranca. Se falhar, restaura a versão anterior. As atualizações também aparecem no ProxMenux Monitor.

**Com o Docker Compose**

Guarde uma cópia de `data/config` e execute no diretório do projeto:

```bash
docker compose pull
docker compose up -d
```

<span id="atualizar-para-o-hwencoderx-40"></span>

### A partir da versão 3

A versão 4 é uma aplicação diferente, com interface web e configuração própria. É instalada à parte, pelo que a versão 3 continua disponível caso queira voltar a ela.

1. Anote as pastas que a versão 3 usa e guarde o respetivo ficheiro Compose ou comando de arranque. Quando terminar o vídeo em curso, pare o contentor.
2. Siga [Preparar o servidor](#preparar-o-servidor) num diretório novo. Use os mesmos originais e uma pasta de saída fora da entrada. Se a versão 3 guardava os ficheiros `_HEVC` junto dos originais, mova-os para fora da entrada para que não sejam processados de novo.
3. Volte a criar as regras em **Perfil de conversão** e configure o Telegram em **Definições**. Teste um vídeo antes de ativar o **Modo automático**.

Para voltar à versão 3, pare o contentor da versão 4 e inicie o anterior. Para a manter, fixe a imagem `macrimi/hwencoderx:3.0`.

### A partir de uma imagem 4.0 anterior

Atualize como em qualquer outra versão. Se a instalação usar a variável `HWENCODERX_TOKEN`, substitua-a primeiro por `HWENCODERX_ADMIN_PASSWORD` com uma palavra-passe de pelo menos 8 caracteres. As contas de `/config/admins.json` são mantidas.

## Resolução de problemas

Os erros são consultados em **Atividade → Ocorrências**. **Ver detalhes** mostra a mensagem completa quando é longa.

### Acesso e pastas

| Mensagem ou sintoma | Solução |
| --- | --- |
| Nome de utilizador ou palavra-passe incorretos | Na primeira instalação, use `admin` e a palavra-passe inicial. Se existirem contas em `/config`, a palavra-passe inicial não tem efeito. |
| Demasiadas tentativas. Aguarde antes de tentar novamente | Aguarde entre 1 e 15 minutos, consoante as tentativas. |
| A palavra-passe está correta, mas o acesso volta a ser pedido | Com `HWENCODERX_SECURE_COOKIES=1` só é possível entrar por HTTPS. |
| A pasta de entrada não está disponível, ou aparece vazia | Verifique a montagem do NAS e as [permissões](#permissões-das-pastas). Depois, prima **Atualizar**. |
| Ficheiro recente: aguarde pelo menos 30 segundos após a última escrita | O ficheiro está a ser copiado. Aguarde que termine. |
| Não foi possível analisar | Verifique se o ficheiro se reproduz e se a aplicação o consegue ler. A análise repete-se quando o ficheiro muda ou quando passa uma hora desde a falha. Nessa altura, prima **Atualizar** em **Ficheiros**. |

### Fila em espera

| Mensagem | Solução |
| --- | --- |
| A pasta de entrada está vazia ou não está disponível | Verifique a montagem do NAS e as [permissões](#permissões-das-pastas). A fila continua sozinha quando a pasta volta a mostrar os originais. |
| A pasta de saída não está disponível | Verifique a montagem da saída. A fila continua sozinha quando a pasta responde. |
| Não há espaço suficiente na pasta de saída | Liberte [espaço](#espaço-livre). A mensagem indica quanto é necessário. |
| Não há espaço livre suficiente para a análise percetual | Liberte espaço no disco do contentor ou aumente-o. |
| Todas as GPU estão reservadas, ou as compatíveis com o trabalho estão reservadas | Ligue o interruptor de uma placa em **Aceleração GPU**. Para usar outra, altere **GPU de processamento** na regra e [volte a pôr o vídeo na fila](#regras-de-conversão). |
| As GPU escolhidas para o trabalho não são detetadas | A placa indicada na regra não está no contentor. [Atribua-a](#adicionar-ou-retirar-placas), ou escolha outra na regra e [volte a pôr o vídeo na fila](#regras-de-conversão). |
| A GPU não responde. É verificada a cada poucos minutos | Se não recuperar, verifique o controlador no servidor e reinicie o contentor. |
| A GPU não tem memória livre suficiente para o trabalho | Outra aplicação ocupa a memória da placa. O trabalho começa quando esta for libertada. |

### Conversões com erro

| Mensagem | Solução |
| --- | --- |
| É necessária uma GPU compatível para processar vídeos | Verifique se o contentor recebe a placa e use **Verificar GPU**. |
| Nenhuma GPU passa no teste do percurso de vídeo completo | A placa não suporta essa combinação de formato, filtros e codec. Experimente outro codec de saída ou retire os filtros. |
| Nenhuma faixa de áudio corresponde aos idiomas selecionados | Adicione na regra um dos idiomas do ficheiro. |
| O MKV não suporta as legendas da faixa… | Exclua esse idioma de legendas na regra. |
| MP4: a faixa de áudio… não está ativada | Escolha **MKV** como contentor. |
| O original mudou desde que foi adicionado à fila | Volte a adicionar o ficheiro quando deixar de mudar. |
| O vídeo de saída está incompleto | Verifique se o original se reproduz até ao fim e tente novamente. |
| A saída já existe. Não será substituída | Há outro ficheiro com esse nome na saída. Mova-o ou mude-lhe o nome. |
| O trabalho precisa de … livres e a pasta de saída tem … no total | Use um disco maior para `/output`. |
| Conservar HDR requer HEVC/H.265, 10 bits ou MKV | Ajuste o formato de saída de acordo com [HDR e Dolby Vision](#hdr-e-dolby-vision). |
| A imagem está cifrada | Use uma ISO não cifrada. |
| Um dos títulos selecionados usa um codec desativado para ISO | Selecione esse codec de entrada na regra que aceita ISO. |
| Interrompido ao reiniciar; pode tentar novamente | Use **Repetir falhados**. |

### Catálogo

| Sintoma | Solução |
| --- | --- |
| Um filme continua pendente de identificação | Confirme o título e o ano em **Processados**. Numa série, também a temporada e o episódio. |
| A ficha aparece noutro idioma | Aguarde que a tradução seja carregada. O TMDB pode não a ter. |

## Mais informações

- [Modo percetual](modo-perceptual.md): distância, limites e medições.
- [Validação das GPU](validacion-perfiles-gpu.md): resultados com três placas.
- [Referência técnica](https://github.com/MacRimi/HWEncoderX/blob/main/TECHNICAL.md) (em inglês): variáveis, implementação e desenvolvimento.
