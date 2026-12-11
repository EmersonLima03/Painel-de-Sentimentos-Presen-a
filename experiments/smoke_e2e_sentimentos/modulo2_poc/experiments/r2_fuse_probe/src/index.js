/**
 * Worker mínimo EXCLUSIVO do probe R2 FUSE.
 * NÃO é o enrollment M2. NÃO toca produto.
 *
 * Padrão: https://developers.cloudflare.com/containers/examples/r2-fuse-mount/
 */
import { Container, getContainer } from "@cloudflare/containers";

export class R2FuseProbe extends Container {
  defaultPort = 8099;
  // Manter acordado o suficiente para phases write → stop → start → verify
  sleepAfter = "5m";
  envVars = {
    AWS_ACCESS_KEY_ID: this.env.AWS_ACCESS_KEY_ID,
    AWS_SECRET_ACCESS_KEY: this.env.AWS_SECRET_ACCESS_KEY,
    R2_BUCKET_NAME: this.env.R2_BUCKET_NAME,
    R2_ACCOUNT_ID: this.env.R2_ACCOUNT_ID,
    PROBE_MODE: "serve",
  };
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    // Instância estável nomeada — mesma DO → mesmo container lógico
    const container = getContainer(env.R2_FUSE_PROBE, "m2-r2-fuse-probe-singleton");

    if (url.pathname === "/" || url.pathname === "/healthz") {
      return container.fetch(request);
    }
    if (url.pathname.startsWith("/probe/")) {
      return container.fetch(request);
    }
    return new Response(
      JSON.stringify({
        ok: true,
        service: "m2-r2-fuse-probe-worker",
        hint: "GET /probe/write then restart container then GET /probe/verify",
      }),
      { headers: { "content-type": "application/json" } },
    );
  },
};
