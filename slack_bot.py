"""Slack Socket Mode bot for submitting employee stand-ups directly in Slack."""
import json
import logging
import os
import threading
from datetime import datetime

from slack_bolt import App
from slack_bolt.adapter.socket_mode import SocketModeHandler

from database import get_database, next_sequence
from models import Standup

logger = logging.getLogger(__name__)
_bot_thread = None
_bot_lock = threading.Lock()


def _build_standup_modal(channel_id: str) -> dict:
    return {
        "type": "modal",
        "callback_id": "standup_submission",
        "private_metadata": json.dumps({"channel_id": channel_id}),
        "title": {"type": "plain_text", "text": "Daily stand-up"},
        "submit": {"type": "plain_text", "text": "Submit update"},
        "close": {"type": "plain_text", "text": "Cancel"},
        "blocks": [
            {
                "type": "input",
                "block_id": "yesterday_block",
                "label": {"type": "plain_text", "text": "What did you complete yesterday?"},
                "element": {
                    "type": "plain_text_input",
                    "action_id": "yesterday",
                    "multiline": True,
                    "placeholder": {"type": "plain_text", "text": "Describe completed work"},
                },
            },
            {
                "type": "input",
                "block_id": "today_block",
                "label": {"type": "plain_text", "text": "What will you work on today?"},
                "element": {
                    "type": "plain_text_input",
                    "action_id": "today",
                    "multiline": True,
                    "placeholder": {"type": "plain_text", "text": "Describe today's plan"},
                },
            },
            {
                "type": "input",
                "optional": True,
                "block_id": "blockers_block",
                "label": {"type": "plain_text", "text": "Any blockers?"},
                "element": {
                    "type": "plain_text_input",
                    "action_id": "blockers",
                    "multiline": True,
                    "placeholder": {"type": "plain_text", "text": "Enter blockers or leave blank"},
                },
            },
        ],
    }


def _employee_for_slack_user(client, slack_user_id: str):
    """Resolve the Slack identity by verified workspace email, never typed form data."""
    response = client.users_info(user=slack_user_id)
    profile = (response.get("user") or {}).get("profile") or {}
    email = (profile.get("email") or "").strip().lower()
    if not email:
        raise ValueError(
            "Slack did not provide an email for your account. Ask your workspace admin "
            "to enable users:read.email and ensure your Slack profile has an email."
        )
    employee = get_database().employees.find_one(
        {"email": email, "role": "employee", "active": True}
    )
    if not employee:
        raise ValueError(
            f"No active employee account is registered for {email}. "
            "Ask your manager to create or activate your portal account using this email."
        )
    if employee.get("team_id") is None:
        raise ValueError("Your employee account has no team assigned. Ask your manager to assign a team.")
    return employee


def build_slack_app() -> App:
    bot = App(token=os.environ["SLACK_BOT_TOKEN"])

    @bot.command("/standup")
    def open_standup_modal(ack, body, client, logger):
        ack()
        try:
            client.views_open(
                trigger_id=body["trigger_id"],
                view=_build_standup_modal(body.get("channel_id", "")),
            )
        except Exception:
            logger.exception("Could not open the Slack stand-up form")

    @bot.view("standup_submission")
    def handle_standup_submission(ack, body, view, client, logger):
        values = view.get("state", {}).get("values", {})
        yesterday = values.get("yesterday_block", {}).get("yesterday", {}).get("value", "").strip()
        today = values.get("today_block", {}).get("today", {}).get("value", "").strip()
        blockers = values.get("blockers_block", {}).get("blockers", {}).get("value", "")
        blockers = (blockers or "").strip() or "None"

        errors = {}
        if not yesterday:
            errors["yesterday_block"] = "Please describe what you completed yesterday."
        if not today:
            errors["today_block"] = "Please describe what you will work on today."
        if errors:
            ack(response_action="errors", errors=errors)
            return

        try:
            employee = _employee_for_slack_user(client, body["user"]["id"])
            standup = Standup(
                id=next_sequence("standup_id"),
                team_id=int(employee["team_id"]),
                user_name=employee["name"],
                yesterday=yesterday,
                today=today,
                blockers=blockers,
                created_at=datetime.utcnow(),
            )
            payload = standup.model_dump()
            get_database().standups.insert_one(payload.copy())
            ack()
            metadata = json.loads(view.get("private_metadata") or "{}")
            channel_id = metadata.get("channel_id")
            if channel_id:
                try:
                    client.chat_postEphemeral(
                        channel=channel_id,
                        user=body["user"]["id"],
                        text="Your daily stand-up was saved successfully. Thank you!",
                    )
                except Exception:
                    logger.exception("Stand-up was saved, but Slack confirmation could not be sent")
            try:
                # Reuse the existing webhook notification, if configured.
                from main import send_slack_report
                send_slack_report(team_id=standup.team_id, user_name=standup.user_name)
            except Exception:
                logger.exception("Stand-up was saved, but the existing webhook notification failed")
        except ValueError as exc:
            ack(response_action="errors", errors={
                "yesterday_block": str(exc)[:200],
            })
        except Exception:
            logger.exception("Could not save Slack stand-up submission")
            ack(response_action="errors", errors={
                "yesterday_block": "We could not save your update. Please try again or contact your manager.",
            })

    return bot


def start_slack_bot() -> None:
    """Start Socket Mode in a daemon thread when both Slack tokens are configured."""
    global _bot_thread
    app_token = os.getenv("SLACK_APP_TOKEN", "").strip()
    bot_token = os.getenv("SLACK_BOT_TOKEN", "").strip()
    if not app_token or not bot_token:
        print("Slack bot disabled: set SLACK_APP_TOKEN and SLACK_BOT_TOKEN in .env.")
        return
    if not app_token.startswith("xapp-") or not bot_token.startswith("xoxb-"):
        print("Slack bot disabled: check that SLACK_APP_TOKEN starts with xapp- and SLACK_BOT_TOKEN starts with xoxb-.")
        return
    with _bot_lock:
        if _bot_thread and _bot_thread.is_alive():
            print("Slack Socket Mode bot already running.")
            return

        def run():
            try:
                bot = build_slack_app()
                print("Starting Slack Socket Mode bot...")
                # start() installs process signal handlers and must run on the main thread.
                # connect() is thread-safe for this daemon-thread startup and keeps the
                # Socket Mode client running through its own websocket worker threads.
                handler = SocketModeHandler(bot, app_token)
                handler.connect()
                print("Slack Socket Mode connected and listening for commands.")
            except Exception:
                logger.exception("Slack Socket Mode bot stopped unexpectedly")

        _bot_thread = threading.Thread(target=run, name="slack-socket-mode", daemon=True)
        _bot_thread.start()
