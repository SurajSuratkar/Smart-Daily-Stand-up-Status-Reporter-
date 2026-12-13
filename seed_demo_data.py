"""Seed a clearly labelled, repeatable demo workspace for local testing.

Run only against a development/test MongoDB database:
    python seed_demo_data.py

All demo accounts use the temporary password printed at the end. Never run this
against production data. The script only creates records with demo_seed=True and
does not modify or delete existing business records.
"""
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo
import os

from dotenv import load_dotenv

from database import get_database, init_db, next_sequence
from security import hash_password

load_dotenv()

TIMEZONE = ZoneInfo(os.getenv("APP_TIMEZONE", "Asia/Kolkata"))
DEMO_PASSWORD = "Demo-Only-2026!"
TEAMS = [
    {"name": "Product & Engineering", "lead_name": "Aarav Mehta"},
    {"name": "QA & Operations", "lead_name": "Isha Sharma"},
]
EMPLOYEES = [
    ("Aarav Mehta", "aarav.mehta@example.com", 0),
    ("Diya Patel", "diya.patel@example.com", 0),
    ("Kabir Shah", "kabir.shah@example.com", 0),
    ("Anaya Desai", "anaya.desai@example.com", 0),
    ("Rohan Kulkarni", "rohan.kulkarni@example.com", 0),
    ("Meera Joshi", "meera.joshi@example.com", 0),
    ("Ishaan Rao", "ishaan.rao@example.com", 1),
    ("Sara Khan", "sara.khan@example.com", 1),
    ("Vivaan Nair", "vivaan.nair@example.com", 1),
    ("Aditi Verma", "aditi.verma@example.com", 1),
    ("Arjun Reddy", "arjun.reddy@example.com", 1),
    ("Myra Singh", "myra.singh@example.com", 1),
]

WORK = [
    ("Reviewed sprint tickets and clarified acceptance criteria.",
     "Implement the assigned API changes and update the pull request.", "None"),
    ("Completed UI refinements and fixed responsive layout issues.",
     "Connect the employee form to the API and validate error states.", "Waiting for API field confirmation"),
    ("Added unit tests for the reporting service.",
     "Expand edge-case coverage and review CI results.", "None"),
    ("Updated MongoDB queries and checked indexes.",
     "Verify query performance and document the schema.", "None"),
    ("Prepared the release checklist and reviewed open defects.",
     "Re-test resolved defects and update the QA report.", "Test environment access pending"),
    ("Reviewed customer feedback and prioritized usability fixes.",
     "Share revised user flows with the product team.", "None"),
    ("Executed regression tests for the latest build.",
     "Run cross-browser checks and log reproducible defects.", "None"),
    ("Validated API responses and refreshed test cases.",
     "Automate the remaining smoke tests.", "Test data dependency"),
    ("Checked deployment logs and monitored service health.",
     "Prepare the staging deployment verification.", "None"),
    ("Reconciled open issues and updated the operations tracker.",
     "Close verified tickets and share the daily status.", "None"),
    ("Reviewed pull requests and resolved code review comments.",
     "Complete integration testing with the frontend.", "None"),
    ("Prepared documentation for the latest feature release.",
     "Review documentation with the team lead.", "None"),
]


def main():
    if os.getenv("APP_ENV", "development").lower() == "production":
        raise SystemExit("Refusing to seed demo data when APP_ENV=production.")
    if os.getenv("ALLOW_DEMO_SEED", "").lower() not in {"1", "true", "yes"}:
        raise SystemExit(
            "Safety check: set ALLOW_DEMO_SEED=true in your local shell, "
            "then rerun. Use a development/test database only."
        )

    init_db()
    db = get_database()
    team_ids = []
    for team in TEAMS:
        existing = db.teams.find_one({"name": team["name"], "demo_seed": True})
        if existing:
            team_ids.append(existing["id"])
            continue
        team_id = next_sequence("team_id")
        db.teams.insert_one({
            "id": team_id, **team, "demo_seed": True,
            "created_at": datetime.utcnow(),
        })
        team_ids.append(team_id)

    employee_ids = {}
    created_employees = 0
    for name, email, team_index in EMPLOYEES:
        existing = db.employees.find_one({"email": email})
        if existing:
            if existing.get("demo_seed") is True:
                employee_ids[email] = existing
                continue
            raise SystemExit(
                f"{email} already exists and is not a demo account; "
                "refusing to change that account."
            )
        employee = {
            "name": name,
            "email": email,
            "password_hash": hash_password(DEMO_PASSWORD),
            "role": "employee",
            "team_id": team_ids[team_index],
            "active": True,
            "demo_seed": True,
            "created_at": datetime.utcnow(),
        }
        db.employees.insert_one(employee)
        employee_ids[email] = employee
        created_employees += 1

    today = datetime.now(TIMEZONE).date()
    created_updates = 0
    for day_offset in range(4, -1, -1):
        local_day = today - timedelta(days=day_offset)
        local_created = datetime.combine(local_day, time(hour=9, minute=30), tzinfo=TIMEZONE)
        created_at = local_created.astimezone(ZoneInfo("UTC")).replace(tzinfo=None)
        for index, (name, email, team_index) in enumerate(EMPLOYEES):
            demo_key = f"{email}:{local_day.isoformat()}"
            if db.standups.find_one({"demo_key": demo_key}):
                continue
            yesterday, today_task, blockers = WORK[index]
            # Deliberate repeat blocker and unchanged task provide risk-dashboard examples.
            if index == 1 and day_offset in {0, 1}:
                blockers = "Waiting for API field confirmation"
            if index == 2 and day_offset in {0, 1}:
                today_task = "Expand edge-case coverage and review CI results."
            db.standups.insert_one({
                "id": next_sequence("standup_id"),
                "team_id": team_ids[team_index],
                "user_name": name,
                "yesterday": yesterday,
                "today": today_task,
                "blockers": blockers,
                "created_at": created_at,
                "demo_seed": True,
                "demo_key": demo_key,
            })
            created_updates += 1

    print("Demo data seeding complete.")
    print(f"Teams available: {len(team_ids)}")
    print(f"Employees created this run: {created_employees} (12 demo employees total)")
    print(f"Daily updates created this run: {created_updates} (up to 60 total)")
    print(f"Demo sign-in password for all demo employees: {DEMO_PASSWORD}")
    print("Demo employee emails:")
    for _, email, _ in EMPLOYEES:
        print(f"  - {email}")
    print("These are fictional test accounts. Do not use the demo password in production.")


if __name__ == "__main__":
    main()
