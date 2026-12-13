"""Smart Daily Stand-up & Status Reporter API backed by MongoDB."""
import json
import os
from collections import defaultdict
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from typing import Dict, List, Optional

import requests
from apscheduler.schedulers.background import BackgroundScheduler
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from groq import Groq

from database import get_database, init_db, next_sequence
from models import Standup, Team
from security import create_access_token, decode_access_token, hash_password, verify_password

load_dotenv()
GROQ_KEY = os.getenv("GROQ_API_KEY")
client = Groq(api_key=GROQ_KEY) if GROQ_KEY else None

app = FastAPI(title="Smart Standup Orchestrator", version="2.0.0")

# Vite development server. Set FRONTEND_ORIGINS to a comma-separated list
# of trusted frontend origins when deploying.
frontend_origins = [
    origin.strip()
    for origin in os.getenv("FRONTEND_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=frontend_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class LoginRequest(BaseModel):
    email: str
    password: str


class PasswordChange(BaseModel):
    current_password: str
    new_password: str


class EmployeeCreate(BaseModel):
    name: str
    email: str
    password: str
    team_id: int


class EmployeeTeamUpdate(BaseModel):
    team_id: int


@app.middleware("http")
async def authentication_middleware(request: Request, call_next):
    """Protect application routes with short-lived signed bearer tokens."""
    path = request.url.path
    public_paths = {"/health", "/auth/login", "/docs", "/redoc", "/openapi.json"}
    if request.method == "OPTIONS" or path in public_paths or path.startswith("/docs/"):
        return await call_next(request)

    authorization = request.headers.get("Authorization", "")
    if not authorization.startswith("Bearer "):
        return JSONResponse(status_code=401, content={"detail": "Sign in to continue."})
    try:
        identity = decode_access_token(authorization[7:].strip())
    except ValueError:
        return JSONResponse(status_code=401, content={"detail": "Your session is invalid or expired. Please sign in again."})

    db = get_database()
    user = db.employees.find_one({"email": identity.get("sub"), "active": True})
    if not user or user.get("role") != identity.get("role"):
        return JSONResponse(status_code=401, content={"detail": "Account is inactive or no longer valid."})

    role = user.get("role")
    if role == "manager" and path == "/standup" and request.method == "POST":
        return JSONResponse(status_code=403, content={"detail": "Manager accounts cannot submit employee stand-ups."})

    if role == "employee":
        allowed = (path == "/teams" and request.method == "GET") or (path == "/standup" and request.method == "POST") or path in {"/auth/me", "/auth/change-password"}
        if not allowed:
            return JSONResponse(status_code=403, content={"detail": "Manager access is required for this action."})
        if request.method == "POST" and path == "/standup" and user.get("team_id") is None:
            return JSONResponse(status_code=403, content={"detail": "Ask your manager to assign you to a team before submitting a stand-up."})

    request.state.current_user = user
    return await call_next(request)


def create_bootstrap_manager():
    """Create the first manager only when credentials are supplied through .env."""
    email = os.getenv("BOOTSTRAP_MANAGER_EMAIL", "").strip().lower()
    password = os.getenv("BOOTSTRAP_MANAGER_PASSWORD", "")
    if not email and not password:
        print("No bootstrap manager configured. Set BOOTSTRAP_MANAGER_EMAIL and BOOTSTRAP_MANAGER_PASSWORD.")
        return
    if not email or not password or email == "manager@example.com" or password.startswith("replace_with_"):
        raise RuntimeError("Replace the bootstrap manager placeholders with a real email and strong password in .env.")
    db = get_database()
    if db.employees.find_one({"email": email}):
        return
    db.employees.insert_one({
        "name": os.getenv("BOOTSTRAP_MANAGER_NAME", "Workspace Manager").strip(),
        "email": email,
        "password_hash": hash_password(password),
        "role": "manager",
        "team_id": None,
        "active": True,
        "created_at": datetime.utcnow(),
    })
    print(f"Bootstrap manager created: {email}")


@app.post("/auth/login")
def login(payload: LoginRequest):
    email = payload.email.strip().lower()
    user = get_database().employees.find_one({"email": email, "active": True})
    if not user or not verify_password(payload.password, user.get("password_hash", "")):
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    try:
        token = create_access_token(user)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in": 28800,
        "user": {
            "name": user["name"],
            "email": user["email"],
            "role": user["role"],
            "team_id": user.get("team_id"),
        },
    }


@app.post("/auth/change-password")
def change_password(payload: PasswordChange, request: Request):
    user = request.state.current_user
    if not verify_password(payload.current_password, user.get("password_hash", "")):
        raise HTTPException(status_code=400, detail="Current password is incorrect.")
    try:
        password_hash = hash_password(payload.new_password)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    get_database().employees.update_one(
        {"email": user["email"]},
        {"$set": {"password_hash": password_hash}},
    )
    return {"message": "Password updated successfully."}


@app.get("/auth/me")
def current_profile(request: Request):
    user = request.state.current_user
    return {
        "name": user["name"],
        "email": user["email"],
        "role": user["role"],
        "team_id": user.get("team_id"),
    }


@app.post("/employees", status_code=status.HTTP_201_CREATED)
def create_employee(payload: EmployeeCreate):
    db = get_database()
    email = payload.email.strip().lower()
    name = payload.name.strip()
    if not name or "@" not in email:
        raise HTTPException(status_code=400, detail="Enter a valid employee name and email.")
    if len(payload.password) < 12:
        raise HTTPException(status_code=400, detail="Temporary password must contain at least 12 characters.")
    if not db.teams.find_one({"id": payload.team_id}):
        raise HTTPException(status_code=404, detail="Team not found.")
    if db.employees.find_one({"email": email}):
        raise HTTPException(status_code=409, detail="An account with this email already exists.")
    employee = {
        "name": name,
        "email": email,
        "password_hash": hash_password(payload.password),
        "role": "employee",
        "team_id": payload.team_id,
        "active": True,
        "created_at": datetime.utcnow(),
    }
    db.employees.insert_one(employee.copy())
    return {"name": name, "email": email, "role": "employee", "team_id": payload.team_id}


@app.get("/employees")
def list_employees():
    return [{
        "name": item.get("name"),
        "email": item.get("email"),
        "role": item.get("role"),
        "team_id": item.get("team_id"),
        "active": item.get("active", True),
    } for item in get_database().employees.find({"role": "employee"}).sort("name", 1)]


@app.patch("/employees/{email}/team")
def assign_employee_team(email: str, payload: EmployeeTeamUpdate):
    db = get_database()
    if not db.teams.find_one({"id": payload.team_id}):
        raise HTTPException(status_code=404, detail="Team not found.")
    result = db.employees.update_one(
        {"email": email.strip().lower(), "role": "employee"},
        {"$set": {"team_id": payload.team_id}},
    )
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Employee not found.")
    return {"message": "Employee team updated.", "team_id": payload.team_id}


def document_to_dict(document: dict) -> dict:
    """Remove MongoDB's internal ObjectId before returning API data."""
    if not document:
        return document
    result = dict(document)
    result.pop("_id", None)
    return result


def model_payload(model) -> dict:
    return model.model_dump(exclude={"id"}, exclude_none=False)



def local_day_window(day: Optional[date] = None):
    """Return the local calendar date and its UTC-naive MongoDB boundaries.

    Stand-up timestamps are stored as naive UTC values (datetime.utcnow()).
    Convert local midnight to UTC before querying those records.
    """
    app_timezone = ZoneInfo(os.getenv("APP_TIMEZONE", "Asia/Kolkata"))
    local_day = day or datetime.now(app_timezone).date()
    local_start = datetime.combine(local_day, datetime.min.time(), tzinfo=app_timezone)
    local_end = local_start + timedelta(days=1)
    start_utc = local_start.astimezone(ZoneInfo("UTC")).replace(tzinfo=None)
    end_utc = local_end.astimezone(ZoneInfo("UTC")).replace(tzinfo=None)
    return local_day, start_utc, end_utc


def summarize_standups(standups: List[Standup]) -> str:
    """Summarize updates with Groq, falling back to a deterministic summary."""
    if not standups:
        return "No stand-up updates found for today."

    raw_text = "\n".join(
        f"User: {s.user_name}\nYesterday: {s.yesterday}\nToday: {s.today}\n"
        f"Blockers: {s.blockers or 'None'}"
        for s in standups
    )
    prompt = f"""
You are an assistant summarizing daily stand-up updates.
For each user, provide concise bullet points summarizing their yesterday/today work.
Include blockers if present. End with one concise overall team summary.

Reports:
{raw_text}
"""
    if client:
        try:
            response = client.chat.completions.create(
                model=os.getenv("GROQ_MODEL", "openai/gpt-oss-20b"),
                messages=[
                    {"role": "system", "content": "You are a helpful stand-up summary assistant."},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.7,
            )
            return response.choices[0].message.content.strip()
        except Exception as exc:
            # Keep the fallback, but log the real provider error so configuration,
            # authentication, model and rate-limit problems can be diagnosed.
            print(
                "AI summarization failed "
                f"({type(exc).__name__}: {exc}); using the rule-based summary."
            )
    else:
        print("AI summarization unavailable: GROQ_API_KEY is missing or empty.")

    summaries = []
    for item in standups:
        line = (
            f"**{item.user_name}**\n- Yesterday: {item.yesterday}"
            f"\n- Today: {item.today}"
        )
        if item.blockers and item.blockers.strip().lower() != "none":
            line += f"\n- Blocker: {item.blockers}"
        summaries.append(line)
    return (
        "**Daily Stand-up Summary**\n\n"
        + "\n\n".join(summaries)
        + "\n\n**Team Summary:** The team is progressing; check blockers above."
    )


def fetch_standups(query: dict, sort: Optional[list] = None) -> List[Standup]:
    cursor = get_database().standups.find(query)
    if sort:
        cursor = cursor.sort(sort)
    return [Standup(**document_to_dict(doc)) for doc in cursor]


def detect_risks(team_id: int, days_missing: int = 2, selected_day: Optional[date] = None) -> List[Dict]:
    """Detect unchanged tasks and repeated blockers around the selected local day."""
    app_timezone = ZoneInfo(os.getenv("APP_TIMEZONE", "Asia/Kolkata"))
    today = selected_day or datetime.now(app_timezone).date()
    yesterday = today - timedelta(days=1)
    _, since, _ = local_day_window(today - timedelta(days=7))
    recent = fetch_standups(
        {"team_id": team_id, "created_at": {"$gte": since}},
        [("user_name", 1), ("created_at", 1)],
    )

    user_entries = defaultdict(list)
    for item in recent:
        user_entries[item.user_name].append(item)

    risks: List[Dict] = []
    for user, entries in user_entries.items():
        by_date = {
            entry.created_at.replace(tzinfo=ZoneInfo("UTC")).astimezone(app_timezone).date(): entry
            for entry in entries
        }
        today_entry = by_date.get(today)
        yesterday_entry = by_date.get(yesterday)
        if not today_entry or not yesterday_entry:
            continue

        if today_entry.today.strip().lower() == yesterday_entry.today.strip().lower():
            risks.append({
                "user": user,
                "type": "Stale Task",
                "description": (
                    f"Task unchanged between {yesterday} and {today}: "
                    f"'{today_entry.today}'"
                ),
            })

        today_blocker = (today_entry.blockers or "").strip().lower()
        yesterday_blocker = (yesterday_entry.blockers or "").strip().lower()
        ignored = {"none", "no blockers", "n/a", "na", ""}
        if today_blocker == yesterday_blocker and today_blocker not in ignored:
            risks.append({
                "user": user,
                "type": "Repeated Blocker",
                "description": (
                    f"Same blocker reported on {yesterday} and {today}: "
                    f"'{today_entry.blockers}'"
                ),
            })

    # As in the original app, missing-update detection is based on people who
    # have submitted at least one stand-up. A full employee roster is not yet stored.
    latest_by_user = get_database().standups.aggregate([
        {"$match": {"team_id": team_id}},
        {"$group": {"_id": "$user_name", "last_at": {"$max": "$created_at"}}},
    ])
    cutoff = today - timedelta(days=max(days_missing - 1, 0))
    for row in latest_by_user:
        last_at = row.get("last_at")
        last_local_date = (
            last_at.replace(tzinfo=ZoneInfo("UTC")).astimezone(app_timezone).date()
            if last_at else None
        )
        if last_local_date is None or last_local_date < cutoff:
            risks.append({
                "user": row["_id"],
                "type": "Missing Update",
                "description": (
                    f"Last update was on {last_local_date if last_local_date else 'never'} "
                    f"— no update in last {days_missing} days."
                ),
            })
    return risks


@app.on_event("startup")
def on_startup():
    print("Initializing MongoDB...")
    init_db()
    create_bootstrap_manager()
    start_scheduler()
    from slack_bot import start_slack_bot
    start_slack_bot()


@app.post("/teams", status_code=status.HTTP_201_CREATED)
def create_team(team: Team):
    db = get_database()
    payload = model_payload(team)
    payload["id"] = team.id if team.id is not None else next_sequence("team_id")
    if db.teams.find_one({"id": payload["id"]}):
        raise HTTPException(status_code=409, detail="Team ID already exists")
    # PyMongo adds an internal _id to the inserted dictionary. Insert a copy so
    # that MongoDB's ObjectId never leaks into the JSON API response.
    db.teams.insert_one(payload.copy())
    return payload


@app.get("/teams")
def get_teams(request: Request):
    user = request.state.current_user
    if user.get("role") == "employee":
        team = get_database().teams.find_one({"id": user.get("team_id")})
        return [document_to_dict(team)] if team else []
    return [document_to_dict(doc) for doc in get_database().teams.find().sort("id", 1)]


@app.post("/standup", status_code=status.HTTP_201_CREATED)
def submit_standup(standup: Standup, request: Request):
    user = request.state.current_user
    standup = standup.model_copy(update={"team_id": user["team_id"], "user_name": user["name"], "id": None, "created_at": datetime.utcnow()})
    db = get_database()
    if not db.teams.find_one({"id": standup.team_id}):
        raise HTTPException(status_code=404, detail="Team not found")

    payload = model_payload(standup)
    payload["id"] = standup.id if standup.id is not None else next_sequence("standup_id")
    # PyMongo adds an internal _id to the inserted dictionary. Insert a copy so
    # that the response contains only JSON-serializable application fields.
    db.standups.insert_one(payload.copy())

    slack_notification = "sent"
    try:
        send_slack_report(team_id=standup.team_id, user_name=standup.user_name)
    except Exception as exc:
        slack_notification = "failed"
        print(f"Slack auto-update failed for {standup.user_name}: {exc}")

    return {
        "message": "Stand-up submitted successfully",
        "standup": payload,
        "slack_notification": slack_notification,
    }


@app.get("/standup")
def get_all_standups():
    return [
        document_to_dict(doc)
        for doc in get_database().standups.find().sort("created_at", -1)
    ]


@app.get("/report/today/{team_id}")
def get_today_report(team_id: int, selected_date: Optional[date] = None):
    today, start, end = local_day_window(selected_date)
    results = fetch_standups({
        "team_id": team_id,
        "created_at": {"$gte": start, "$lt": end},
    }, [("created_at", 1)])
    return {
        "team_id": team_id,
        "date": today.isoformat(),
        "report": summarize_standups(results),
    }


@app.get("/risk/today/{team_id}")
def get_risk_report(team_id: int, days_missing: int = 2, selected_date: Optional[date] = None):
    if days_missing < 1:
        raise HTTPException(status_code=400, detail="days_missing must be at least 1")
    return {
        "team_id": team_id,
        "date": (selected_date or datetime.now(ZoneInfo(os.getenv("APP_TIMEZONE", "Asia/Kolkata"))).date()).isoformat(),
        "risks": detect_risks(team_id, days_missing, selected_date),
    }


@app.get("/dashboard/today/{team_id}")
def get_dashboard(team_id: int, selected_date: Optional[date] = None):
    today, start, end = local_day_window(selected_date)
    todays_updates = fetch_standups({
        "team_id": team_id,
        "created_at": {"$gte": start, "$lt": end},
    }, [("created_at", 1)])

    latest_by_user = {}
    for item in todays_updates:
        latest_by_user[item.user_name] = item
    standups = list(latest_by_user.values())

    dashboard = {
        "team_id": team_id,
        "date": today.isoformat(),
        "summary": summarize_standups(standups),
        "risks": detect_risks(team_id, selected_day=today),
        "updates": [
            {
                "user": item.user_name,
                "yesterday": item.yesterday,
                "today": item.today,
                "blockers": item.blockers,
                "created_at": item.created_at.isoformat(),
            }
            for item in standups
        ],
    }
    return JSONResponse(content=dashboard)


def send_slack_report(team_id: int, user_name: Optional[str] = None):
    """Send either one employee's latest update or the full team dashboard."""
    app_timezone = ZoneInfo(os.getenv("APP_TIMEZONE", "Asia/Kolkata"))
    today, start, end = local_day_window()
    today_items = fetch_standups(
        {"team_id": team_id, "created_at": {"$gte": start, "$lt": end}},
        [("created_at", 1)],
    )
    summary = summarize_standups(today_items)
    risks = detect_risks(team_id, selected_day=today)
    updates = [
        {
            "user": item.user_name,
            "yesterday": item.yesterday,
            "today": item.today,
            "blockers": item.blockers,
        }
        for item in today_items
    ]
    updates = list({item["user"]: item for item in updates}.values())

    if user_name:
        # For an individual Slack notification, summarize only that employee's
        # stand-up with Groq (or the existing fallback), rather than echoing
        # the submitted text verbatim under a misleading "Summary" heading.
        individual_items = [
            item for item in today_items
            if item.user_name.lower() == user_name.lower()
        ]
        if not individual_items:
            raise RuntimeError(
                f"No stand-up update for {user_name} was found in today's team report; "
                "the record may have a different team or local date."
            )
        updates = [item for item in updates if item["user"].lower() == user_name.lower()]
        summary = summarize_standups(individual_items)

    if user_name:
        risk_text = "_(No team risk summary for individual updates)_"
    elif not risks:
        risk_text = ":white_check_mark: No major risks detected."
    else:
        risk_text = "\n".join(
            f"• *{risk['user']}* — {risk['type']}: {risk['description']}"
            for risk in risks
        )

    updates_text = (
        "_No stand-up updates found for today._"
        if not updates
        else "\n".join(
            f"• *{item['user']}*\n   • Yesterday: {item['yesterday']}"
            f"\n   • Today: {item['today']}\n   • Blockers: {item['blockers'] or 'None'}"
            for item in updates
        )
    )
    title = (
        f"📅 Daily Stand-up Report — {today}"
        if user_name is None
        else f"🧍 Stand-up Update — {user_name}"
    )
    # Slack Block Kit section text is limited to 3,000 characters.
    # Cap long AI summaries and update lists to prevent invalid_blocks responses.
    def slack_section_text(value: str, limit: int = 2900) -> str:
        value = str(value or "")
        if len(value) <= limit:
            return value
        return value[: limit - 45].rstrip() + "\\n…(truncated; view full report in dashboard)"

    blocks = [
        {"type": "header", "text": {"type": "plain_text", "text": title[:150]}},
        {"type": "section", "text": {"type": "mrkdwn", "text": f"*Team ID:* {team_id}"}},
        {"type": "divider"},
        {"type": "section", "text": {"type": "mrkdwn", "text": slack_section_text(f"*🧠 Summary:*\\n{summary}")}},
    ]
    if user_name is None:
        blocks.extend([
            {"type": "divider"},
            {"type": "section", "text": {"type": "mrkdwn", "text": slack_section_text(f"*⚠️ Risks:*\\n{risk_text}")}},
        ])
    blocks.extend([
        {"type": "divider"},
        {"type": "section", "text": {"type": "mrkdwn", "text": slack_section_text(f"*🧾 Updates:*\\n{updates_text}")}},
        {"type": "context", "elements": [{
            "type": "mrkdwn",
            "text": "_Generated automatically by Smart Daily Stand-up Reporter 🤖_",
        }]},
    ])

    webhook = os.getenv("SLACK_WEBHOOK_URL")
    if not webhook:
        raise RuntimeError("Slack is not configured. Add SLACK_WEBHOOK_URL to the backend .env file.")

    slack_response = requests.post(webhook, json={"blocks": blocks}, timeout=10)
    if slack_response.status_code != 200 or slack_response.text.strip() != "ok":
        raise RuntimeError(
            f"Slack rejected the message (HTTP {slack_response.status_code}): "
            f"{slack_response.text[:300]}"
        )

    label = "full team report" if user_name is None else f"{user_name}'s update"
    print(f"Slack {label} posted for team {team_id}")
    return True


@app.post("/notify/slack/{team_id}")
def notify_slack(team_id: int):
    try:
        send_slack_report(team_id, None)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except requests.RequestException as exc:
        raise HTTPException(status_code=502, detail=f"Could not deliver the Slack report: {exc}") from exc
    return {"message": "Team report delivered to Slack."}


_scheduler = None


def start_scheduler():
    global _scheduler
    if _scheduler and _scheduler.running:
        print("Scheduler already running; skipping re-init.")
        return
    app_timezone = ZoneInfo(os.getenv("APP_TIMEZONE", "Asia/Kolkata"))
    _scheduler = BackgroundScheduler(timezone=app_timezone)
    # Send a report for every team, rather than assuming that team ID 1 exists.
    def send_all_team_reports():
        for team in get_database().teams.find({}, {"id": 1}):
            try:
                send_slack_report(int(team["id"]), None)
            except Exception as exc:
                print(f"Scheduled Slack report failed for team {team.get('id')}: {exc}")

    _scheduler.add_job(send_all_team_reports, "cron", hour=10, minute=0)
    _scheduler.start()
    print("Daily Slack auto-report scheduled for 10:00 AM")


@app.get("/health")
async def health():
    try:
        get_database().command("ping")
        database_status = "connected"
    except Exception:
        database_status = "disconnected"
    return {
        "status": "ok" if database_status == "connected" else "degraded",
        "database": database_status,
        "slack": "configured" if os.getenv("SLACK_WEBHOOK_URL") else "not_configured",
        "date": datetime.now(ZoneInfo(os.getenv("APP_TIMEZONE", "Asia/Kolkata"))).date().isoformat(),
    }


class StartStandupRequest(BaseModel):
    team_id: str
    scheduled_by: Optional[str] = None


@app.post("/start-standup")
async def start_standup(payload: StartStandupRequest):
    return {
        "message": "standup trigger received",
        "team_id": payload.team_id,
        "scheduled_by": payload.scheduled_by,
    }
