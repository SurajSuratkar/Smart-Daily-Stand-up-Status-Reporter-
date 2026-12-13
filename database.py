"""MongoDB connection and collection helpers."""
import os
from functools import lru_cache

from dotenv import load_dotenv
from pymongo import ASCENDING, DESCENDING, MongoClient
from pymongo.database import Database

load_dotenv()

MONGODB_URI = os.getenv("MONGODB_URI")
MONGODB_DATABASE = os.getenv("MONGODB_DATABASE", "standup_reporter")


@lru_cache(maxsize=1)
def get_client() -> MongoClient:
    """Create one reusable MongoDB client for this application process."""
    if not MONGODB_URI:
        raise RuntimeError(
            "MONGODB_URI is missing. Add your MongoDB Atlas connection string to .env."
        )
    return MongoClient(MONGODB_URI, serverSelectionTimeoutMS=10000)


def get_database() -> Database:
    return get_client()[MONGODB_DATABASE]


def init_db() -> None:
    """Verify connectivity and create indexes used by API queries."""
    db = get_database()
    get_client().admin.command("ping")
    db.teams.create_index([("id", ASCENDING)], unique=True)
    db.employees.create_index([("email", ASCENDING)], unique=True)
    db.standups.create_index([("id", ASCENDING)], unique=True)
    db.standups.create_index([("team_id", ASCENDING), ("created_at", DESCENDING)])
    db.standups.create_index(
        [("team_id", ASCENDING), ("user_name", ASCENDING), ("created_at", DESCENDING)]
    )
    db.counters.update_one(
        {"_id": "team_id"}, {"$setOnInsert": {"sequence_value": 0}}, upsert=True
    )
    db.counters.update_one(
        {"_id": "standup_id"}, {"$setOnInsert": {"sequence_value": 0}}, upsert=True
    )
    print(f"Connected to MongoDB database: {MONGODB_DATABASE}")


def next_sequence(name: str) -> int:
    """Return an atomic, increasing integer ID to preserve the existing API."""
    result = get_database().counters.find_one_and_update(
        {"_id": name},
        {"$inc": {"sequence_value": 1}},
        upsert=True,
        return_document=True,
    )
    return int(result["sequence_value"])
