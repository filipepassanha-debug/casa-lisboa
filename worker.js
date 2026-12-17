// Porteiro simples: pede utilizador/palavra-passe (qualquer utilizador; a palavra-passe é o segredo PASSWORD
// definido no Cloudflare). Se PASSWORD não estiver definido, a página fica aberta.
// /api/partilha/<código>: favoritas, notas e locais partilhados entre os telemóveis que usam o mesmo código.
import { DurableObject } from "cloudflare:workers";

const SYNC = ["favorito", "visitado", "descartado", "nota", "visita"];

export class Partilha extends DurableObject {
  async get(code) { return (await this.ctx.storage.get("c:" + code)) || { marks: {}, locais: { list: [], _t: 0 } }; }
  async merge(code, inc) {
    const cur = await this.get(code);
    for (const [id, m] of Object.entries(inc.marks || {})) {
      if (typeof m !== "object" || !m) continue;
      const old = cur.marks[id];
      if (!old || (+m._t || 0) > (+old._t || 0)) {
        const v = { _t: +m._t || Date.now() };
        SYNC.forEach(k => { if (m[k] !== undefined) v[k] = typeof m[k] === "string" ? m[k].slice(0, 4000) : !!m[k]; });
        cur.marks[id] = v;
      }
    }
    if (inc.locais && Array.isArray(inc.locais.list) && (+inc.locais._t || 0) > (+cur.locais._t || 0)) {
      cur.locais = { _t: +inc.locais._t, list: inc.locais.list.slice(0, 30).map(l => ({
        nome: String(l.nome || "").slice(0, 80), morada: String(l.morada || "").slice(0, 200), lat: +l.lat, lon: +l.lon })) };
    }
    await this.ctx.storage.put("c:" + code, cur);
    return cur;
  }
  async favoritas() {
    const all = await this.ctx.storage.list({ prefix: "c:" });
    const ids = new Set();
    for (const v of all.values()) for (const [id, m] of Object.entries(v.marks || {})) if (m.favorito) ids.add(id);
    return [...ids];
  }
}

const json = (x, s = 200) => new Response(JSON.stringify(x), { status: s, headers: { "content-type": "application/json", "cache-control": "no-store" } });

export default {
  async fetch(request, env) {
    if (env.PASSWORD) {
      const auth = request.headers.get("Authorization") || "";
      let ok = false;
      if (auth.startsWith("Basic ")) {
        try {
          const pass = atob(auth.slice(6)).split(":").slice(1).join(":");
          ok = pass === env.PASSWORD;
        } catch (_) {}
      }
      if (!ok) {
        return new Response("Acesso restrito", {
          status: 401,
          headers: { "WWW-Authenticate": 'Basic realm="Casas em Lisboa", charset="UTF-8"' },
        });
      }
    }
    const url = new URL(request.url);
    if (url.pathname.startsWith("/api/") && env.PARTILHA) {
      const stub = env.PARTILHA.get(env.PARTILHA.idFromName("global"));
      if (url.pathname === "/api/favoritas") return json(await stub.favoritas());
      const m = url.pathname.match(/^\/api\/partilha\/([a-z0-9]{8,32})$/);
      if (!m) return json({ erro: "código inválido" }, 400);
      if (request.method === "GET") return json(await stub.get(m[1]));
      if (request.method === "POST") {
        const body = await request.text();
        if (body.length > 500000) return json({ erro: "demasiado grande" }, 413);
        try { return json(await stub.merge(m[1], JSON.parse(body))); } catch (e) { return json({ erro: "pedido inválido" }, 400); }
      }
      return json({ erro: "método" }, 405);
    }
    return env.ASSETS.fetch(request);
  },
};
