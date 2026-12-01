import re

from productivity.planned_blocks import PlannedBlock, range_label

HEADING = "**Planned activities**"
HEADING_PATTERN = re.compile(r"(?:(?:#{1,6} +)?Planned activities|\*\*Planned activities:?\*\*)\s*:?", re.I)
RANGE_ENTRY = re.compile(
    r"\s*(?:[-*] +)?\d{1,2}:\d{2}(?: +[\w.+-]+)?\s*[-–—]\s*"
    r"\d{1,2}:\d{2}(?: +[\w.+-]+)?(?:\s|:|$)"
)


def update_planned_section(recap: str | None, blocks: list[PlannedBlock]) -> str | None:
    text = recap or ""
    match = re.search(r"\r\n|\n|\r", text)
    newline = match[0] if match else "\n"
    entries = [
        f"- {range_label(block)} {' '.join(block.title.split())}{newline}"
        for block in blocks
    ]
    lines = text.splitlines(keepends=True)
    headings = [index for index, line in enumerate(lines) if HEADING_PATTERN.fullmatch(line.strip())]
    if len(headings) > 1:
        raise ValueError("The recap has multiple Planned activities sections")
    if not headings:
        if not entries:
            return recap
        separator = newline if text.endswith(newline) else newline * 2
        return (text + separator if text else "") + HEADING + newline + "".join(entries)

    after_heading = headings[0] + 1
    start = after_heading
    while start < len(lines) and not lines[start].strip():
        start += 1
    end = start
    cursor = start
    while cursor < len(lines) and RANGE_ENTRY.match(lines[cursor]):
        end = cursor + 1
        cursor = end
        while cursor < len(lines) and not lines[cursor].strip():
            cursor += 1
    if end == start and not entries:
        return recap
    prefix = "".join(lines[:start])
    if not prefix.endswith(("\n", "\r")):
        prefix += newline
    suffix = "".join(lines[end:])
    if start == end and suffix and suffix.strip():
        entries.append(newline)
    return prefix + "".join(entries) + suffix
