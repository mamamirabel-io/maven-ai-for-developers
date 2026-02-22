# WordPan Smart Tutor - UAT Run Sheet

## Test Run Info

- Test cycle: 
- Build/version: 
- Environment (local/staging): 
- Date: 
- Tester: 
- Result summary: 

---

## Status Legend

- PASS: Behavior matches expected result
- FAIL: Behavior does not match expected result
- BLOCKED: Cannot execute due to environment/dependency issue
- N/A: Not applicable for this run

---

## UAT Execution Table

| ID | Requirement Area | Scenario | Preconditions | Steps | Expected Result | Actual Result | Status | Evidence (screenshot/video/trace) |
|---|---|---|---|---|---|---|---|---|
| UAT-001 | Chat UI 1.1 | Create new chat | User authenticated | Open Chat page -> click New Chat | New chat appears in list and opens empty |  |  |  |
| UAT-002 | Chat UI 1.1 | Chat list sorting | At least 2 chats exist | Send message in older chat | Updated chat moves to top by recent activity |  |  |  |
| UAT-003 | Chat UI 1.1 | Persist chat history | Existing chat with messages | Refresh page and reopen same chat | Same messages load in order |  |  |  |
| UAT-004 | Chat UI 1.1 | Delete chat | At least 1 chat exists | Delete selected chat | Chat removed and no longer accessible |  |  |  |
| UAT-005 | Chat UI 1.1 | Message alignment | Open chat | Send user message and receive assistant response | User/assistant messages render on opposite sides |  |  |  |
| UAT-006 | Router 1.2 | Translation intent routing | User authenticated | Ask: How do you say "book" in German? | Translation response returned (text mode) |  |  |  |
| UAT-007 | Router 1.2 | Vocabulary intent routing | User authenticated | Ask: Give me a new word to learn | Vocabulary response returned with structured payload |  |  |  |
| UAT-008 | Router 1.2 | Off-topic guardrail | User authenticated | Ask unrelated question (recipe/coding) | Graceful refusal + redirect to language learning |  |  |  |
| UAT-009 | Router 1.2 | Grammar/help handling | User authenticated | Ask grammar/conjugation question | Correct language-focused explanation |  |  |  |
| UAT-010 | Context 1.3 | Follow-up uses history | Existing chat context | Ask follow-up referencing previous answer | Assistant uses prior context correctly |  |  |  |
| UAT-011 | Tech 1.3 | Loading indicator | Slow or normal response | Send message and observe while waiting | Typing/loading indicator appears until response |  |  |  |
| UAT-012 | Tech 1.3 | Timeout handling | Force timeout or simulate | Trigger long-running request | Friendly timeout error shown, app remains usable |  |  |  |
| UAT-013 | Tech 1.3 | Rate-limit handling | Simulate 429 | Trigger rate-limit response | Friendly retry-later message shown |  |  |  |
| UAT-014 | Save Tool 2.1/2.2 | Save by explicit command | Vocabulary suggestion exists | Type: save it | Pair saved and confirmation shown |  |  |  |
| UAT-015 | Save Tool 2.1/2.2 | Save by confirmation intent | Assistant asks to save | Reply: yes | Save is executed (contextual intent) |  |  |  |
| UAT-016 | Save Tool 2.2 | Add to my list button action | Vocabulary card visible | Click Add to my list | Save executed without synthetic user message |  |  |  |
| UAT-017 | Save Tool 2.2 | Add button one-click behavior | Vocabulary card visible | Click Add to my list once | Button disappears for that card after click |  |  |  |
| UAT-018 | Save Tool 2.2 | Duplicate handling | Pair already saved | Try saving same pair again | Returns already-exists message; no duplicate created |  |  |  |
| UAT-019 | Save Tool 2.2 | Truthful confirmation | Save operation fails (simulate) | Attempt save with failure condition | No false success claim; friendly failure message shown |  |  |  |
| UAT-020 | Adaptive UI | Translation renders as text | Translation response | Send translation query | Rendered as standard assistant chat bubble |  |  |  |
| UAT-021 | Adaptive UI | Vocabulary renders as card | Vocabulary response | Ask for new word | Card shows word, translation, example, action button |  |  |  |
| UAT-022 | Adaptive UI | Save confirmation renders distinctly | Successful save | Trigger save flow | Success indicator/toast/special confirmation style appears |  |  |  |
| UAT-023 | Observability | Trace created for chat turn | Phoenix available | Execute chat flow and inspect trace | Trace exists and includes routing/specialist path |  |  |  |
| UAT-024 | Deliverable flow | End-to-end demo readiness | App running | Run translation -> vocab card -> save -> off-topic | Full assignment demo sequence works |  |  |  |

---

## Defect Log (During UAT)

| Defect ID | Linked UAT ID | Severity | Summary | Repro Steps | Status | Owner |
|---|---|---|---|---|---|---|
| BUG-001 |  |  |  |  |  |  |

---

## Sign-off

- QA/Tester sign-off: 
- Product/Instructor sign-off: 
- Notes: 
