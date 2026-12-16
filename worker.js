// Porteiro simples: pede utilizador/palavra-passe (qualquer utilizador; a palavra-passe é o segredo PASSWORD
// definido no Cloudflare). Se PASSWORD não estiver definido, a página fica aberta.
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
    return env.ASSETS.fetch(request);
  },
};
