from dataclasses import asdict
from datetime import date as calendar_date
from typing import TypedDict

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import StrictInt

from productivity.daily_report import render_daily_report
from productivity.disruptions import list_disruptions, record_disruption
from productivity.planned_blocks import list_planned_blocks
from productivity.storage import configured_store


class WorkSessionResult(TypedDict):
    id: int
    area: str
    date: str
    minutes: int


class WorkSessionListResult(TypedDict):
    sessions: list[WorkSessionResult]


class DailyReportResult(TypedDict):
    date: str
    markdown: str


class DailyRecapResult(TypedDict):
    date: str
    text: str | None


server = MCPServer("productivity")
server.tool(
    description="Record a disruption for an already moved block. Supply its original label and explicit ISO times; recurring blocks require occurrence_start. Annotates only the moved title and notes.",
    structured_output=True,
)(record_disruption)
server.tool(
    description="Review persisted disruptions by original YYYY-MM-DD date, including pending annotations.",
    structured_output=True,
)(list_disruptions)
server.tool(
    description="Read timed productivity calendar blocks intersecting a local date (YYYY-MM-DD).",
    structured_output=True,
)(list_planned_blocks)


@server.tool()
def connection_check() -> dict[str, str]:
    """Check that the productivity MCP server is reachable."""
    return {"status": "ok"}


@server.tool()
def log_work_session(area: str, date: str, minutes: StrictInt) -> WorkSessionResult:
    """Log productive minutes for an area on an explicit YYYY-MM-DD date."""
    area = area.strip()
    if not area:
        raise ToolError("area must contain a name")
    if minutes <= 0:
        raise ToolError("minutes must be a positive integer")
    session = configured_store().log_work_session(area, parse_date(date), minutes)
    return {**asdict(session), "date": session.date.isoformat()}


@server.tool()
def list_work_sessions(date: str) -> WorkSessionListResult:
    """List work sessions for an explicit YYYY-MM-DD date."""
    sessions = configured_store().list_work_sessions(parse_date(date))
    return {
        "sessions": [
            {**asdict(session), "date": session.date.isoformat()} for session in sessions
        ]
    }


@server.tool()
def save_daily_recap(date: str, text: str) -> DailyRecapResult:
    """Only on user request, save or edit their recap for a YYYY-MM-DD date, retaining prior wording."""
    work_date = parse_date(date)
    if not text.strip():
        raise ToolError("text must contain a recap")
    saved = configured_store().save_daily_recap(work_date, text)
    return {"date": work_date.isoformat(), "text": saved}


@server.tool()
def get_daily_recap(date: str) -> DailyRecapResult:
    """Read the current recap for a YYYY-MM-DD date, or null text if none was saved."""
    work_date = parse_date(date)
    return {
        "date": work_date.isoformat(),
        "text": configured_store().get_daily_recap(work_date),
    }


@server.tool()
async def generate_daily_report(date: str) -> DailyReportResult:
    """Generate Markdown for a YYYY-MM-DD date from current planned blocks, work sessions, disruptions, and recap."""
    work_date = parse_date(date)
    store = configured_store()
    sessions = store.list_work_sessions(work_date)
    planned = await list_planned_blocks(date)
    disruptions = list_disruptions(date)["disruptions"]
    recap = store.get_daily_recap(work_date)
    return {
        "date": work_date.isoformat(),
        "markdown": render_daily_report(work_date, sessions, planned, disruptions, recap),
    }


def parse_date(value: str) -> calendar_date:
    try:
        parsed = calendar_date.fromisoformat(value)
    except ValueError as error:
        raise ToolError("date must be a valid YYYY-MM-DD date") from error
    if parsed.isoformat() != value:
        raise ToolError("date must use YYYY-MM-DD format")
    return parsed


def main() -> None:
    server.run(transport="stdio")
