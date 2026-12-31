import json
import os
import re
import sys

src = sys.argv[1]
out = sys.argv[2]

W, K = '#FFFFFF', '#111111'
CATS = {
    'Agents': {
        'claude-code': ('Claude Code', '#D9643A', W), 'codex': ('Codex', '#F4F4F2', K), 'opencode': ('OpenCode', '#F4F4F2', K),
        'pi': ('Pi', '#ECE7E4', K), 'crush': ('Crush', '#8658F2', W), 'gemini': ('Gemini', W, '#3B6BF5'),
        'cursor': ('Cursor', '#16171A', W), 'amp': ('Amp', '#F34E3F', W), 'copilot': ('Copilot', '#1F2328', W),
        'goose': ('Goose', '#F4F4F2', K), 'droid': ('Droid', '#E8E2D6', K), 'devin': ('Devin', '#2B5CE6', W),
        'kiro': ('Kiro', '#7B4DFF', W), 'junie': ('Junie', '#48E054', K), 'grok': ('Grok', K, W),
        'mistral': ('Mistral', '#FA520F', W), 'ollama': ('Ollama', W, K), 'hugging-face': ('Hugging Face', '#FFD21E', K),
        'llama': ('Llama', '#5B6CFF', W), 'fx': ('fx', K, W), 'bob': ('Bob', '#0F62FE', W),
        'omp': ('omp', '#1A1524', '#F84FCC'),
    },
    'Languages': {
        'python': ('Python', '#3776AB', '#FFD95A'), 'rust': ('Rust', '#201C1A', '#F2A26B'), 'go': ('Go', '#00ADD8', W),
        'typescript': ('TypeScript', '#3178C6', W), 'javascript': ('JavaScript', '#F7DF1E', K), 'node': ('Node', '#3C873A', W), 'deno': ('Deno', K, W),
        'ruby': ('Ruby', '#CC342D', W), 'swift': ('Swift', '#F05138', W), 'zig': ('Zig', '#F7A41D', K),
        'php': ('PHP', '#777BB4', W), 'elixir': ('Elixir', '#6E4A7E', W), 'dart': ('Dart', '#0175C2', W),
        'julia': ('Julia', '#9558B2', W), 'clang': ('Clang', '#5C6BC0', W),
    },
    'Files and data': {
        'folder': ('Folder', '#4C8DF6', W), 'file': ('File', '#5B6170', W), 'json': ('JSON', '#F2B01E', K),
        'markdown': ('Markdown', '#2F3542', W), 'image': ('Image', '#C851A8', W), 'logs': ('Logs', '#3A3F4B', '#B7C0D0'),
        'tests': ('Tests', '#2EAD5B', W), 'package': ('Package', '#B7791F', W), 'secrets': ('Secrets', '#C0392B', W),
        'database': ('Database', '#0E9F8E', W), 'postgres': ('Postgres', '#336791', W), 'redis': ('Redis', '#D82C20', W),
        'sqlite': ('SQLite', '#0F80CC', W), 'duckdb': ('DuckDB', '#FFF000', K), 'snowflake': ('Snowflake', '#29B5E8', W),
        'dbcli': ('dbcli', '#37474F', W), 'jupyter': ('Jupyter', '#F37726', W), 'd2': ('D2', '#4A6FF3', W),
        'notion': ('Notion', W, K),
    },
    'Editors and terminal programs': {
        'shell': ('Shell', '#2B2D33', '#7EE08A'), 'neovim': ('Neovim', '#4E9A3F', W), 'vim': ('Vim', '#019733', W),
        'helix': ('Helix', '#6B4FA0', W), 'emacs': ('Emacs', '#7F5AB6', W), 'sublime': ('Sublime', '#FF9800', '#3A2A1A'),
        'micro': ('micro', '#2E3192', W), 'kakoune': ('Kakoune', '#D75F5F', W),
        'xcode': ('Xcode', '#1575F9', W), 'yazi': ('Yazi', '#1F2430', W), 'bat': ('bat', '#3A3F4B', W),
        'delta': ('delta', '#2D333B', '#7EE08A'), 'htop': ('htop', '#2E8B57', W), 'btop': ('btop', '#C2185B', W),
        'k9s': ('K9s', '#F5A623', K), 'rclone': ('rclone', '#3F79AD', W), 'browser': ('Browser', '#2F6BFF', W),
        'gnu': ('GNU', '#A42E2B', W),
    },
    'Version control and builds': {
        'git': ('Git', '#F05032', W), 'github': ('GitHub', '#1F2328', W), 'gitlab': ('GitLab', '#FC6D26', W),
        'jj': ('Jujutsu', '#E8EEF7', '#042652'), 'git-butler': ('GitButler', '#2B6F6A', W), 'git-changes': ('Git changes', '#34A853', W),
        'buildkite': ('Buildkite', '#14CC80', K), 'depot': ('Depot', '#F2C94C', K), 'bazel': ('Bazel', '#43A047', W),
        'gradle': ('Gradle', '#02303A', W), 'turborepo': ('Turborepo', '#1E1B2E', W), 'moon': ('moon', '#6F53F3', W),
        'task': ('Task', '#29BEB0', W), 'nix': ('Nix', '#5277C3', W), 'homebrew': ('Homebrew', '#FBB040', '#2E2A24'),
        'mise': ('mise', '#2A2D3A', '#00E0B8'), 'uv': ('uv', '#261230', '#DE5FE9'), 'pixi': ('Pixi', '#FFD43B', K),
        'bun': ('Bun', '#1F1A17', '#3B2F2F'), 'pnpm': ('pnpm', '#F9AD00', K),
    },
    'Frameworks and platforms': {
        'vite': ('Vite', '#646CFF', W), 'expo': ('Expo', K, W), 'flutter': ('Flutter', '#027DFD', W),
        'android': ('Android', '#3DDC84', '#0B3D24'), 'unreal-engine': ('Unreal Engine', '#0E1128', W), 'mastra': ('Mastra', K, W),
        'nextflow': ('Nextflow', '#24B064', W), 'shopify': ('Shopify', '#95BF47', W), 'stripe': ('Stripe', '#635BFF', W),
        'sanity': ('Sanity', '#F03E2F', W),
    },
    'Deployment and infrastructure': {
        'docker': ('Docker', '#1D63ED', W), 'podman': ('Podman', '#892CA0', W), 'orbstack': ('OrbStack', '#5E5CE6', W),
        'kubernetes': ('Kubernetes', '#326CE5', W), 'tilt': ('Tilt', '#20BA31', W), 'terraform': ('Terraform', '#7B42BC', W),
        'packer': ('Packer', '#02A8EF', W), 'vagrant': ('Vagrant', '#1868F2', W), 'vault': ('Vault', '#FFEC6E', K),
        'consul': ('Consul', '#E03875', W), 'nomad': ('Nomad', '#06D092', K), 'waypoint': ('Waypoint', '#14C6CB', K),
        'vercel': ('Vercel', K, W), 'cloudflare': ('Cloudflare', '#F6821F', W), 'railway': ('Railway', '#2B1B4D', W),
        'render': ('Render', '#4351E8', W), 'heroku': ('Heroku', '#430098', W), 'azure': ('Azure', '#0078D4', W),
        'modal': ('Modal', '#7FEE64', K), 'tailscale': ('Tailscale', '#242424', W), 'caddy': ('Caddy', '#1F88C0', W),
        'datadog': ('Datadog', '#632CA6', W),
    },
}
S = {n: (bg, fg) for c in CATS.values() for n, (_, bg, fg) in c.items()}

SLETTER = 'M26 12.2c-.8-1.6-2.3-2.4-4.2-2.4-2.3 0-3.9 1.2-3.9 3 0 4.3 8.4 2 8.4 6.5 0 1.9-1.8 3.1-4.2 3.1-2.2 0-3.9-.9-4.7-2.7'
OWN = {
    'shell': 'M8 9.5l7 6.1-7 6.1M17.5 22h7',
    'folder': 'M4 9.5a2 2 0 0 1 2-2h6l2.5 3h10.75a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2Z',
    'file': 'M9 4.5h8.5l5.75 5.75V25a1.75 1.75 0 0 1-1.75 1.75H9A1.75 1.75 0 0 1 7.25 25V6.25A1.75 1.75 0 0 1 9 4.5ZM17 5v6h6',
    'json': 'M12 6c-3 0-3.5 1.5-3.5 4v2.5c0 1.8-1 3-2.5 3.1 1.5.1 2.5 1.3 2.5 3.1V21c0 2.5.5 4 3.5 4M19.25 6c3 0 3.5 1.5 3.5 4v2.5c0 1.8 1 3 2.5 3.1-1.5.1-2.5 1.3-2.5 3.1V21c0 2.5-.5 4-3.5 4',
    'markdown': 'M4.5 21.5v-12l5.5 6.5 5.5-6.5v12M22.5 9.5v11M18.5 17l4 4.5 4-4.5',
    'database': 'M6 9c0-2.2 4.3-4 9.6-4s9.6 1.8 9.6 4-4.3 4-9.6 4S6 11.2 6 9ZM6 9v13c0 2.2 4.3 4 9.6 4s9.6-1.8 9.6-4V9M6 15.5c0 2.2 4.3 4 9.6 4s9.6-1.8 9.6-4',
    'logs': 'M6 8.5h19M6 13.5h13M6 18.5h19M6 23.5h9',
    'tests': 'M15.6 4.5a11.1 11.1 0 1 0 .01 0ZM10.5 16l3.6 3.6 6.8-7.6',
    'package': 'M15.6 4.5l10 5v12l-10 5-10-5v-12ZM5.6 9.5l10 5 10-5M15.6 14.5v12',
    'secrets': 'M9.5 14.5v-4a6.1 6.1 0 0 1 12.2 0v4M7.5 14.5h16.2v11H7.5Z',
    'image': 'M5.5 7h20.25v17.25H5.5ZM5.5 20l6-6 5 5 3-3 6.25 5.5',
    'typescript': 'M5.5 10h9.5M10.25 10v12.5' + SLETTER,
    'javascript': 'M13.5 10v8.5c0 2.3-1.3 3.7-3.5 3.7-1.9 0-3.2-1-3.7-2.6' + SLETTER,
    'bob': 'M5.2 15.1C5.2 8 9.7 3.85 16 3.85S26.8 8 26.8 15.1M13.3 10.6V4.3M18.7 10.6V4.3M1.6 15.55h28.8M3.4 18.7v4.95c0 2.7 2.25 4.95 5.4 4.95h14.4c3.15 0 5.4-2.25 5.4-4.95V18.7M10.15 20.05h.01M21.85 20.05h.01M13.3 24.2q2.7 1.8 5.4 0',
}
# the block logo omp draws in the terminal, src/ui/welcome/logo.ts of @oh-my-pi/pi-coding-agent 19.9.1 (MIT)
SHAPES = {
    'omp': '<g transform="translate(2.4 4.6) scale(2.2)" fill="{fg}"><path d="M0 0h12v2H9v8H7V2H5v4H3V2H0Z"/><path d="M3 6h2v2H3Z" fill-opacity=".5"/></g>',
}
# marks drawn as an outline get their body filled so they read on the tile
BODY_FILL = {'bun': '#FBF0DF'}
DECKS = {'deck-1': ['shell', 'codex', 'docker', 'github'], 'deck-2': ['claude-code', 'crush', 'neovim', 'postgres'], 'deck-3': ['pi', 'python', 'git'], 'deck-4': ['opencode', 'bun'], 'deck-5': ['codex', 'claude-code', 'shell', 'vercel']}
POS = [(0, 0, -5, 1.0), (52, 3, 3, .94), (94, 5, 8, .89), (130, 7, 12, .85)]
# name: (programs front to back, attention dot)
STACKS = {
    'stack-1': (['claude-code', 'crush', 'shell'], False),
    'stack-2': (['pnpm', 'claude-code'], True),
    'stack-3': (['codex', 'typescript', 'git'], False),
    'stack-4': (['neovim', 'python'], False),
    'stack-5': (['docker', 'postgres', 'redis'], True),
    'stack-6': (['shell'], False),
    'stack-7': (['crush', 'shell', 'claude-code'], False),
    'stack-8': (['vercel', 'vite', 'node'], False),
}
RING = '#17181C'
DOT = '#3B9BFF'


def lum(h):
    r, g, b = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return .2126 * r + .7152 * g + .0722 * b


def rr(x, y, w, h, r):
    return f"M{x+r} {y}H{x+w-r}A{r} {r} 0 0 1 {x+w} {y+r}V{y+h-r}A{r} {r} 0 0 1 {x+w-r} {y+h}H{x+r}A{r} {r} 0 0 1 {x} {y+h-r}V{y+r}A{r} {r} 0 0 1 {x+r} {y}Z"


def glyph(n, fg, p):
    if n in OWN:
        return f'<path d="{OWN[n]}" fill="none" stroke="{fg}" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>'
    if n in SHAPES:
        return SHAPES[n].replace('{fg}', fg)
    t = open(f'{src}/{n}.svg').read()
    inner = re.search(r'<svg[^>]*>(.*)</svg>', t, re.S).group(1)
    if n in BODY_FILL:
        m = re.search(r'<path d="([^"]+)" id="Outline"', inner)
        outer = re.split(r'(?<=[Zz])', m.group(1))[0]
        inner = inner.replace('<g id="Body"', f'<path d="{outer}" fill="{BODY_FILL[n]}"/><g id="Body"', 1)
    inner = inner.replace('#000000', fg)
    inner = re.sub(r' id="(?!linearGradient|radialGradient)[^"]*"', '', inner)
    return inner.replace('linearGradient-', p + 'lg').replace('radialGradient-', p + 'rg')


def body(n, w, p):
    bg, fg = S[n]
    h = 64
    r = 15 if w == 64 else 18
    dark = lum(bg) < 0.08
    light = lum(bg) > 0.8
    edge = 'rgba(255,255,255,0.16)' if dark else ('rgba(0,0,0,0.10)' if light else 'rgba(255,255,255,0)')
    top = 0.10 if (light or dark) else 0.26
    defs = f'<linearGradient id="{p}hi" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity="{top}"/><stop offset="0.5" stop-color="#fff" stop-opacity="0"/><stop offset="1" stop-color="#000" stop-opacity="{0.10 if light else 0.18}"/></linearGradient><radialGradient id="{p}gl" cx="0.28" cy="0.1" r="0.75"><stop offset="0" stop-color="#fff" stop-opacity="{0 if light else (0.08 if dark else 0.22)}"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient><linearGradient id="{p}rim" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity="{0.3 if dark else 0.55}"/><stop offset="0.35" stop-color="#fff" stop-opacity="0"/></linearGradient><filter id="{p}sh" x="-30%" y="-30%" width="160%" height="170%"><feDropShadow dx="0" dy="1.1" stdDeviation="0.9" flood-color="#000" flood-opacity="{0.12 if light else 0.28}"/></filter>'
    t = rr(0, 0, w, h, r)
    shapes = f'<path d="{t}" fill="{bg}"/><path d="{t}" fill="url(#{p}hi)"/><path d="{t}" fill="url(#{p}gl)"/><path d="{rr(.75,.75,w-1.5,h-1.5,r-.75)}" fill="none" stroke="url(#{p}rim)" stroke-width="1.5"/><path d="{rr(.5,.5,w-1,h-1,r-.5)}" fill="none" stroke="{edge}" stroke-width="1"/><g filter="url(#{p}sh)" transform="translate({(w-37.5)/2} 13.25) scale(1.2)">{glyph(n, fg, p)}</g>'
    return defs, shapes


def svg(w, h, defs, shapes):
    return f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{w}" height="{h}" viewBox="0 0 {w} {h}"><defs>{defs}</defs>{shapes}</svg>'


def write(name, text):
    open(os.path.join(out, name + '.svg'), 'w').write(text)


for n in S:
    for w, suf in ((64, ''), (82, '-wide')):
        d, s = body(n, w, 'a')
        write(n + suf, svg(w, 64, d, s))

for name, cards in DECKS.items():
    defs = ''
    parts = []
    for i, n in enumerate(cards):
        x, y, rot, sc = POS[i]
        d, s = body(n, 82, f'c{i}')
        defs += d
        ring = f'<path d="{rr(-3.5,-3.5,89,71,21.5)}" fill="{RING}"/><path d="{rr(-3.5,-3.5,89,71,21.5)}" fill="none" stroke="rgba(255,255,255,0.16)" stroke-width="1"/>'
        parts.append(f'<g transform="translate({x+8} {y+12}) rotate({rot} 41 32) scale({sc})">{ring}{s}</g>')
    write(name, svg(POS[len(cards) - 1][0] + 102, 92, defs, ''.join(reversed(parts))))

for name, (cards, dot) in STACKS.items():
    for fw, prefix in ((64, ''), (82, 'wide-')):
        rear = cards[1:3]
        shapes = ''
        # back sliver first; each sliver is narrower and sits higher
        for depth in range(len(rear), 0, -1):
            bg = S[rear[depth - 1]][0]
            w = fw - 10 * depth
            x = 4 + 5 * depth
            y = 16 - 8 * depth
            shapes += f'<path d="{rr(x-2, y-2, w+4, 34, 12)}" fill="{RING}"/><path d="{rr(x, y, w, 30, 10)}" fill="{bg}"/><path d="{rr(x, y, w, 30, 10)}" fill="#000" fill-opacity="{0.10 * depth}"/>'
        d, s = body(cards[0], fw, 'f')
        fr = 17.5 if fw == 64 else 20.5
        shapes += f'<g transform="translate(4 16)"><path d="{rr(-2.5,-2.5,fw+5,69,fr)}" fill="{RING}"/>{s}</g>'
        if dot:
            shapes += f'<circle cx="{fw}" cy="18" r="9" fill="{RING}"/><circle cx="{fw}" cy="18" r="6" fill="{DOT}"/>'
        write(prefix + name, svg(fw + 12, 84, d, shapes))

print(json.dumps({c: [[n, v[0]] for n, v in items.items()] for c, items in CATS.items()}))
