# ResolveDock — Live Demo Script & Navigation Guide

Keep this open on a second screen or print it. Everything in **bold quotes** is something you say; everything marked 🖱 is something you click; 🎤 is something you speak to the voice agent.

> Labels, button names and sample phrases below were taken from the actual UI source and the Gemini agent's instruction text. Anything I could not verify live is marked ⚠️.

---

## 0. Cheat Sheet (one page)

| Item | Value |
|---|---|
| App URL | http://localhost:3000 |
| Backend health | http://127.0.0.1:8000/api/v1/health |
| Worker login | `operator@resolvedock.demo` (role OPERATOR) — password: the one you just reset |
| Supervisor login | `supervisor@resolvedock.demo` (role SUPERVISOR) — password: the one you just reset |
| Demo PO | **PO-7842** · SKU-001 · Warehouse **WH-BLR-01** |
| Document numbers | PO ordered **120** · ASN declared **118** |
| Count to speak | first say **117**, correct to **116**, damaged **2** |
| Expected result | Physical 116 · Damaged 2 · Good **114** · PO-vs-ASN variance **2** · ASN-vs-Physical **2** |
| Expected inventory after commit | AVAILABLE **+114** · QUALITY_HOLD **+2** · MISSING **0** |
| Browser | Chrome or Edge (needed for microphone) |

**Start commands** (two PowerShell windows):

```powershell
# Window 1 – backend
cd "C:\Program Files\BlackMatter\HellRaiser\resolvedock\backend"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# Window 2 – frontend
cd "C:\Program Files\BlackMatter\HellRaiser\resolvedock\frontend"
npm run start
```

Why the numbers matter (your one-line story): **120 ordered → 118 shipped by supplier → 116 actually arrived → 2 of those are damaged → 114 good.** Three different problems, kept separate, none of them auto-blamed on anyone.

---

## 1. The 30-Second Pitch (say this first, before touching the screen)

> **"In Indian warehouses, receiving problems — short shipments, damaged cartons, wrong counts — are reported by shouting on the dock or scribbling on paper. By the time a supervisor looks at it, the evidence is gone and nobody agrees on the numbers.**
>
> **ResolveDock is not a new WMS. It sits next to your existing WMS. The worker just speaks in Hinglish, uploads a photo of the damage, and the system builds a structured exception case. A supervisor reviews it on one screen and only then does inventory change — with a full audit trail."**

Three ideas to land (repeat them during the demo):
1. **Voice first, Hinglish native** — the worker talks naturally, even corrects themselves.
2. **AI never touches inventory** — Gemini only *records* an observation. Humans approve; the backend commits.
3. **Everything is auditable** — every observation, approval and commit is recorded and cannot be silently edited.

---

## 2. Pre-Demo Checklist (do this 15 minutes before)

- [ ] Both servers running (see §0). Open http://127.0.0.1:8000/api/v1/health → shows `"status":"ok"`.
- [ ] Open http://localhost:3000 → Overview shows green **Online · ResolveDock API v0.1.0**.
- [ ] Use **two separate browser windows**: one normal window for the Worker, one **Incognito/Private** window for the Supervisor (so the two logins do not overwrite each other).
- [ ] Microphone: click the lock icon beside the URL → Microphone → **Allow**. Test it in Windows Sound settings. Use headphones if the room is noisy or echoey (otherwise the agent can hear itself).
- [ ] Have a damage photo ready on the desktop (JPEG / PNG / WebP, **under 10 MB**). A crushed-carton picture works best.
- [ ] Sign in once as each user *before* the demo to confirm the passwords work, then sign out.
- [ ] Check the starting data: Supervisor dashboard should show **0** cases and balances **AVAILABLE 0 / QUALITY_HOLD 0 / MISSING 0**. If a previous test case exists, tell me and I will help you reset to baseline (do not improvise a reset).
- [ ] Close notification pop-ups, set browser zoom to 100%.
- [ ] Keep Wi-Fi stable — the voice session streams live to Google Cloud.

---

## 3. Demo Flow at a Glance

```mermaid
flowchart LR
    A["Overview<br/>(intro)"] --> B["Worker login<br/>operator@..."]
    B --> C["Receiving Dock<br/>New Receiving Case"]
    C --> D["Voice session<br/>speak Hinglish + correct"]
    D --> E["Upload damage photo"]
    E --> F["Agent confirms →<br/>observation saved"]
    F --> G["Supervisor login<br/>supervisor@..."]
    G --> H["Review case<br/>(compare 3 sources)"]
    H --> I["Approve"]
    I --> J["Commit inventory"]
    J --> K["Balances updated<br/>+ Audit trail"]
```

Suggested timing: **~8–10 minutes** total.

| Segment | Time |
|---|---|
| Pitch + Overview | 1 min |
| Worker: case + voice + photo | 3–4 min |
| Supervisor: review + approve + commit | 3 min |
| Audit trail + close | 1–2 min |

---

## 4. Step-by-Step Script

### Part A — Overview (Window 1, 1 minute)

1. 🖱 Open **http://localhost:3000**.
2. **Say:** *"This is the ResolveDock operations console. The green badge confirms the backend is live and connected to our Google Cloud project."*
3. Point at the three cards: **Receiving Dock (Operator)**, **Supervisor Review**, **Exception Cases & Audit Trail**.
4. **Say:** *"Two roles, two workspaces. Roles are checked on the server — a worker cannot open the supervisor screen even by typing the URL."*

### Part B — Worker Signs In (Window 1, 30 seconds)

1. 🖱 Top-right **Sign In** (or go to `/login`).
2. Type `operator@resolvedock.demo` + password → 🖱 **Sign In**.
3. You should land **directly on the Receiving Dock** (`/receiving`). ✅ *(new in Phase 7.5)*
4. Point at the top-right: your email with the **OPERATOR** tag and **Sign Out**.
5. **Say:** *"I'm Ravi, a dock worker. Notice I only see Receiving Dock and Cases — there's no Supervisor Review link for my role."*
   - ✅ Check: the nav bar shows **Overview · Receiving Dock · Cases & Audit** only.

### Part C — Create the Receiving Case (Window 1, 30 seconds)

On the dark header you will see: **PO #7842**, warehouse **WH-BLR-01**, supplier name, challan number, and tiles: **PO Ordered 120 cartons**, **ASN Declared 118 cartons**, **Active Case**, **Case Version**, **Status**.

1. **Say:** *"A truck has arrived for purchase order 7842. The system already knows two documents: the PO says 120 cartons, and the supplier's shipping notice — the ASN — says they sent 118."*
2. 🖱 **New Receiving Case** (teal button, top right of the dark header).
3. Status tile now shows the new case, version **v1**, status **OPEN**.
4. **Say:** *"Now we have a case. Everything that happens from here is attached to it."*

> Note: this build uses a single demo PO (PO-7842). If asked about multiple POs, say: *"The backend already supports listing POs; for this prototype we pinned one seeded PO to keep the demo focused."*

### Part D — Voice Session (Window 1, 2 minutes) 🎤

You will see the **Gemini Live Hinglish Voice Session** panel on the left with badges **WS:** and **Mic:**.

1. 🖱 **Start Voice Session**.
2. Browser asks for microphone → **Allow**.
3. Wait until the badge reads **WS: connected** (a few seconds). The mic indicator will say **Operator mic idle** until you talk.
4. 🎤 **Speak clearly, at normal pace** (this is the example from the UI itself):

   > **"PO 7842 ke against 117 cartons aaye hain... ek second ruko, ek carton double count ho gaya, actual 116 hain, aur 2 damaged hain."**

   *(Translation for the audience: "117 cartons arrived against PO 7842… wait, one carton was double-counted, actually 116, and 2 are damaged.")*
5. Watch the screen:
   - **Operator speaking...** lights up while you talk.
   - Your words appear in the transcript as **OPERATOR**.
   - The agent replies in voice (**ResolveDock speaking...** lights up) and the transcript shows **AGENT**.
6. The agent should read back **physical 116, damaged 2** and ask you to confirm. 🎤 Say:

   > **"Haan, sahi hai. Confirm."** (or "Yes, that's correct, save it.")

7. When the agent saves, a system line appears in the transcript, and the right panel **Persisted Observation & Reconciliation** fills in.
8. **Say while it happens:** *"Notice three things. First, I changed my mind mid-sentence — 117 to 116 — and it kept only the final number. Second, it read the numbers back to me. Third, it will not save anything until I explicitly confirm. The AI is not allowed to guess."*

**Interrupting the agent (optional wow moment):** while the agent is speaking, start talking over it. It should stop and listen. ⚠️ Barge-in has been code-reviewed but not yet tested by me with a real microphone — try it once in rehearsal before showing it.

**If the agent does not hear you or you are in a noisy room:** tick **Push-to-talk (noisy dock mode)**, then **hold** the **Hold to Speak (Push-to-Talk)** button while talking and release when done.

**If voice fails completely (fallback #1):** type into the box *"Type Hinglish/English turn into live Gemini session..."* and press **Send**. Example: `PO 7842 ke against 117 aaye the, actual 116 hain, 2 damaged hain. Confirm.`

### Part E — Upload Damage Photo (Window 1, 1 minute)

Right column, section **Damage Photo Evidence (Private GCS)**.

1. 🖱 **Choose File** → pick your damage photo.
2. A yellow box appears: **"Local preview only (...) — NOT uploaded to GCS yet"**. Point this out: *"It's only previewed locally — not stored yet."*
3. (Optional) type a caption: `2 crushed cartons from Bay 3`.
4. 🖱 **Upload Evidence Photo**.
5. A green message appears: **"Uploaded to private GCS: EVD-… (… bytes, SHA-256 …)"**. Under **Saved GCS Evidence** the photo thumbnail shows.
6. **Say:** *"The photo goes into a private Google Cloud Storage bucket — not a public link. We store a SHA-256 fingerprint, so anyone can later prove the image was not altered. If the voice session is open, the agent is told a photo was attached."*

> Tip: if you want the photo to be referenced by the voice observation, upload it **before** you say "Confirm" in Part D. Either order works for the supervisor — the photo shows in their gallery regardless.

### Part F — Show the Result (Window 1, 1 minute)

Right panel **Persisted Observation & Reconciliation** (shows version **v2** after the first save):

| Tile | Expected |
|---|---|
| Physical | **116** |
| Damaged | **2** |
| Good (Avail) | **114** |
| PO vs ASN Variance | **2** (120 ordered − 118 declared) |
| ASN vs Physical Discrepancy | **2** (118 declared − 116 received) |
| Proposed Missing Movement | **0** — *"Not yet committed; requires supervisor approval"* |

Also **Observation History (Append-Only)** lists `#1 (v2) · 116 physical, 2 damaged [VOICE_GEMINI]`.

**Say:** *"Here's the key insight. The system keeps three separate issues apart: the supplier shipped 2 fewer than ordered; 2 fewer arrived than the supplier declared; and 2 cartons are damaged. We do not add them up or blame the transporter. And notice: inventory has NOT changed. Nothing changes until a supervisor approves."*

Then 🖱 **Sign Out** (top right).

*(Status of the case is now waiting for supervisor review.)*

### Part G — Supervisor Signs In (Window 2 — Incognito, 30 seconds)

1. Open an Incognito window → **http://localhost:3000/login**.
2. `supervisor@resolvedock.demo` + password → **Sign In**.
3. You should land **directly on the Supervisor workspace** (`/supervisor`). ✅ *(new in Phase 7.5)*
4. Point at the nav: **Supervisor Review** is visible now, plus your email with **SUPERVISOR** and **Sign Out** (all fully visible without scrolling).
5. **Say:** *"Now I'm Priya, the warehouse supervisor."*

### Part H — Supervisor Dashboard (Window 2, 1 minute)

Top dark banner: **Warehouse WH-BLR-01 Receiving Exceptions** with **Live Warehouse Balance (WH-BLR-01 / SKU-001)**: `AVAILABLE 0 · QUALITY_HOLD 0 · MISSING 0`.

Below: four counters — **Open Receiving Cases**, **Pending Supervisor Review**, **Approved (Ready to Commit)**, **Committed Cases** — and the **Receiving Exception Queue** table (pending items sorted first).

1. **Say:** *"The supervisor's inbox. One case is waiting. The live balance on top is currently zero — remember that number."*
2. 🖱 Click the case row (`CASE-PO-7842-…`, status **PENDING_REVIEW**).

### Part I — Review the Case (Window 2, 1.5 minutes)

Scroll the review panel (top to bottom). Narrate each block:

| Block | What you see | What to say |
|---|---|---|
| **A. Source Document Comparison** | PO Ordered 120 · ASN Declared 118 · Physical Received 116 · Damaged 2 · Good 114, plus three cards: *PO vs ASN Variance*, *ASN vs Physical Discrepancy*, *Physical Damage* | *"Three sources side by side. The system shows each discrepancy separately and explicitly says liability is not decided automatically."* |
| **B. Append-Only Observation History** | The observation with source `VOICE_GEMINI`, the transcript quote, actor, time | *"Here's the worker's exact spoken words, who said it and when. This can't be edited — corrections create new versions."* |
| **C. Private GCS Photo Evidence** | The photo with its file details and SHA-256 | *"And the damage photo, loaded securely — only logged-in staff can see it."* |
| **D. Reconciliation Movements, Supervisor Approval & Atomic Commit** | **Proposed Inventory Movements (Not Committed Yet)**: AVAILABLE +114, QUALITY_HOLD +2, MISSING 0 | *"This is exactly what will change if I approve — 114 to available stock, 2 to quality hold, nothing marked missing."* |

### Part J — Approve (Window 2, 45 seconds)

1. (Optional) in **Supervisor Review Note / Reason** type: `Verified 116 received and 2 damaged cartons with photo against ASN-7842.`
2. 🖱 **Approve Receiving Exception (v2)**.
3. A confirmation box appears: *"Confirm Supervisor Decision: APPROVED (bound to case_version v2)…"* — read it aloud: *"It tells me this approval only applies to version 2. If the worker changes anything afterwards, my approval becomes invalid."*
4. 🖱 **Confirm APPROVED**.
5. ✅ A green banner **"Recorded APPROVED (APR-…) bound to case version v2."** appears and **stays visible** *(Phase 7.5 fix — if it vanishes immediately, tell me)*. Status becomes **APPROVED**.

(Rejection path, if asked: *"I could click Reject instead — that blocks any inventory change and is also recorded."*)

### Part K — Commit Inventory (Window 2, 45 seconds)

1. A dark box **"Approved for Commit"** shows the approval ID and an **Idempotency Key**.
2. **Say:** *"The idempotency key guarantees that even if my network drops and I click twice, stock is never added twice."*
3. 🖱 **Commit Inventory Transaction** → confirmation box *"Confirm Atomic Firestore Ledger Commit"* → 🖱 **Execute Inventory Commit**.
4. A green **COMMIT SUCCESSFUL** panel appears with Commit Receipt ID, deltas (**+114 AVAIL / +2 HOLD / 0 MISSING**), and **Balance Before → After** `(0/0) → (114/2)`.
5. Scroll to the top: the live balance bar now reads **AVAILABLE 114 · QUALITY_HOLD 2 · MISSING 0**, and **Committed Cases = 1**.
6. **Say:** *"The inventory moved in one atomic database transaction — all or nothing. Available stock is 114, the 2 damaged cartons are in quality hold, and nothing was written off as missing."*

### Part L — Audit Trail (Window 2, 1 minute)

1. At the bottom of the review panel: **Append-Only Audit Trail** — click **Open in Cases & Audit view →** (or the nav link **Cases & Audit**).
2. The **Cases & Audit** page shows the case, a chronological **audit timeline** (case created → observation recorded → photo evidence → approval granted → inventory committed), the **commit receipt**, and the photo gallery.
3. **Say:** *"A regulator, an auditor or the supplier dispute team can replay the whole story: who said what, which photo, who approved, exactly when stock moved."*

### Part M — Close (30 seconds)

> **"So: a worker spoke Hinglish, corrected themselves, attached a photo; Gemini turned that into a structured case; a supervisor reviewed three sources of truth on one screen; and inventory changed once, atomically, with a full audit trail. The AI never had the power to change stock — only humans and deterministic backend rules did. That is ResolveDock."**

Optional: 🖱 **Sign Out** on both windows.

---

## 5. User Journeys (reference)

### 5.1 Worker (OPERATOR) journey

```mermaid
flowchart TD
    W1["Sign in<br/>/login"] --> W2["Auto-land on /receiving"]
    W2 --> W3["See PO-7842 + ASN-7842"]
    W3 --> W4["New Receiving Case → OPEN v1"]
    W4 --> W5["Start Voice Session<br/>(allow mic)"]
    W5 --> W6["Speak count + correction + damage"]
    W6 --> W7["Agent reads back values"]
    W7 --> W8["Worker says 'confirm'"]
    W8 --> W9["Observation saved<br/>case version +1"]
    W4 --> P1["Upload damage photo<br/>(private GCS + SHA-256)"]
    W9 --> W10["Reconciliation shown<br/>status awaits supervisor"]
    P1 --> W10
    W5 -. "voice fails" .-> M1["Fallback: type a turn<br/>or Manual Observation form"]
    M1 --> W9
```

### 5.2 Supervisor journey

```mermaid
flowchart TD
    S1["Sign in<br/>/login"] --> S2["Auto-land on /supervisor"]
    S2 --> S3["See live balances + queue<br/>(PENDING_REVIEW first)"]
    S3 --> S4["Open case"]
    S4 --> S5["Compare PO / ASN / Physical<br/>+ observations + photo"]
    S5 --> S6{"Decision"}
    S6 -->|Approve| S7["Confirm APPROVED<br/>bound to case version"]
    S6 -->|Reject| S9["Confirm REJECTED<br/>no inventory change"]
    S7 --> S8["Commit Inventory Transaction<br/>(idempotent)"]
    S8 --> S10["COMMIT SUCCESSFUL<br/>balances updated"]
    S10 --> S11["Audit trail in Cases & Audit"]
```

### 5.3 What the AI is and is not allowed to do

| Gemini CAN | Gemini CANNOT |
|---|---|
| Understand Hinglish + corrections | Change inventory balances |
| Read back counts for confirmation | Approve or reject anything |
| Save a **confirmed** observation | Save before you confirm out loud |
| Reference photos the backend confirmed | Invent a photo upload |
| — | Decide who is liable, or infer "missing" stock |

---

## 6. Likely Questions from Judges — Suggested Answers

| Question | Answer |
|---|---|
| *Is this replacing our WMS?* | No. It complements the WMS — it handles the receiving **exception** workflow and hands back an approved, auditable result. |
| *What if the AI mis-hears a number?* | It must read back both numbers and get an explicit confirmation before saving. The supervisor then sees the original transcript next to the numbers. A manual form is also available. |
| *What if two people change the case at once?* | Every case has a version. Approvals are bound to a version; if the count changes after approval, the approval becomes **STALE** and cannot be committed. |
| *What if the supervisor double-clicks commit?* | Commits carry an idempotency key — repeating the request never double-counts stock. |
| *Where do photos go? Are they public?* | Private Google Cloud Storage bucket; served only to authenticated staff through the backend, with a SHA-256 fingerprint. |
| *Why are damaged cartons separate from missing?* | Business rule: damaged goes to QUALITY_HOLD; shortages are investigated as separate document discrepancies. The system never auto-assigns blame. |
| *How is security handled?* | Firebase Authentication; role looked up **server-side** in Firestore; the WebSocket for voice authenticates with the same token. |
| *What Google tech is used?* | Gemini Live (voice) on Vertex AI, Firebase Auth, Firestore, Cloud Storage; backend designed for Cloud Run in `asia-south1`. |
| *Does it support other languages?* | The agent is instructed for Hinglish/English. Other Indian languages are future scope. |
| *Is the dock noisy?* | There is a Push-to-talk mode for noisy docks. |

---

## 7. Troubleshooting Cheat Sheet

| Symptom | Likely cause | Fix |
|---|---|---|
| "Invalid email or password." | Wrong password | Reset in Firebase Console → Authentication → Users |
| Overview badge is red / "offline" | Backend not running | Start Window 1 command; check http://127.0.0.1:8000/api/v1/health |
| Blank page or old UI | Frontend not rebuilt | `cd frontend; npm run build; npm run start` |
| `Mic: denied` | Browser blocked mic | Click lock icon beside URL → allow microphone → reload page |
| `WS: error` / "Voice Session Notice" | Network/auth/model hiccup | Click **Reconnect**; if it persists, use the typed-turn box or Manual form |
| Agent does not respond to speech | Echo/noise or mic muted | Use headphones; or tick **Push-to-talk** |
| Agent never saves | You did not clearly confirm | Say "Haan, confirm. 116 physical, 2 damaged, save kar do." |
| Photo upload error | File too large or wrong type | Use JPEG/PNG/WebP under 10 MB |
| Supervisor sees no case | Worker did not save an observation yet | Finish Part D/F first, then click **Refresh Cases & Balances** |
| Approve button missing | Case has no observation, or already committed | Ensure observation exists; check status |
| Supervisor and worker logged out each other | Same browser profile | Use the second window in Incognito |
| Demo case already committed from rehearsal | Previous run left data | Ask me to help reset to baseline before the real demo |

### Backup plan (if the microphone/voice fails on stage)
1. Say: *"The dock worker can also type — here's the text channel to the same agent."* Use the typed-turn box (Part D, fallback #1).
2. If the live session cannot connect at all, use **Manual Observation Confirmation (Fallback)**: enter **Physical Cartons = 116**, **Damaged Cartons = 2** (the fields start empty on purpose), optional note, 🖱 **Confirm & Submit Observation**. The supervisor part is identical.
3. Keep a short **screen recording of a successful run** as insurance (record it during rehearsal).

---

## 8. What Changed in the Last Polish Pass (so you know what to look for)

| # | What to notice | Where |
|---|---|---|
| 1 | Header never scrolls sideways; your email and **Sign Out** are always visible | Every page, once signed in |
| 2 | After **Confirm APPROVED**, the green "Recorded APPROVED…" banner stays on screen | Supervisor review panel |
| 3 | Manual fallback boxes start **empty** (placeholders "Enter physical count / damaged count") | Receiving page, fresh case |
| 4 | Overview says **ResolveDock · Live Operations**; card labels updated; Receiving card mentions PO-7842 | `/` |
| 5 | Logging in from `/login` takes **operator → /receiving**, **supervisor → /supervisor** | Login |
| 6 | **Supervisor Review** link hidden for the worker | Nav bar |

## 9. Honest Limitations (know these before judges ask)

- **Single demo PO** (PO-7842) — multi-PO selection is not built.
- No dedicated "thinking…" indicator while the agent is processing — a short pause is normal; just wait for the voice reply.
- Microphone speech and barge-in were **not** tested by me end-to-end in a browser; rehearse them yourself at least twice. ⚠️
- The post-polish login redirects, hidden supervisor link, empty manual fields and the persistent approval banner were verified by build/type checks and code review, not by me signing in. Verify them during your rehearsal. ⚠️
- Prototype runs locally against real Google Cloud services; it is not load-tested.
- Photo upload is a manual step (no automatic camera trigger).

## 10. Rehearsal Order I Recommend

1. Run the whole script once end-to-end (this will leave a committed case — ask me to reset afterwards).
2. Practise the Hinglish sentence three times so the phrasing is smooth.
3. Practise one deliberate failure: disconnect voice, use the typed-turn box.
4. Reset data to baseline, then do the real demo once, cold.
