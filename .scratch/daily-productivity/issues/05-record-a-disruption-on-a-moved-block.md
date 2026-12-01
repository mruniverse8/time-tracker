# 05 Record a disruption on a moved block

**What to build**

Record why a planned block was disrupted and attach the disruption report and warning tag to the moved Calendar block. Keep the disruption on the original date.

**Blocked by**

02 Read planned blocks. Live acceptance also needs Apple MCP support for updating the moved block's notes and a visible warning marker.

**Status**

ready-for-agent

- [ ] Record the original block's label, date and time, reason, and any optional details. Ask for the original time when the available records cannot establish it.
- [ ] For a block that already moved, resolve the moved event before updating it. Preserve its existing notes and append the disruption report with the original time, reason, and details.
- [ ] Display a warning tag on the moved block. Use a single visible title prefix if the Apple MCP has no tag field.
- [ ] A retry after an incomplete Calendar update reuses the existing disruption and produces one warning and one report annotation.
