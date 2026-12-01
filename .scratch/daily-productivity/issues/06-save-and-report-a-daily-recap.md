# 06 Save and report a daily recap

**What to build**

In Codex, save or edit a daily recap in your own words for a selected date when you ask. A recap is optional, including on a day with zero logged work and zero Calendar blocks. Each date has one current recap. Edits keep the previous wording in the revision history, and report regeneration uses the current wording.

**Blocked by**

03 Generate a daily Markdown report, implemented on `main`.

**Status**

ready-for-agent

**Acceptance checks**

- [ ] On explicit request, save a recap for a selected date and read back the same wording, including for a day with zero logged work and zero Calendar blocks.
- [ ] Generate a report for a day without a recap and omit the recap section.
- [ ] Generate that day's Markdown report and see the recap alongside the existing sections.
- [ ] Edit the recap on request and regenerate the report. The report shows the latest wording once, and the previous version is retained.
- [ ] Start a fresh Codex conversation using the same test database and read back the edited recap.
- [ ] With Calendar unavailable, the report still shows the recap and identifies Calendar as unavailable.

**Weekly report follow-up**

When weekly reporting is implemented, show a warning on each date that has a saved recap, zero logged work, and a Calendar result confirming zero planned blocks. Use wording such as “Recap saved. No work time logged or Calendar blocks scheduled.” If Calendar is unavailable, report the source as unavailable and only apply this warning to dates with confirmed Calendar results.

**Test handoff**

Use a disposable SQLite database through `PRODUCTIVITY_DB_PATH`. In a fresh Codex conversation, save a recap, check the report, edit the recap, and regenerate the report. Open a second conversation with the same test database to check persistence.
