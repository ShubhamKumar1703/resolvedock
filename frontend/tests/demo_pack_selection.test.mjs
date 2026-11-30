import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

import { sortDemoPurchaseOrdersFirst } from "../src/lib/liveSessionState.ts";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const FRONTEND_SRC = path.resolve(__dirname, "../src");

function readSrc(relPath) {
  return fs.readFileSync(path.join(FRONTEND_SRC, relPath), "utf8");
}

test("sortDemoPurchaseOrdersFirst puts PO-DEMO-01..07 before PO-7842 in deterministic order", () => {
  const input = [
    { po_id: "PO-7842" },
    { po_id: "PO-DEMO-07" },
    { po_id: "PO-DEMO-06" },
    { po_id: "PO-DEMO-01" },
    { po_id: "PO-DEMO-03" },
    { po_id: "PO-DEMO-02" },
    { po_id: "PO-DEMO-05" },
    { po_id: "PO-DEMO-04" },
  ];
  const sorted = sortDemoPurchaseOrdersFirst(input).map((item) => item.po_id);
  assert.deepEqual(sorted, [
    "PO-DEMO-01",
    "PO-DEMO-02",
    "PO-DEMO-03",
    "PO-DEMO-04",
    "PO-DEMO-05",
    "PO-DEMO-06",
    "PO-DEMO-07",
    "PO-7842",
  ]);
});

test("receiving page supports switching across all seven demo POs and isolates case UI", () => {
  const receivingSrc = readSrc("app/receiving/page.tsx");
  assert.match(receivingSrc, /listPurchaseOrders\(getIdToken\)/);
  assert.match(receivingSrc, /aria-label="Select demo scenario or purchase order"/);
  assert.match(receivingSrc, /handleSelectPo/);
  assert.match(receivingSrc, /handleSelectPo[\s\S]*?resetCaseScopedUi\(\)/);
  assert.match(receivingSrc, /const targetPoId = selectedPoId \|\| DEFAULT_PO_ID/);
});

test("supervisor page loads inventory balance dynamically from active case warehouse and SKU", () => {
  const supervisorSrc = readSrc("app/supervisor/page.tsx");
  assert.match(supervisorSrc, /fetchInventoryBalance\(targetWarehouse, targetSku, getIdToken\)/);
  assert.match(supervisorSrc, /fetchInventoryBalance\(nextWh, nextSku, getIdToken\)/);
  assert.match(supervisorSrc, /Live Warehouse Balance \(\{balanceTarget\.warehouseId\} \/ \{balanceTarget\.sku\}\):/);
  assert.match(supervisorSrc, /c\.po_snapshot\.sku_name/);
});

test("useGeminiLive and receiving page expose real audio-stream and interruption diagnostics", () => {
  const hookSrc = readSrc("hooks/useGeminiLive.ts");
  const receivingSrc = readSrc("app/receiving/page.tsx");

  assert.match(hookSrc, /audioChunksSent/);
  assert.match(hookSrc, /agentResponseStatus/);
  assert.match(receivingSrc, /Audio: streaming \(\$\{live\.audioChunksSent\}\)/);
  assert.match(receivingSrc, /Audio: PTT gated \(\$\{live\.audioChunksSent\}\)/);
  assert.match(receivingSrc, /Agent interrupted/);
});
