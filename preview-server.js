// Server pratinjau laporan contoh seo-geo-audit (data uji lokal, bukan data live).
// Jalankan: bun run seo-geo-audit/preview-server.js  (port dari $PORT, default 3000)
const fs = require("node:fs");
const path = require("node:path");

const dir = path.join(import.meta.dir, "sample-report");
const files = {
  "/": ["index.html", "text/html; charset=utf-8"],
  "/index.html": ["index.html", "text/html; charset=utf-8"],
  "/data.json": ["data.json", "application/json; charset=utf-8"],
};

const server = Bun.serve({
  hostname: "0.0.0.0",
  port: Number(process.env.PORT || 3000),
  fetch(req) {
    const url = new URL(req.url);
    const entry = files[url.pathname];
    if (!entry) return new Response("not found", { status: 404 });
    const abs = path.join(dir, entry[0]);
    if (!fs.existsSync(abs)) return new Response("laporan contoh belum dibuat", { status: 404 });
    return new Response(Bun.file(abs), { headers: { "content-type": entry[1], "cache-control": "no-store" } });
  },
});
console.log("seo-geo-audit sample report on :" + server.port);
