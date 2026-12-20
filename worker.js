import { paymentRoute } from "./payments.js";
const base = "https://github.com/johnmulder8/Outlook-Hub-Downloads/releases/latest/download/";
export default {
  async fetch(request, env) {
    const path = new URL(request.url).pathname;
    if (path.startsWith("/api/payments/")) return paymentRoute(request, env);
    const file = path === "/download/version" ? "version.json" : path === "/download/windows" ? "OutlookHub-Setup.exe" : path === "/download/windows/sha256" ? "OutlookHub-Setup.exe.sha256" : null;
    if (!file) return env.ASSETS.fetch(request);
    if (!["GET", "HEAD"].includes(request.method)) return new Response("Method not allowed", {status:405, headers:{Allow:"GET, HEAD"}});
    const headers = new Headers();
    for (const key of ["Range", "If-Range"]) {
      if (request.headers.has(key)) headers.set(key, request.headers.get(key));
    }
    try {
      const upstream = await fetch(base + file, {method:request.method, headers, redirect:"follow"});
      if (![200,206,416].includes(upstream.status)) return new Response("Download temporarily unavailable. Please try again later.", {status:503});
      const out = new Headers();
      for (const key of ["Content-Length","Content-Range","Accept-Ranges","ETag","Last-Modified"]) {
        if (upstream.headers.has(key)) out.set(key,upstream.headers.get(key));
      }
      out.set("Content-Type", file === "version.json" ? "application/json" : file.endsWith(".sha256") ? "text/plain; charset=utf-8" : "application/octet-stream");
      out.set("Content-Disposition", 'attachment; filename="' + file + '"');
      out.set("Cache-Control","no-store");
      out.set("X-Content-Type-Options","nosniff");
      return new Response(request.method === "HEAD" ? null : upstream.body,{status:upstream.status,headers:out});
    } catch {
      return new Response("Download temporarily unavailable. Please try again later.", {status:503});
    }
  }
};
