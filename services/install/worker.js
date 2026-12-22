import script from "./install.sh";

const day = () => new Date().toISOString().slice(0, 10);

export default {
  async fetch(request, env, ctx) {
    const { pathname } = new URL(request.url);
    if (pathname === "/install.sh" || pathname === "/install" || pathname === "/") {
      // curl and wget only: a browser opening the link is not an install
      if (/^(curl|wget)\//i.test(request.headers.get("user-agent") || "")) ctx.waitUntil(count(env));
      return new Response(script, { headers: { "content-type": "text/x-shellscript; charset=utf-8", "cache-control": "no-store" } });
    }
    if (pathname === "/count") {
      const [total, today] = await Promise.all([env.INSTALLS.get("total"), env.INSTALLS.get(`day:${day()}`)]);
      return Response.json({ total: Number(total || 0), today: Number(today || 0) });
    }
    return new Response("not found\n", { status: 404 });
  },
};

// KV has no atomic increment: two fetches in the same instant can count as one
async function count(env) {
  for (const key of ["total", `day:${day()}`]) {
    await env.INSTALLS.put(key, String(Number((await env.INSTALLS.get(key)) || 0) + 1));
  }
}
