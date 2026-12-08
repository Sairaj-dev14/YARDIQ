import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

import {
  addTruckArrival,
  evaluateYardState,
  fetchInitialState,
  uploadCsvArrivals,
} from "../src/api.js";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");

test("api.js sends expected payloads and rejects HTTP failures cleanly", async () => {
  const originalFetch = globalThis.fetch;
  const calls = [];

  globalThis.fetch = async (url, options = {}) => {
    calls.push({ url, options });
    if (url === "/api/state/evaluate") {
      return new Response(JSON.stringify({ ok: false, detail: "Bad yard state" }), { status: 400 });
    }
    return new Response(JSON.stringify({ ok: true, trucks: [], docks: [] }), { status: 200 });
  };

  try {
    await fetchInitialState();
    assert.equal(calls[0].url, "/api/initial");

    await uploadCsvArrivals("csv", "shift.csv", [{ truck_id: "T1" }], [{ dock_id: "D-01" }]);
    const csvBody = JSON.parse(calls[1].options.body);
    assert.equal(csvBody.filename, "shift.csv");
    assert.equal(csvBody.trucks.length, 1);
    assert.equal(csvBody.docks.length, 1);

    await addTruckArrival([], [], { truck_id: "TRK-9", carrier: "Test" });
    const addBody = JSON.parse(calls[2].options.body);
    assert.equal(addBody.truck_id, "TRK-9");

    await assert.rejects(() => evaluateYardState([], []), /Bad yard state/);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("security headers and CSP are configured in vercel.json and index.html", () => {
  const indexHtml = fs.readFileSync(path.join(ROOT, "index.html"), "utf8");
  assert.match(indexHtml, /<html lang="en">/);
  assert.doesNotMatch(indexHtml, /<script(?![^>]*src=)/i);

  const vercelConfig = JSON.parse(fs.readFileSync(path.join(ROOT, "vercel.json"), "utf8"));
  const headerRules = vercelConfig.headers?.[0]?.headers || [];
  const headerMap = Object.fromEntries(headerRules.map((h) => [h.key, h.value]));

  assert.equal(headerMap["X-Content-Type-Options"], "nosniff");
  assert.equal(headerMap["X-Frame-Options"], "DENY");
  assert.ok(headerMap["Content-Security-Policy"]?.includes("frame-ancestors 'none'"));
  assert.ok(headerMap["Content-Security-Policy"]?.includes("object-src 'none'"));
});

test("frontend components preserve accessibility and safe rendering practices", () => {
  const appJsx = fs.readFileSync(path.join(ROOT, "src/App.jsx"), "utf8");
  const queueJsx = fs.readFileSync(path.join(ROOT, "src/components/QueueView.jsx"), "utf8");
  const activityJsx = fs.readFileSync(path.join(ROOT, "src/components/ActivityView.jsx"), "utf8");
  const allocJsx = fs.readFileSync(path.join(ROOT, "src/components/AllocationView.jsx"), "utf8");
  const stylesCss = fs.readFileSync(path.join(ROOT, "src/styles.css"), "utf8");

  assert.match(appJsx, /href="#main-content"/);
  assert.match(appJsx, /id="main-content"/);
  assert.match(appJsx, /busyRef/);
  assert.match(appJsx, /res\?\.ok === true/);
  assert.match(appJsx, /role=\{feedback\.ok \? "status" : "alert"\}/);

  assert.match(queueJsx, /aria-pressed=\{selected\.includes\(v\)\}/);
  assert.match(queueJsx, /className="sr-only"/);
  assert.match(queueJsx, /Confirm reset/);
  assert.doesNotMatch(queueJsx, /type="file"[^>]*hidden/);

  assert.match(activityJsx, /aria-pressed=\{active\.includes\(k\)\}/);
  assert.match(activityJsx, /Confirm clear/);

  assert.match(allocJsx, /aria-pressed=/);
  assert.match(stylesCss, /\.skip-link/);
  assert.match(stylesCss, /\.sr-only/);
  assert.match(stylesCss, /prefers-reduced-motion/);

  for (const rel of [
    "src/App.jsx",
    "src/api.js",
    "src/components/QueueView.jsx",
    "src/components/ActivityView.jsx",
    "src/components/AllocationView.jsx",
    "src/components/DockGrid.jsx",
    "src/components/Overview.jsx",
    "src/components/AnalyticsView.jsx",
    "src/components/FcfsComparison.jsx",
    "src/components/Sidebar.jsx",
  ]) {
    const src = fs.readFileSync(path.join(ROOT, rel), "utf8");
    assert.doesNotMatch(src, /dangerouslySetInnerHTML/);
    assert.doesNotMatch(src, /\beval\(/);
    assert.doesNotMatch(src, /new Function\(/);
  }
});
