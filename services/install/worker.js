import script from "./install.sh";

const day = () => new Date().toISOString().slice(0, 10);

export default {
  async fetch(request, env, ctx) {
    const { pathname } = new URL(request.url);
    const agent = request.headers.get("user-agent") || "";
    if (pathname === "/install.sh" || pathname === "/install" || pathname === "/") {
      // curl and wget only: a browser opening the link is not an install
      if (/^(curl|wget)\//i.test(agent)) ctx.waitUntil(count(request, env));
      return new Response(script, { headers: { "content-type": "text/x-shellscript; charset=utf-8", "cache-control": "no-store" } });
    }
    if (pathname === "/install.ps1") {
      if (/powershell/i.test(agent)) ctx.waitUntil(count(request, env));
      return asset(request, env, "/releases/install.ps1");
    }
    if (pathname === "/dactyl.sources") return asset(request, env, "/releases/apt/dactyl.sources");
    if (pathname === "/dactyl.repo") return asset(request, env, "/releases/rpm/dactyl.repo");
    if (pathname === "/uninstall.ps1") return asset(request, env, "/releases/uninstall.ps1");
    if (pathname === "/uninstall" || pathname === "/uninstall.sh") return asset(request, env, "/releases/uninstall.sh");
    if (pathname === "/count") {
      const [total, today] = await Promise.all([env.INSTALLS.get("total"), env.INSTALLS.get(`day:${day()}`)]);
      return Response.json({ total: Number(total || 0), today: Number(today || 0) });
    }
    return new Response("not found\n", { status: 404 });
  },
};

async function asset(request, env, path) {
  const found = await env.ASSETS.fetch(new Request(new URL(path, request.url)));
  return new Response(found.body, { status: found.status, headers: { "content-type": "text/plain; charset=utf-8", "cache-control": "no-store" } });
}

// KV has no atomic increment: two fetches in the same instant can count as one
async function count(request, env) {
  try {
    // the address is only this short-lived limiter's key: it is never stored or logged
    const { success } = await env.LIMIT.limit({ key: request.headers.get("cf-connecting-ip") ?? "none" });
    if (!success) return;
    for (const key of ["total", `day:${day()}`]) {
      await env.INSTALLS.put(key, String(Number((await env.INSTALLS.get(key)) || 0) + 1));
    }
  } catch {}
}
