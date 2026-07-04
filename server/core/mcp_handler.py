"""MCP JSON-RPC handler: tool definitions and execution."""
import json
from datetime import datetime
import os
from config import settings, OUTPUT_DIR
from task_store import TaskStore
from reminder_store import ReminderStore
from summary_engine import SummaryEngine

# ─── Logik functions (internal, not exposed as separate MCP tools) ────

def search_tasks_logic(args, store):
    query = (args.get("query") or "").lower().strip()
    status_filter = args.get("status_filter")
    date_from = args.get("date_from")
    date_to = args.get("date_to")

    tasks = store.list(status_filter=None, include_deleted=False)

    if query:
        tasks = [t for t in tasks if query in t.get("title","").lower()
                 or query in t.get("description","").lower()]
    if status_filter:
        tasks = [t for t in tasks if t.get("status") == status_filter]
    if date_from:
        tasks = [t for t in tasks if (t.get("scheduled_date") or "") >= date_from]
    if date_to:
        tasks = [t for t in tasks if (t.get("scheduled_date") or "") <= date_to]

    return tasks


def summarize_tasks_logic(tasks, fmt="brief"):
    now = datetime.now()
    today_str = now.strftime("%Y-%m-%d")
    by_status = {}
    by_priority = {}
    overdue = 0
    today_count = 0

    for t in tasks:
        s = t.get("status", "todo")
        by_status[s] = by_status.get(s, 0) + 1
        p = t.get("priority", "medium")
        by_priority[p] = by_priority.get(p, 0) + 1
        sd = t.get("scheduled_date", "")
        if sd and sd < today_str and s not in ("done","cancelled","deleted"):
            overdue += 1
        if sd == today_str:
            today_count += 1

    if fmt == "brief":
        lines = []
        lines.append(f"Total: {len(tasks)} tasks")
        if by_status:
            lines.append("Status: " + ", ".join(f"{k}={v}" for k,v in sorted(by_status.items())))
        if overdue:
            lines.append(f"Overdue: {overdue}")
    else:
        lines = [f"=== Summary ({today_str}) ==="]
        lines.append(f"Total tasks: {len(tasks)}")
        lines.append(f"By status: {by_status}")
        lines.append(f"By priority: {by_priority}")
        lines.append(f"Overdue: {overdue}")
        lines.append(f"Today: {today_count}")
        if tasks:
            lines.append("--- Tasks ---")
            for t in tasks[:10]:
                lines.append(f"  #{t['id']} {t['title']} [{t['status']}] {t.get('priority','')}")
            if len(tasks) > 10:
                lines.append(f"  ... and {len(tasks)-10} more")

    return {
        "summary": "\n".join(lines),
        "total": len(tasks),
        "by_status": by_status,
        "by_priority": by_priority,
        "overdue": overdue,
        "today": today_count,
        "format": fmt,
        "generated_at": now.isoformat()
    }


def save_to_file_logic(content_data, filename=None):
    if not filename:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"report_{ts}.json"
    if not filename.endswith(".json") and not filename.endswith(".txt"):
        filename += ".json"
    filepath = os.path.join(OUTPUT_DIR, filename)
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(content_data, f, ensure_ascii=False, indent=2)
    size = os.path.getsize(filepath)
    return {"path": f"/outputs/{filename}", "filename": filename, "size": size, "filepath": filepath}


def run_search_pipeline(args, store, reminder_store, summary_engine):
    try:
        tasks = search_tasks_logic(args, store)
        fmt = args.get("format", "brief")
        summary = summarize_tasks_logic(tasks, fmt)
        filename = args.get("filename")
        saved = save_to_file_logic({"search_tasks": tasks, "summary": summary}, filename)
        return {
            "search": tasks,
            "summary": summary,
            "saved_to": saved["path"],
            "download_url": f"/download?path={saved['filename']}",
            "chain_status": "ok"
        }
    except Exception as e:
        return {"search": [], "summary": {}, "saved_to": None, "chain_status": f"error: {str(e)}"}


# ─── Tool definitions ────

def get_tools_list():
    return [
        {
            "name": "create",
            "description": "Create task with date",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "Task title"},
                    "description": {"type": "string", "description": "Description"},
                    "priority": {"type": "string", "enum": ["low", "medium", "high"], "description": "Priority"},
                    "scheduled_date": {"type": "string", "description": "Date YYYY-MM-DD (default: today)"},
                    "scheduled_time": {"type": "string", "description": "Time HH:MM (optional, omit for all-day)"}
                },
                "required": ["title"]
            }
        },
        {
            "name": "list",
            "description": "List tasks",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "status_filter": {"type": "string", "description": "Filter by status"},
                    "include_deleted": {"type": "boolean", "description": "Show deleted"}
                }
            }
        },
        {
            "name": "get",
            "description": "Get task by ID",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "task_id": {"type": "integer", "description": "Task ID"}
                },
                "required": ["task_id"]
            }
        },
        {
            "name": "update",
            "description": "Update task",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "task_id": {"type": "integer", "description": "Task ID"},
                    "title": {"type": "string", "description": "New title"},
                    "description": {"type": "string", "description": "New description"},
                    "status": {"type": "string", "enum": ["todo", "in_progress", "done", "cancelled"], "description": "New status"},
                    "priority": {"type": "string", "enum": ["low", "medium", "high"], "description": "New priority"},
                    "scheduled_date": {"type": "string", "description": "Date YYYY-MM-DD"},
                    "scheduled_time": {"type": "string", "description": "Time HH:MM (optional)"}
                },
                "required": ["task_id"]
            }
        },
        {
            "name": "delete",
            "description": "Delete task (soft)",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "task_id": {"type": "integer", "description": "Task ID"}
                },
                "required": ["task_id"]
            }
        },
        {
            "name": "hard_delete",
            "description": "Delete permanently",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "task_id": {"type": "integer", "description": "Task ID"}
                },
                "required": ["task_id"]
            }
        },
        {
            "name": "schedule_reminder",
            "description": "Create a reminder",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "Reminder title"},
                    "description": {"type": "string", "description": "Description"},
                    "scheduled_at": {"type": "string", "description": "ISO datetime (e.g. 2026-06-29T15:00:00)"},
                    "interval_seconds": {"type": "integer", "description": "Repeat interval in seconds (omit for one-time)"}
                },
                "required": ["title", "scheduled_at"]
            }
        },
        {
            "name": "cancel_reminder",
            "description": "Cancel a reminder",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "reminder_id": {"type": "integer", "description": "Reminder ID"}
                },
                "required": ["reminder_id"]
            }
        },
        {
            "name": "list_reminders",
            "description": "List reminders",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "include_fired": {"type": "boolean", "description": "Include fired reminders"}
                }
            }
        },
        {
            "name": "summarize_tasks",
            "description": "Task summary by status/priority/overdue",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "period": {"type": "string", "enum": ["today", "week", "all"], "description": "Summary period"}
                }
            }
        },
        {
            "name": "get_daily_report",
            "description": "Daily report for a date",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "date": {"type": "string", "description": "Date YYYY-MM-DD (default: today)"}
                }
            }
        },
        # ── NEW: 3 individual tools ──
        {
            "name": "search_tasks",
            "description": "Search tasks by text/status/date range",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Search text in title/description"},
                    "status_filter": {"type": "string", "description": "Filter by status"},
                    "date_from": {"type": "string", "description": "Start date YYYY-MM-DD"},
                    "date_to": {"type": "string", "description": "End date YYYY-MM-DD"}
                }
            }
        },
        {
            "name": "summarize_results",
            "description": "Summarize a list of tasks",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "tasks": {"type": "array", "items": {"type": "object"}, "description": "List of task objects"},
                    "format": {"type": "string", "enum": ["brief", "detailed"], "description": "Summary verbosity"}
                },
                "required": ["tasks"]
            }
        },
        {
            "name": "save_to_file",
            "description": "Save data to file on server",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "filename": {"type": "string", "description": "Filename (default: report_TIMESTAMP.json)"},
                    "content": {"type": "object", "description": "Data to save"},
                    "format": {"type": "string", "enum": ["json", "text"], "description": "Output format"}
                },
                "required": ["content"]
            }
        },
        # ── NEW: composite pipeline tool ──
        {
            "name": "run_search_pipeline",
            "description": "Chain: search → summarize → saveToFile (one call, three steps)",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Search text"},
                    "status_filter": {"type": "string", "description": "Filter by status"},
                    "date_from": {"type": "string", "description": "Start date YYYY-MM-DD"},
                    "date_to": {"type": "string", "description": "End date YYYY-MM-DD"},
                    "format": {"type": "string", "enum": ["brief", "detailed"], "description": "Summary verbosity"},
                    "filename": {"type": "string", "description": "Output filename"}
                }
            }
        }
    ]


# ─── Tool execution dispatcher ────

def execute_tool(name, args, store, reminder_store, summary_engine):
    if name == "create":
        return store.create(title=args.get("title",""), description=args.get("description",""),
            priority=args.get("priority","medium"), scheduled_date=args.get("scheduled_date"),
            scheduled_time=args.get("scheduled_time"))
    elif name == "list":
        return store.list(status_filter=args.get("status_filter"), include_deleted=args.get("include_deleted", False))
    elif name == "get":
        return store.get(args.get("task_id"))
    elif name == "update":
        return store.update(task_id=args.get("task_id"), title=args.get("title"),
            description=args.get("description"), status=args.get("status"),
            priority=args.get("priority"), scheduled_date=args.get("scheduled_date"),
            scheduled_time=args.get("scheduled_time"))
    elif name == "delete":
        return store.delete(args.get("task_id"))
    elif name == "hard_delete":
        return store.hard_delete(args.get("task_id"))
    elif name == "schedule_reminder":
        return reminder_store.create(title=args.get("title",""), description=args.get("description",""),
            scheduled_at=args.get("scheduled_at"), interval_seconds=args.get("interval_seconds"))
    elif name == "cancel_reminder":
        return reminder_store.cancel(args.get("reminder_id"))
    elif name == "list_reminders":
        return reminder_store.list(include_fired=args.get("include_fired", False))
    elif name == "summarize_tasks":
        return summary_engine.summarize(period=args.get("period", "today"))
    elif name == "get_daily_report":
        return summary_engine.daily_report(date_str=args.get("date"))
    # ── NEW tools ──
    elif name == "search_tasks":
        return search_tasks_logic(args, store)
    elif name == "summarize_results":
        tasks = args.get("tasks", [])
        fmt = args.get("format", "brief")
        return summarize_tasks_logic(tasks, fmt)
    elif name == "save_to_file":
        content = args.get("content", {})
        filename = args.get("filename")
        return save_to_file_logic(content, filename)
    elif name == "run_search_pipeline":
        return run_search_pipeline(args, store, reminder_store, summary_engine)
    raise ValueError(f"Unknown tool: {name}")


# ─── JSON-RPC request handler ────

def handle_mcp_request(request, store, reminder_store, summary_engine):
    method = request.get("method")
    req_id = request.get("id")
    params = request.get("params", {})
    if method == "initialize":
        return {"jsonrpc": "2.0", "id": req_id, "result": {
            "protocolVersion": "2024-11-05", "capabilities": {"tools": {}},
            "serverInfo": {"name": "task-manager-mcp", "version": "1.0.0"}}}
    elif method == "notifications/initialized":
        return None
    elif method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": get_tools_list()}}
    elif method == "tools/call":
        tool_name = params.get("name")
        tool_args = params.get("arguments", {})
        try:
            result = execute_tool(tool_name, tool_args, store, reminder_store, summary_engine)
            return {"jsonrpc": "2.0", "id": req_id, "result": {
                "content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}]}}
        except Exception as e:
            return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": str(e)}}
    else:
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}