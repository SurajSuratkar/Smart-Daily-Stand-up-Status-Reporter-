"""One-time migration from the legacy standup.db SQLite file to MongoDB.

Run after setting MONGODB_URI and MONGODB_DATABASE:
    python migrate_sqlite_to_mongo.py
"""
import os
import sqlite3
from datetime import datetime

from dotenv import load_dotenv
from pymongo import MongoClient, ASCENDING, DESCENDING

load_dotenv()

SQLITE_PATH = os.getenv("SQLITE_PATH", "./standup.db")
MONGODB_URI = os.getenv("MONGODB_URI")
MONGODB_DATABASE = os.getenv("MONGODB_DATABASE", "standup_reporter")


def parse_datetime(value):
    if not value:
        return datetime.utcnow()
    if isinstance(value, datetime):
        return value
    return datetime.fromisoformat(str(value).replace("Z", "+00:00")).replace(tzinfo=None)


def main():
    if not MONGODB_URI:
        raise SystemExit("MONGODB_URI is missing. Set it in your .env file.")
    if not os.path.exists(SQLITE_PATH):
        raise SystemExit(f"SQLite database not found: {SQLITE_PATH}")

    sqlite = sqlite3.connect(SQLITE_PATH)
    sqlite.row_factory = sqlite3.Row
    mongo_client = MongoClient(MONGODB_URI, serverSelectionTimeoutMS=10000)
    mongo_client.admin.command("ping")
    db = mongo_client[MONGODB_DATABASE]

    team_rows = sqlite.execute(
        "SELECT id, name, lead_name, created_at FROM team"
    ).fetchall()
    standup_rows = sqlite.execute(
        "SELECT id, team_id, user_name, yesterday, today, blockers, created_at FROM standup"
    ).fetchall()

    teams = [
        {
            "id": row["id"],
            "name": row["name"],
            "lead_name": row["lead_name"],
            "created_at": parse_datetime(row["created_at"]),
        }
        for row in team_rows
    ]
    standups = [
        {
            "id": row["id"],
            "team_id": row["team_id"],
            "user_name": row["user_name"],
            "yesterday": row["yesterday"],
            "today": row["today"],
            "blockers": row["blockers"],
            "created_at": parse_datetime(row["created_at"]),
        }
        for row in standup_rows
    ]

    db.teams.create_index([("id", ASCENDING)], unique=True)
    db.standups.create_index([("id", ASCENDING)], unique=True)
    db.standups.create_index([("team_id", ASCENDING), ("created_at", DESCENDING)])

    for team in teams:
        db.teams.replace_one({"id": team["id"]}, team, upsert=True)
    for standup in standups:
        db.standups.replace_one({"id": standup["id"]}, standup, upsert=True)

    # Initialize counters beyond the highest migrated IDs so new records do not collide.
    db.counters.update_one(
        {"_id": "team_id"},
        {"$max": {"sequence_value": max((item["id"] for item in teams), default=0)}},
        upsert=True,
    )
    db.counters.update_one(
        {"_id": "standup_id"},
        {"$max": {"sequence_value": max((item["id"] for item in standups), default=0)}},
        upsert=True,
    )

    print(f"Migrated {len(teams)} teams and {len(standups)} stand-up records.")
    print(f"MongoDB database: {MONGODB_DATABASE}")
    print("The SQLite database was left unchanged.")
    sqlite.close()
    mongo_client.close()


if __name__ == "__main__":
    main()
