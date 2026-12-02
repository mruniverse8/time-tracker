# 03: Preview day plans and approve area suggestions

**What to build:** Show the schedule, areas, and topics for a proposed day plan. Save the proposed blocks and explicitly named new areas once the user approves the preview.

**Blocked by:** [01 Save an area-tagged block with its original slot](01-save-an-area-tagged-block-with-its-original-slot.md)

**Status:** resolved

- [x] A day plan preview shows times, activities, proposed areas, and any topics. Proposed new areas are marked before approval.
- [x] A known topic with exactly one area uses that area. When the area is unclear, ask the user and suggest an existing or new area.
- [x] Drafting and editing a preview is read-only. Approving the preview authorizes the named areas and blocks, and confirmed saves record each original slot.
- [x] An explicit request to save one block in a known area goes through directly, subject to the existing schedule conflict workflow.

## Answer

`plan-preview` shows a read-only draft with topic suggestions and newly proposed areas. `plan-approve` accepts the reviewed draft, and `reminders.js add-plan` verifies the saves. Retries of the approved plan keep the existing Reminder IDs.
