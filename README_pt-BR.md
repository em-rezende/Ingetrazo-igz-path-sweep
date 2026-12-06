# Varredura por Caminho

**Varredura por Caminho** (*Path Sweep*) é um plugin personalizado do IngeTrazo que gera tubos, dutos e perfis poligonais constantes ou cônicos ao longo de caminhos contínuos de arestas conectadas.

* **Autor:** Ezequiel M. Rezende
* **Data:** 2026-12-06
* **Versão:** 1.0.0
* **Licença:** [GPL-3.0-or-later](https://www.gnu.org/licenses/gpl-3.0.html)
  (a mesma do IngeTrazo — veja [LICENSE](https://github.com/ingelibre/ingetrazo/blob/main/LICENSE))

![Varredura por Caminho diálogo](screenshots/igz_path_sweep.png)

## Principais Recursos

* **Diâmetros de Início e Fim Independentes:** Configure diâmetros externos e internos separados para o início e o fim da varredura, com interpolação suave ao longo de caminhos abertos e circuitos fechados.

* **Parede Interna e Tampas Opcionais:** Ative ou desative a geração da parede interna (`Construir parede interna`), desativando automaticamente os controles de diâmetro interno quando desligada e gerando tampas anulares limpas em caminhos abertos ocos ou tampas sólidas quando de parede simples.

* **Seções Transversais Poligonais e Rotação:** Escolha qualquer número de segmentos (`3` a `360`), como `4` para dutos quadrados, `6` para perfis hexagonais ou `24+` para tubos circulares, e rotacione o perfil da seção por um ângulo personalizado (`-360°` a `360°`).

* **Validação de Caminho e Cantos em Esquadria:** Encadeia automaticamente as arestas conectadas em um caminho contínuo, detecta caminhos ramificados ou desconectados antes da varredura, rejeita segmentos de comprimento nulo ou caminhos com menos de dois pontos e faz interseção em esquadria nos anéis ao longo das curvas.

* **Gerenciamento de Grupo e Camada:** Encapsula opcionalmente a malha gerada em um `core.group.Group` registrado na cena (`Mover caminho para o grupo da varredura`), remove as arestas de origem da malha solta quando agrupadas, nomeia o grupo com base nos diâmetros da varredura (`OD=...->... ID=...->...` ou `D=...->...`) e atribui uma camada de destino às arestas do caminho.

* **Limite de Segurança e Integração com Histórico:** Estima a quantidade de triângulos antes da criação da malha em relação a um limite seguro configurável (`1.000.000` triângulos) e executa alterações de geometria pelo histórico da cena na viewport (`SnapshotImport`) quando disponível.

* **Localização e Ícones Adaptáveis ao Tema:** Suporta internacionalização via `i18n/` (`pt-BR`, `en`, `es`, `de`, `it`, `fr`, `zh`) e adapta os ícones da barra de ferramentas/menu (`_light.svg` / `.svg`) a paletas claras ou escuras.

## Instalação

Requer **IngeTrazo 0.6.4.2** (a versão com que esta publicação foi testada).

1. Baixe [`igz_path_sweep-v1.0.0.zip`](https://github.com/em-rezende/Ingetrazo-igz-path-sweep/releases/latest) na página de **Releases**.

2. No IngeTrazo, abra **Extensões ▸ Abrir pasta de plugins** (no Windows a pasta é `%APPDATA%\ingetrazo\plugins\`; no Linux, `~/.local/share/ingetrazo/plugins/`).

3. Descompacte ali, de modo que a pasta de plugins passe a conter `igz_path_sweep\__init__.py`.

4. Reinicie o IngeTrazo: **Varredura por Caminho** aparece no menu **Extensões** e como barra de ferramentas.

O pacote inclui `__init__.py`, `path_sweep.py`, `i18n/` (`pt-BR`, `en`, `es`, `de`, `it`, `fr`, `zh`) e `icons/` (SVG, adaptados ao tema).

Para trabalhar no código, copie ou crie um link da pasta `igz_path_sweep/` de um clone do repositório dentro da pasta de plugins. `python build_zip.py` gera novamente o ZIP de distribuição em `dist/` e imprime o SHA-256.

A entrada da Varredura por Caminho no catálogo da comunidade do IngeTrazo já está preparada em [`catalog/igz_path_sweep.toml`](catalog/igz_path_sweep.toml) — veja [`catalog/README.md`](catalog/README.md).

## Uso

1. Na viewport, selecione uma única cadeia contínua de arestas conectadas (caminho aberto ou circuito fechado), ou selecione um grupo/instância de componente cujas arestas de mundo/malha formem esse caminho. Seleções ramificadas ou desconectadas são rejeitadas com uma mensagem explicativa.

2. Clique em **Varredura por Caminho** na barra de ferramentas ou no menu de plugins para abrir **Parâmetros da Varredura por Caminho**.

3. Configure os parâmetros da varredura:

   * **Diâmetros de Início:** Defina o **Diâmetro externo inicial:** e o **Diâmetro interno inicial:** (`0.0` a `1000.0`).

   * **Diâmetros de Fim:** Defina o **Diâmetro externo final:** e o **Diâmetro interno final:** (`0.0` a `1000.0`).

   * **Número de segmentos:** Defina a quantidade de lados ao redor da seção transversal (`3`–`360`).

   * **Ângulo de rotação do perfil:** Ajuste o deslocamento angular em graus (`-360°`–`360°`) para alinhar vértices ou lados planos do polígono conforme necessário (por exemplo, `45°` em um perfil de `4` segmentos).

   * **Construir parede interna:** Marque para construir um furo interno e tampas anulares; desmarque para construir apenas a superfície externa e as tampas.

   * **Nome da camada do caminho:** Informe o nome de uma camada para atribuir às arestas do caminho de origem (padrão `XCLINE`), ou deixe em branco (`Em branco para nenhuma`) para ignorar a atribuição de camada.

   * **Mover caminho para o grupo da varredura:** Marque para colocar a malha gerada em um grupo nomeado registrado na cena e remover as arestas do caminho da malha solta; desmarque para fazer a varredura diretamente na malha ativa da cena.

4. Clique em **OK** para gerar a geometria da varredura e confira a janela de conclusão informando quantas faces foram criadas.

## Regras de Validação de Diâmetros

Para cada extremidade (**Início** e **Fim**) quando a construção da parede interna estiver habilitada:

* **Ambos os diâmetros zerados:** Bloqueado com um aviso (`{end}: dois diâmetros zero não são permitidos!`).

* **Diâmetros externo e interno iguais:** O diâmetro interno é redefinido para `0.0` com um aviso informativo para evitar paredes coincidentes de espessura zero.

* **Diâmetro interno maior que o diâmetro externo:** Os valores são trocados automaticamente com um aviso informativo.

Quando **Construir parede interna** estiver desmarcado, o diâmetro externo deve ser maior que zero e os diâmetros internos são tratados como `0.0`.


## Solução de Problemas

* **"A implementação da varredura não foi carregada."**: Verifique se `path_sweep.py` está presente na pasta do plugin e não possui erros de sintaxe ou indentação.

* **"O caminho selecionado ramifica-se ou não é contínuo! Não é possível criar a extrusão. Selecione um único caminho contínuo."**: Garanta que cada vértice ao longo da seleção tenha grau `1` (extremidades de um caminho aberto) ou `2` (vértices internos ou circuito fechado), sem junções em T, trechos desconectados ou falhas.

* **"O caminho contém segmentos de comprimento nulo."** / **"O caminho deve ter pelo menos dois pontos."**: Verifique se as arestas selecionadas têm comprimento não nulo e formam um caminho válido com pelo menos dois pontos.

* **Aviso de limite de triângulos**: Reduza o **Número de segmentos:** ou simplifique caminhos densos quando a contagem estimada de triângulos ultrapassar `1.000.000`.