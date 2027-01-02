<p align="center">
  <img src="brand/app-icon-wave.svg" width="128" alt="Mascote do Dactyl: um pequeno pterodáctilo branco em um quadrado com degradê de azul a pêssego">
</p>

<h1 align="center">dactyl</h1>

<p align="center"><em>Multiplexador de terminal de código aberto para agentes de código, com a base do Herdr, os padrões do Rex e o seu fluxo em mente</em></p>

<p align="center">
  <a href="https://dactyl.fly">Docs</a> |
  <a href="DESIGN.md">Design</a> |
  ⭐ no <a href="https://github.com/matmanna/dactyl">GitHub</a> é muito bem-vinda! :D
</p>

<p align="center"><a href="README.md">English</a> | <a href="README.zh-CN.md">简体中文</a> | <a href="README.ja.md">日本語</a> | <a href="README.pt-BR.md">Português (Brasil)</a> | <a href="README.es.md">Español</a></p>

Um terminal de desktop para quem roda vários agentes de código entre a máquina local e máquinas remotas. Ele parte do servidor do Herdr e busca a simplicidade e o acabamento do Rex, em código aberto. Está em beta: [o que funciona](https://dactyl.fly/compare) e [o que falta](https://dactyl.fly/roadmap).

<p align="center">
  <a href="https://youtu.be/oC3T5oFub-k"><img src="brand/film-thumbnail.webp" width="100%" alt="O mascote do Dactyl dormindo, desenhado em pixels brilhantes, com um botão de play do YouTube"></a>
</p>

<p align="center"><a href="https://youtu.be/oC3T5oFub-k">Assista ao vídeo de 60 segundos</a></p>

## Instalação

Linux e macOS:

```sh
curl -fsSL https://get.dactyl.fly | sh
```

Atualize com `dactyl update`.

<details>
<summary>Linux</summary>

- x86_64 ou ARM de 64 bits, com glibc 2.35 ou mais nova e um driver Vulkan
- A linha acima instala para um usuário. Os pacotes apt e dnf são para o sistema inteiro, e o apt ou o dnf os atualiza
- [O que mais é necessário](https://dactyl.fly/start#what-you-need)

</details>

<details>
<summary>macOS</summary>

```sh
curl -fsSL https://get.dactyl.fly | sh
```

- Depois abra o Dactyl pela pasta Applications da sua pasta pessoal, ou pelo Spotlight
- Apple silicon e macOS 12 ou mais novo
- Precisa das ferramentas de linha de comando da Apple (`xcode-select --install`), que trazem o python 3
- Instala para um usuário
- [O que é instalado e o que falta lá](services/install/README.md#macos-apple-silicon)

</details>

<details>
<summary>Windows</summary>

```sh
powershell -c "irm https://get.dactyl.fly/install.ps1 | iex"
```

- Depois abra o Dactyl pelo menu Iniciar
- x86_64 e o cliente OpenSSH, para o `ssh-keygen`
- Traz a janela e o dactyl-core. Lá o `dactyl` só tem `update`: sem hooks de agentes, comando `rex`, lua, plugins ou painel de navegador. A lista de portas e as notificações de desktop também não existem

</details>

<details>
<summary>Debian, Ubuntu</summary>

```sh
sudo curl -fsSLo /etc/apt/sources.list.d/dactyl.sources https://get.dactyl.fly/dactyl.sources
sudo apt update && sudo apt install dactyl
```

</details>

<details>
<summary>Fedora</summary>

```sh
sudo curl -fsSLo /etc/yum.repos.d/dactyl.repo https://get.dactyl.fly/dactyl.repo
sudo dnf install dactyl
```

</details>

<details>
<summary>Nix</summary>

```sh
nix profile install github:matmanna/dactyl
```

No NixOS ou com o Home Manager, adicione `github:matmanna/dactyl` como o input `dactyl` do flake e depois:

```nix
imports = [ inputs.dactyl.nixosModules.default ]; # homeModules.default for home-manager
programs.dactyl.enable = true;
```

- Precisa dos flakes ativados
- O módulo só instala o pacote (e no NixOS ativa `hardware.graphics`). Ele não grava nenhuma das suas configurações
- `programs.dactyl.package` escolhe outra compilação: `dactyl-source-core`, nos pacotes do flake, tem o dactyl-core compilado do código-fonte. O app da janela é sempre o binário de quem o publica. Os textos e imagens dele que `clients/linux/setup/names.json` lista são substituídos
- Feito para o NixOS. Em outros sistemas a janela não encontra seu driver de vídeo, então use uma das outras opções

</details>

## O que ele faz

<table width="100%">
<tr><td width="50%" valign="top"><img src="site/img/09-notification.gif" width="100%" alt="Uma notificação diz que um agente precisa de permissão; um clique abre o painel dele"></td><td width="50%" valign="top"><img src="site/img/03-activity.gif" width="100%" alt="A visão activity lista os agentes; cliques alternam entre duas sessões"></td></tr>
<tr><td width="50%" valign="top"><b>Precisa de você.</b> Cada painel, aba e sessão mostra se o agente está trabalhando, bloqueado, com falha ou pronto. Um clique na notificação abre o painel dele.</td><td width="50%" valign="top"><b>Activity (atividade).</b> Só os agentes que precisam de você, estão trabalhando ou acabaram de terminar.</td></tr>
<tr><td width="50%" valign="top"><img src="site/img/07-sidebar.gif" width="100%" alt="A visão se aproxima de uma sessão na barra lateral quando o agente pede permissão e os ícones pulam; depois a barra lateral fecha e as abas vão para a barra superior"></td><td width="50%" valign="top"><img src="site/img/11-restart.gif" width="100%" alt="Fechar a janela do Dactyl mantém os terminais rodando; depois que o servidor para, o agente é retomado e um programa listado inicia de novo"></td></tr>
<tr><td width="50%" valign="top"><b>Barra lateral.</b> Sessões de todas as máquinas, com suas abas. Feche-a e as abas vão para a barra superior.</td><td width="50%" valign="top"><b>Reinícios.</b> Os terminais continuam rodando quando a janela fecha. Depois que o servidor reinicia, os agentes são retomados e os outros programas são relançados, segundo regras.</td></tr>
<tr><td width="50%" valign="top"><img src="site/img/02-command-palette.gif" width="100%" alt="Digitar na paleta de comandos reduz a lista a zoom pane, que faz um painel ocupar a janela"></td><td width="50%" valign="top"><img src="site/img/01-panes.gif" width="100%" alt="O divisor de um painel é arrastado, depois dois painéis trocam de lugar e voltam"></td></tr>
<tr><td width="50%" valign="top"><b>Paleta de comandos.</b> Todos os comandos, sessões e configurações em um só campo.</td><td width="50%" valign="top"><b>Painéis.</b> Arraste um divisor para redimensionar, ou um painel pela alça para trocar de lugar.</td></tr>
<tr><td width="50%" valign="top"><img src="site/img/10-appearance.gif" width="100%" alt="A janela muda de escura para clara e volta, pela paleta de comandos"></td><td width="50%" valign="top"><img src="site/img/05-ports.webp" width="100%" alt="Uma lista das portas em que uma sessão está escutando"></td></tr>
<tr><td width="50%" valign="top"><b>Visuais.</b> Dark, charcoal, night, mocha e light. Os layouts, temas e mods do Herdr também funcionam.</td><td width="50%" valign="top"><b>Portas.</b> Em que uma sessão está escutando, para abrir, copiar ou encaminhar.</td></tr>
<tr><td width="50%" valign="top"><img src="site/img/04-glass.webp" width="100%" alt="Uma janela translúcida com a área de trabalho aparecendo através dela"></td><td width="50%" valign="top"><img src="site/img/12-worktrees.gif" width="100%" alt="Criando uma sessão para um novo branch do git pela lista de worktrees, depois removendo-a"></td></tr>
<tr><td width="50%" valign="top"><b>Vidro.</b> A área de trabalho aparece através da janela.</td><td width="50%" valign="top"><b>Worktrees do git.</b> Uma sessão por branch, criada e removida em uma única lista. Cada uma fica sob o seu repositório na barra lateral.</td></tr>
<tr><td width="50%" valign="top"><img src="site/img/14-shortcuts.gif" width="100%" alt="Abrindo a lista de atalhos pelas configurações e filtrando por divisões de painel"></td><td width="50%" valign="top"><img src="site/img/16-compat.webp" width="100%" alt="Celulares e janelas entram e saem: a janela do Dactyl com o Herdr mobile, depois o Rex mobile, o app do Herdr, um servidor Rex ao lado do dactyl-core e, por fim, todos juntos"></td></tr>
<tr><td width="50%" valign="top"><b>Atalhos de teclado.</b> A maioria dos do Rex funciona desde o início. As configurações listam todos e abrem o arquivo para mudá-los.</td><td width="50%" valign="top"><b>Funciona com Herdr e Rex.</b> Combine a janela do Dactyl, o app do Herdr, o Herdr mobile, o dactyl-core e servidores Rex. O Rex mobile se conecta por uma ponte.</td></tr>
<tr><td width="50%" valign="top"><img src="site/img/13-custom-blocks.webp" width="100%" alt="Um quadro de deploy desenhado por um script Lua em um painel ao lado de um terminal"></td><td width="50%" valign="top"><img src="site/img/15-rex-cli.webp" width="100%" alt="O comando dactyl criando uma sessão, digitando nela e lendo sua tela, ao lado de um script Lua que roda duas verificações, cada uma em sua aba"></td></tr>
<tr><td width="50%" valign="top"><b>Blocos Rex personalizados</b> <i>[experimental]</i><b>.</b> Painéis desenhados pelos seus próprios scripts Lua, definidos com o <code>rex.block_type</code> do Rex.</td><td width="50%" valign="top"><b>CLI e scripts compatíveis com o Rex</b> <i>[experimental]</i><b>.</b> O <code>dactyl</code> aceita os comandos do Rex e roda os scripts Lua dele.</td></tr>
<tr><td width="50%" valign="top"><img src="site/public/img/browser-split.webp" width="100%" alt="Um terminal à esquerda e uma página web no painel à direita"></td><td width="50%" valign="top"><img src="site/img/17-plugins.webp" width="100%" alt="Um terminal onde o dactyl plugin add instalou um plugin, um agente de código trabalhando abaixo e a lista de pull requests do plugin no painel à direita"></td></tr>
<tr><td width="50%" valign="top"><b>Painel de navegador.</b> <code>dactyl browser localhost:3000</code>, ou ctrl+clique em um link de localhost, abre a página ao lado do terminal. Ele tem abas, e nas configurações você escolhe o navegador e se usa logins próprios ou os do seu navegador.</td><td width="50%" valign="top"><b>Plugins</b> <i>[experimental]</i><b>.</b> <code>dactyl plugin add owner/repo</code>, ou <code>Add plugin</code> (adicionar plugin) na paleta de comandos, adiciona blocos e comandos a partir de um repositório git. Funciona com plugins escritos para o Rex.</td></tr>
</table>

## Benchmarks

Os servidores no mesmo computador, com a mesma carga. Quanto menor, melhor, exceto na taxa de saída.

| | Dactyl | Herdr | Rex |
| --- | --- | --- | --- |
| Abrir 50 terminais | 0.22 s | 0.21 s | 1.34 s |
| Memória com 50 terminais | 23 MB | 16 MB | 83 MB |
| Taxa de saída | 51 MB/s | 44 MB/s | 51 MB/s |
| Reinício do servidor | 56 ms | 70 ms | 237 ms |
| Os programas continuam rodando durante ele | Sim | Sim | Não |

## Site de documentação

- `cd site && pnpm install`
- `pnpm dev --port 4173`
- `pnpm build` grava os arquivos estáticos em `site/dist/public`

## Contribua

- [Compile a partir do código-fonte, e o que há em cada pasta](https://dactyl.fly/contribute)
- Verificações e pull requests: [CONTRIBUTING.md](CONTRIBUTING.md)
- Relatos de segurança: [SECURITY.md](SECURITY.md)

## Licença

- MIT, veja `LICENSE`
- Os logotipos de programas em `brand/icons/` e `clients/linux/icons/` pertencem aos seus donos e não são cobertos pela licença MIT
- O Dactyl não tem afiliação com o Herdr, a Superlogical (Rex) ou os criadores dos programas que ele mostra
