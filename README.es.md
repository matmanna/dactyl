<p align="center">
  <img src="brand/app-icon-wave.svg" width="128" alt="Mascota de Dactyl: un pequeño pterodáctilo blanco sobre un cuadro con degradado de azul a melocotón">
</p>

<h1 align="center">dactyl</h1>

<p align="center"><em>Multiplexor de terminal de código abierto para agentes de programación, con la base de Herdr, los estándares de Rex y tu forma de trabajar en mente</em></p>

<p align="center">
  <a href="https://dactyl.fly">Documentación</a> |
  <a href="DESIGN.md">Diseño</a> |
  ¡Se agradece una ⭐ en <a href="https://github.com/matmanna/dactyl">GitHub</a>! :D
</p>

<p align="center"><a href="README.md">English</a> | <a href="README.zh-CN.md">简体中文</a> | <a href="README.ja.md">日本語</a> | <a href="README.pt-BR.md">Português (Brasil)</a> | <a href="README.es.md">Español</a></p>

Una terminal de escritorio para quienes ejecutan varios agentes de programación entre el equipo local y máquinas remotas. Parte del servidor de Herdr y busca la sencillez y el acabado de Rex, como código abierto. Está en beta: [lo que funciona](https://dactyl.fly/compare) y [lo que falta](https://dactyl.fly/roadmap).

<p align="center">
  <a href="https://youtu.be/oC3T5oFub-k"><img src="brand/film-thumbnail.webp" width="100%" alt="La mascota de Dactyl dormida, dibujada con píxeles brillantes, con un botón de reproducción de YouTube"></a>
</p>

<p align="center"><a href="https://youtu.be/oC3T5oFub-k">Ver el vídeo de 60 segundos</a></p>

## Instalación

Linux y macOS:

```sh
curl -fsSL https://get.dactyl.fly | sh
```

Actualízalo con `dactyl update`.

<details>
<summary>Linux</summary>

- x86_64 o ARM de 64 bits, con glibc 2.35 o posterior y un controlador Vulkan
- La línea de arriba instala para un usuario. Los paquetes de apt y dnf son para todo el sistema, y apt o dnf los actualizan
- [Qué más necesita](https://dactyl.fly/start#what-you-need)

</details>

<details>
<summary>macOS</summary>

```sh
curl -fsSL https://get.dactyl.fly | sh
```

- Después abre Dactyl desde la carpeta Applications de tu carpeta personal, o con Spotlight
- Apple silicon y macOS 12 o posterior
- Necesita las herramientas de línea de comandos de Apple (`xcode-select --install`), que traen python 3
- Se instala para un usuario
- [Qué instala y qué falta allí](services/install/README.md#macos-apple-silicon)

</details>

<details>
<summary>Windows</summary>

```sh
powershell -c "irm https://get.dactyl.fly/install.ps1 | iex"
```

- Después abre Dactyl desde el menú Inicio
- x86_64 y el cliente OpenSSH, para `ssh-keygen`
- Trae la ventana y dactyl-core. Allí `dactyl` solo tiene `update`: no hay hooks de agentes, comando `rex`, lua, plugins ni panel de navegador. También faltan la lista de puertos y las notificaciones de escritorio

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

En NixOS o con Home Manager, añade `github:matmanna/dactyl` como el input `dactyl` del flake y después:

```nix
imports = [ inputs.dactyl.nixosModules.default ]; # homeModules.default for home-manager
programs.dactyl.enable = true;
```

- Necesita los flakes activados
- El módulo solo instala el paquete (y en NixOS activa `hardware.graphics`). No escribe ninguno de tus ajustes
- `programs.dactyl.package` elige otra compilación: `dactyl-source-core`, en los paquetes del flake, tiene dactyl-core compilado desde el código fuente. La aplicación de la ventana es siempre el binario de quien la publica. Las cadenas de texto e imágenes que enumera `clients/linux/setup/names.json` se sustituyen
- Pensado para NixOS. En otros sistemas la ventana no encuentra tu controlador gráfico, así que usa una de las otras opciones

</details>

## Qué hace

<table width="100%">
<tr><td width="50%" valign="top"><img src="site/img/09-notification.gif" width="100%" alt="Una notificación dice que un agente necesita permiso; un clic abre su panel"></td><td width="50%" valign="top"><img src="site/img/03-activity.gif" width="100%" alt="La vista activity enumera los agentes; los clics cambian entre dos sesiones"></td></tr>
<tr><td width="50%" valign="top"><b>Te necesita.</b> Cada panel, pestaña y sesión muestra si su agente está trabajando, bloqueado, ha fallado o ha terminado. Un clic en la notificación abre su panel.</td><td width="50%" valign="top"><b>Activity (actividad).</b> Solo los agentes que te necesitan, están trabajando o acaban de terminar.</td></tr>
<tr><td width="50%" valign="top"><img src="site/img/07-sidebar.gif" width="100%" alt="La vista se acerca a una sesión de la barra lateral cuando su agente pide permiso y sus iconos rebotan; después la barra lateral se cierra y las pestañas pasan a la barra superior"></td><td width="50%" valign="top"><img src="site/img/11-restart.gif" width="100%" alt="Al cerrar la ventana de Dactyl las terminales siguen en marcha; cuando el servidor se detiene, el agente se reanuda y un programa de la lista vuelve a iniciarse"></td></tr>
<tr><td width="50%" valign="top"><b>Barra lateral.</b> Sesiones de todas las máquinas, con sus pestañas. Ciérrala y las pestañas pasan a la barra superior.</td><td width="50%" valign="top"><b>Reinicios.</b> Las terminales siguen en marcha al cerrar la ventana. Tras reiniciar el servidor, los agentes se reanudan y los demás programas se relanzan, según reglas.</td></tr>
<tr><td width="50%" valign="top"><img src="site/img/02-command-palette.gif" width="100%" alt="Al escribir en la paleta de comandos la lista se reduce a zoom pane, que hace que un panel llene la ventana"></td><td width="50%" valign="top"><img src="site/img/01-panes.gif" width="100%" alt="Se arrastra un divisor de panel, luego dos paneles intercambian su sitio y vuelven"></td></tr>
<tr><td width="50%" valign="top"><b>Paleta de comandos.</b> Todos los comandos, sesiones y ajustes desde un solo campo.</td><td width="50%" valign="top"><b>Paneles.</b> Arrastra un divisor para cambiar el tamaño, o un panel por su asa para intercambiarlo.</td></tr>
<tr><td width="50%" valign="top"><img src="site/img/10-appearance.gif" width="100%" alt="La ventana cambia de oscura a clara y vuelve, desde la paleta de comandos"></td><td width="50%" valign="top"><img src="site/img/05-ports.webp" width="100%" alt="Una lista de los puertos en los que escucha una sesión"></td></tr>
<tr><td width="50%" valign="top"><b>Aspectos.</b> Dark, charcoal, night, mocha y light. Los diseños, temas y mods de Herdr también funcionan.</td><td width="50%" valign="top"><b>Puertos.</b> En qué escucha una sesión, para abrir, copiar o redirigir.</td></tr>
<tr><td width="50%" valign="top"><img src="site/img/04-glass.webp" width="100%" alt="Una ventana translúcida que deja ver el escritorio"></td><td width="50%" valign="top"><img src="site/img/12-worktrees.gif" width="100%" alt="Se crea una sesión para una rama nueva de git desde la lista de worktrees y después se elimina"></td></tr>
<tr><td width="50%" valign="top"><b>Cristal.</b> El escritorio se ve a través de la ventana.</td><td width="50%" valign="top"><b>Worktrees de git.</b> Una sesión por rama, creada y eliminada desde una sola lista. Cada una aparece bajo su repositorio en la barra lateral.</td></tr>
<tr><td width="50%" valign="top"><img src="site/img/14-shortcuts.gif" width="100%" alt="Se abre la lista de atajos desde los ajustes y se filtra por divisiones de panel"></td><td width="50%" valign="top"><img src="site/img/16-compat.webp" width="100%" alt="Entran y salen teléfonos y ventanas: la ventana de Dactyl con Herdr mobile, luego Rex mobile, la aplicación de Herdr, un servidor Rex junto a dactyl-core y al final todos a la vez"></td></tr>
<tr><td width="50%" valign="top"><b>Atajos de teclado.</b> La mayoría de los de Rex funcionan desde el principio. Los ajustes los muestran todos y abren el archivo para cambiarlos.</td><td width="50%" valign="top"><b>Funciona con Herdr y Rex.</b> Combina la ventana de Dactyl, la aplicación de Herdr, Herdr mobile, dactyl-core y servidores Rex. Rex mobile se conecta a través de un puente.</td></tr>
<tr><td width="50%" valign="top"><img src="site/img/13-custom-blocks.webp" width="100%" alt="Un tablero de despliegues dibujado por un script de Lua en un panel junto a una terminal"></td><td width="50%" valign="top"><img src="site/img/15-rex-cli.webp" width="100%" alt="El comando dactyl crea una sesión, escribe en ella y lee su pantalla, junto a un script de Lua que ejecuta dos comprobaciones en sus propias pestañas"></td></tr>
<tr><td width="50%" valign="top"><b>Bloques de Rex personalizados</b> <i>[experimental]</i><b>.</b> Paneles dibujados por tus propios scripts de Lua, definidos con <code>rex.block_type</code> de Rex.</td><td width="50%" valign="top"><b>CLI y scripts compatibles con Rex</b> <i>[experimental]</i><b>.</b> <code>dactyl</code> acepta los comandos de Rex y ejecuta sus scripts de Lua.</td></tr>
<tr><td width="50%" valign="top"><img src="site/public/img/browser-split.webp" width="100%" alt="Una terminal a la izquierda y una página web en el panel de la derecha"></td><td width="50%" valign="top"><img src="site/img/17-plugins.webp" width="100%" alt="Una terminal donde dactyl plugin add instaló un plugin, un agente de programación trabajando debajo y la lista de pull requests del plugin en el panel de la derecha"></td></tr>
<tr><td width="50%" valign="top"><b>Panel de navegador.</b> <code>dactyl browser localhost:3000</code>, o ctrl+clic en un enlace a localhost, abre la página junto a la terminal. Tiene pestañas, y en los ajustes eliges el navegador y si usa sus propias sesiones iniciadas o las de tu navegador.</td><td width="50%" valign="top"><b>Plugins</b> <i>[experimental]</i><b>.</b> <code>dactyl plugin add owner/repo</code>, o <code>Add plugin</code> (añadir plugin) en la paleta de comandos, añade bloques y comandos desde un repositorio git. Funciona con plugins escritos para Rex.</td></tr>
</table>

## Benchmarks

Los servidores en un mismo equipo, con la misma carga. Cuanto menor, mejor, salvo en la velocidad de salida.

| | Dactyl | Herdr | Rex |
| --- | --- | --- | --- |
| Abrir 50 terminales | 0.22 s | 0.21 s | 1.34 s |
| Memoria con 50 terminales | 23 MB | 16 MB | 83 MB |
| Velocidad de salida | 51 MB/s | 44 MB/s | 51 MB/s |
| Reinicio del servidor | 56 ms | 70 ms | 237 ms |
| Los programas siguen en marcha durante él | Sí | Sí | No |

## Sitio de documentación

- `cd site && pnpm install`
- `pnpm dev --port 4173`
- `pnpm build` escribe los archivos estáticos en `site/dist/public`

## Contribuir

- [Compilarlo desde el código fuente, y qué hay en cada carpeta](https://dactyl.fly/contribute)
- Comprobaciones y pull requests: [CONTRIBUTING.md](CONTRIBUTING.md)
- Avisos de seguridad: [SECURITY.md](SECURITY.md)

## Licencia

- MIT, consulta `LICENSE`
- Los logotipos de programas en `brand/icons/` y `clients/linux/icons/` pertenecen a sus dueños y no están cubiertos por la licencia MIT
- Dactyl no está afiliado a Herdr, Superlogical (Rex) ni a los creadores de los programas que muestra
