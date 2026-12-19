#!/usr/bin/env node
// Jalankan Lighthouse (mobile) untuk setiap target di targets.json.
// Hasil: <out>/<slug>.json (laporan JSON mentah Lighthouse) atau <slug>.error.txt.
//
//   node lh_run.mjs --targets targets.json --out out/lighthouse [--chrome-path /path/ke/chrome] [--only slug] [--resume]
import fs from "node:fs";
import path from "node:path";
import process from "node:process";

import lighthouse from "lighthouse";
import * as chromeLauncher from "chrome-launcher";

const CATEGORIES = ["performance", "accessibility", "best-practices", "seo"];
const RUN_TIMEOUT_MS = 150_000;
const MAX_COMPETITORS = 4; // samakan dengan MAX_COMPETITORS di audit.py

function parseArgs(argv) {
  const args = { targets: "targets.json", out: "out/lighthouse", chromePath: process.env.CHROME_PATH || "", resume: false, only: "" };
  for (let i = 2; i < argv.length; i++) {
    const a = argv[i];
    if (a === "--targets") args.targets = argv[++i];
    else if (a === "--out") args.out = argv[++i];
    else if (a === "--chrome-path") args.chromePath = argv[++i];
    else if (a === "--only") args.only = argv[++i];
    else if (a === "--resume") args.resume = true;
    else if (a === "--help" || a === "-h") {
      console.log("node lh_run.mjs --targets targets.json --out out/lighthouse [--chrome-path ...] [--only slug] [--resume]");
      process.exit(0);
    } else {
      console.error(`Argumen tidak dikenal: ${a}`);
      process.exit(2);
    }
  }
  return args;
}

function slugify(text) {
  return String(text || "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "") || "situs";
}

function loadTargets(file) {
  const raw = JSON.parse(fs.readFileSync(file, "utf8"));
  if (!raw.primary || !raw.primary.url) throw new Error("targets.json: 'primary' harus berisi {'url': 'https://...'}");
  const competitors = raw.competitors || [];
  if (competitors.length > MAX_COMPETITORS) throw new Error(`targets.json: maksimal ${MAX_COMPETITORS} kompetitor`);
  const out = [];
  const seen = new Set();
  for (const [role, items] of [["primary", [raw.primary]], ["competitor", competitors]]) {
    for (const item of items) {
      const t = typeof item === "string" ? { url: item } : item;
      if (!/^https?:\/\//.test(t.url || "")) throw new Error(`URL tidak valid: ${t.url}`);
      let slug = slugify(t.slug || new URL(t.url).hostname.replace(/^www\./, ""));
      let n = 2;
      const base = slug;
      while (seen.has(slug)) slug = `${base}-${n++}`;
      seen.add(slug);
      out.push({ role, name: t.name || new URL(t.url).hostname, url: t.url, slug });
    }
  }
  return out;
}

async function runOne(lighthouse, port, target) {
  const flags = {
    port,
    output: "json",
    logLevel: "error",
    onlyCategories: CATEGORIES,
    formFactor: "mobile",
    screenEmulation: { mobile: true, width: 412, height: 823, deviceScaleFactor: 1.75, disabled: false },
    throttlingMethod: "simulate",
  };
  const timeout = new Promise((_, reject) => setTimeout(() => reject(new Error("timeout Lighthouse (150 dtk)")), RUN_TIMEOUT_MS));
  const runner = await Promise.race([lighthouse(target.url, flags), timeout]);
  const lhr = runner.lhr;
  if (lhr.runtimeError && lhr.runtimeError.code) {
    throw new Error(`${lhr.runtimeError.code}: ${lhr.runtimeError.message || ""}`.trim());
  }
  return runner.report;
}

async function main() {
  const args = parseArgs(process.argv);
  const targets = loadTargets(args.targets);
  const outDir = path.resolve(args.out);
  fs.mkdirSync(outDir, { recursive: true });

  const todo = targets.filter((t) => !args.only || t.slug === args.only);
  console.log(`Lighthouse untuk ${todo.length} situs → ${path.relative(process.cwd(), outDir) || "."}`);

  let chrome;
  try {
    chrome = await chromeLauncher.launch({
      chromePath: args.chromePath || undefined,
      chromeFlags: ["--headless=new", "--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage", "--hide-scrollbars"],
    });
  } catch (err) {
    console.error("Gagal menjalankan Chrome. Pasang dependensi (npm install) atau beri --chrome-path.\n" + err.message);
    process.exit(1);
  }

  let failed = 0;
  for (const target of todo) {
    const jsonFile = path.join(outDir, `${target.slug}.json`);
    const errFile = path.join(outDir, `${target.slug}.error.txt`);
    if (args.resume && fs.existsSync(jsonFile)) {
      console.log(`- ${target.name}: sudah ada, dilewati (--resume)`);
      continue;
    }
    for (const f of [jsonFile, errFile]) fs.rmSync(f, { force: true });
    const started = Date.now();
    try {
      const report = await runOne(lighthouse, chrome.port, target);
      const lhr = JSON.parse(report);
      fs.writeFileSync(jsonFile, report);
      fs.rmSync(errFile, { force: true });
      const s = lhr.categories || {};
      const fmt = (k) => Math.round((s[k]?.score ?? 0) * 100);
      console.log(`- ${target.name}: perf ${fmt("performance")} · seo ${fmt("seo")} · a11y ${fmt("accessibility")} · bp ${fmt("best-practices")} (${Math.round((Date.now() - started) / 1000)} dtk)`);
    } catch (err) {
      failed += 1;
      fs.writeFileSync(errFile, String(err.message || err).slice(0, 500));
      console.error(`- ${target.name}: GAGAL — ${err.message}`);
    }
  }
  await chrome.kill();
  console.log(failed ? `Selesai dengan ${failed} kegagalan (audit.py tetap lanjut memakai data yang ada).` : "Selesai.");
  // Jangan gagalkan langkah hanya karena satu situs gagal: audit.py menandai situs itu "tidak dapat diakses".
  process.exit(0);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
