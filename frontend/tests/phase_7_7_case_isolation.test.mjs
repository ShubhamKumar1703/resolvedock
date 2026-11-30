import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

import {
  createEmptyCaseUiState,
  deriveManualQuantityInputs,
  isCurrentLiveSession,
  shouldShowStickyVoiceBar,
} from "../src/lib/liveSessionState.ts";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const FRONTEND_SRC = path.resolve(__dirname, "../src");

function readSrc(relPath) {
  return fs.readFileSync(path.join(FRONTEND_SRC, relPath), "utf8");
}

test("1 & 3. Session guard rejects stale WebSocket events and async resolutions after Case A -> Case B switch", () => {
  // Session started on Case A with sequence #1
  const expectedSeqForCaseA = 1;
  const activeCaseBeforeSwitch = { sessionSeq: 1, activeCaseId: "CASE-A" };
  assert.equal(
    isCurrentLiveSession(activeCaseBeforeSwitch, expectedSeqForCaseA, "CASE-A"),
    true
  );

  // Operator switches to Case B: stopSession increments seq to 2 and activeCaseId becomes CASE-B
  const afterCaseSwitch = { sessionSeq: 2, activeCaseId: "CASE-B" };
  assert.equal(
    isCurrentLiveSession(afterCaseSwitch, expectedSeqForCaseA, "CASE-A"),
    false,
    "Old Case A callbacks must be rejected once Case B is active"
  );

  // Even if a new session starts on Case B (seq 3), Case A events cannot bleed into Case B
  const startedOnCaseB = { sessionSeq: 3, activeCaseId: "CASE-B" };
  assert.equal(isCurrentLiveSession(startedOnCaseB, expectedSeqForCaseA, "CASE-A"), false);
  assert.equal(isCurrentLiveSession(startedOnCaseB, 3, "CASE-B"), true);
});

test("2. useGeminiLive stops old session, detaches handlers, and clears transcripts/errors on caseId change", () => {
  const hookSrc = readSrc("hooks/useGeminiLive.ts");

  assert.match(hookSrc, /useEffect\(\(\)\s*=>\s*\{[\s\S]*?prevCaseIdRef\.current\s*===\s*caseId[\s\S]*?stopSession\(\);[\s\S]*?setTranscripts\(\[\]\);[\s\S]*?setLiveError\(null\);[\s\S]*?setActiveModel\(null\);[\s\S]*?\},\s*\[caseId,\s*stopSession\]\)/);
  assert.match(hookSrc, /ws\.onopen\s*=\s*null;[\s\S]*?ws\.onmessage\s*=\s*null;[\s\S]*?ws\.onerror\s*=\s*null;[\s\S]*?ws\.onclose\s*=\s*null;/);
  assert.match(hookSrc, /msg\.payload\.case\.case_id\s*!==\s*targetCaseId\s*\|\|\s*isStale\(ws\)/);
});

test("4 & 5. Case-scoped UI reset helper clears pending local photo preview and upload banners without touching persisted records", () => {
  const clean = createEmptyCaseUiState();
  assert.deepEqual(clean, {
    selectedFile: null,
    localPreviewUrl: null,
    photoCaption: "",
    photoError: null,
    photoSuccess: null,
    voiceTextInput: "",
    manualNotes: "",
    manualError: null,
    manualStatus: null,
  });

  const receivingSrc = readSrc("app/receiving/page.tsx");
  assert.match(receivingSrc, /const resetCaseScopedUi = useCallback\(/);
  assert.match(receivingSrc, /URL\.revokeObjectURL\(localPreviewUrlRef\.current\)/);
  assert.match(receivingSrc, /fileInputRef\.current\.value\s*=\s*""/);
  assert.match(receivingSrc, /handleCreateCase[\s\S]*?resetCaseScopedUi\(\)/);
  assert.match(receivingSrc, /onChange=\{\(e\)\s*=>\s*\{[\s\S]*?resetCaseScopedUi\(\)/);
});

test("6. Fresh receiving case starts with empty worker observation fields while persisted cases show latest values", () => {
  assert.deepEqual(deriveManualQuantityInputs(null, null), {
    physical: "",
    damaged: "",
  });
  assert.deepEqual(deriveManualQuantityInputs(116, 2), {
    physical: "116",
    damaged: "2",
  });
});

test("7. Empty transcript, caption placeholder, JSX PO fallbacks, and supervisor review-note placeholder do not leak demo answers", () => {
  const receivingSrc = readSrc("app/receiving/page.tsx");
  const supervisorSrc = readSrc("components/supervisor/CaseReviewPanel.tsx");

  for (const leakedToken of ["117", "116", "2 damaged", "2 crushed", "Bay 3"]) {
    assert.equal(
      receivingSrc.includes(leakedToken),
      false,
      `receiving/page.tsx must not contain leaked demo hint "${leakedToken}"`
    );
    assert.equal(
      supervisorSrc.includes(leakedToken),
      false,
      `CaseReviewPanel.tsx must not contain leaked demo hint "${leakedToken}"`
    );
  }

  assert.equal(receivingSrc.includes("?? 120"), false);
  assert.equal(receivingSrc.includes("?? 118"), false);
});

test("8, 9 & 10. Sticky bottom streaming voice control bar and existing-case resumed clarity banner are properly wired", () => {
  assert.equal(shouldShowStickyVoiceBar(null), false);
  assert.equal(shouldShowStickyVoiceBar(undefined), false);
  assert.equal(shouldShowStickyVoiceBar("COMMITTED"), false);
  assert.equal(shouldShowStickyVoiceBar("OPEN"), true);
  assert.equal(shouldShowStickyVoiceBar("PENDING_REVIEW"), true);
  assert.equal(shouldShowStickyVoiceBar("APPROVED"), true);

  const receivingSrc = readSrc("app/receiving/page.tsx");
  assert.match(receivingSrc, /pb-28/);
  assert.match(receivingSrc, /min-h-\[44px\]/);
  assert.match(receivingSrc, /aria-label="Persistent voice session controls"/);
  assert.match(receivingSrc, /setCaseOrigin\("resumed"\)/);
  assert.match(receivingSrc, /setCaseOrigin\("created"\)/);
  assert.match(receivingSrc, /Resumed existing case/);
});
