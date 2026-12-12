# 🤖 Smart Daily Stand-up & Status Reporter

AI-powered daily stand-up assistant built with **FastAPI, MongoDB, Groq, and Slack**.

## Features

- Submit and retrieve team stand-up updates through FastAPI.
- Store teams and stand-ups in MongoDB Atlas.
- Summarize updates with Groq (LLaMA 3.1), with a rule-based fallback.
- Detect unchanged tasks, repeated blockers, and overdue updates from previously active contributors.
- Send individual updates and daily team reports to Slack.
- Keep integer team and stand-up IDs for compatibility with the original API.

## Architecture

```text
Web client / API
      |
      v
   FastAPI
      |
      +------> MongoDB Atlas (teams, standups, counters)
      |
      +------> Groq LLaMA summarization
      |
      +------> Slack incoming webhook
      |
      +------> APScheduler (daily 10:00 report)
```

## Requirements

- Python 3.10+
- MongoDB Atlas cluster or a local MongoDB server
- Optional: Groq API key
- Optional: Slack Incoming Webhook URL

## Setup

1. Clone the repository and enter the project folder:

   ```bash
   git clone https://github.com/SurajSuratkar/Smart-Daily-Stand-up-Status-Reporter-.git
   cd Smart-Daily-Stand-up-Status-Reporter-
   ```

2. Create and activate a virtual environment:

   **Windows**
   ```powershell
   python -m venv .venv
   .venv\\Scripts\\activate
   ```

   **macOS / Linux**
   ```bash
   python -m venv .venv
   source .venv/bin/activate
   ```

3. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

4. Create your local environment file:

   **Windows**
   ```powershell
   Copy-Item .env.example .env
   ```

   **macOS / Linux**
   ```bash
   cp .env.example .env
   ```

5. Edit `.env` and set:

   - `MONGODB_URI`: MongoDB Atlas connection string. In Atlas, create a database user and allow your application IP in Network Access.
   - `MONGODB_DATABASE`: database name (defaults to `standup_reporter`).
   - `GROQ_API_KEY`: optional; without it the API uses its rule-based summary.
   - `SLACK_WEBHOOK_URL`: optional; without it Slack notifications are skipped.
   - `APP_BASE_URL`: API base URL used by Slack report delivery.

6. Start the API:

   ```bash
   uvicorn main:app --reload
   ```

7. Open the interactive API docs at `http://127.0.0.1:8000/docs`. Check `/health` to verify MongoDB connectivity.

## Migrate existing SQLite data

If you have an existing `standup.db`, keep a backup and configure `MONGODB_URI` first. Then run:

```bash
python migrate_sqlite_to_mongo.py
```

The migration copies teams and stand-up records while preserving their integer IDs and timestamps. It is safe to run more than once because records are upserted. The original SQLite file is not modified or deleted.

If you no longer need SQLite after verifying the MongoDB data, archive the database backup yourself.

## API endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/health` | API and MongoDB health |
| POST | `/teams` | Create a team |
| GET | `/teams` | List teams |
| POST | `/standup` | Submit a stand-up update |
| GET | `/standup` | List stand-up updates |
| GET | `/report/today/{team_id}` | Today's AI summary |
| GET | `/risk/today/{team_id}` | Team risk report |
| GET | `/dashboard/today/{team_id}` | Dashboard summary, risks, and updates |
| POST | `/notify/slack/{team_id}` | Send a team report to Slack |
| POST | `/start-standup` | Stand-up trigger placeholder |

## Security notes

- Never commit `.env` or real API keys.
- Use a dedicated MongoDB database user with only the required database permissions.
- Restrict MongoDB Atlas Network Access to trusted application IP addresses where practical.
- Employee and manager sign-in and role-based API access are implemented. The manager creates employee accounts and assigns teams. Missing-update detection currently reasons about people who have previously submitted a stand-up; roster-based missing-update detection can be expanded separately.
- Deployments should set `APP_BASE_URL` to the publicly reachable HTTPS API URL. The scheduler should run in only one application instance to avoid duplicate Slack reports.


## Slack notifications

1. Create or open a Slack app at https://api.slack.com/apps.
2. Enable **Incoming Webhooks** and add a webhook to the channel that should receive stand-up messages.
3. Put the webhook URL in the backend root `.env` file as `SLACK_WEBHOOK_URL=...`. Never commit this URL.
4. Restart FastAPI after changing `.env`.
5. Submit a stand-up in the Employee Portal. The response will show whether the Slack notification was delivered.
6. To send a full team report manually, use `POST /notify/slack/{team_id}` in `/docs`. It now returns an error if Slack is not configured or delivery fails.

The daily team report is scheduled for 10:00 AM in `APP_TIMEZONE` (default: `Asia/Kolkata`). The backend process must be running at that time.


## Authentication and role-based access

The portal uses email/password sign-in and short-lived (8-hour) signed bearer tokens.

### First-time manager setup

1. Add these values to the backend root `.env` file. Do not commit that file:
   - `JWT_SECRET_KEY`: a cryptographically random secret of at least 32 characters. Generate one with `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
   - `BOOTSTRAP_MANAGER_NAME`: display name for the first manager.
   - `BOOTSTRAP_MANAGER_EMAIL`: manager sign-in email.
   - `BOOTSTRAP_MANAGER_PASSWORD`: strong password of at least 12 characters.
2. Restart FastAPI. On startup, the app creates the manager account if that email does not already exist. It does not reset an existing manager password.
3. Sign in through the React app using those credentials.
4. Use **People & teams** to create teams and employee accounts. Each employee must be assigned to a team and receives a temporary password to share securely.

Never use the example placeholder values as real credentials. The application refuses the documented bootstrap placeholders and refuses to issue tokens when the JWT secret is not configured.

### Roles

- **Manager**: create teams, create employee accounts, list employees, reassign employees to teams, and view team reports and risk signals.
- **Employee**: view only their assigned team and submit their own stand-up. The API takes the employee name and team assignment from the authenticated account; it ignores identity fields supplied by the browser.
- There is no public registration endpoint. Managers create employee accounts.

Passwords are stored as salted PBKDF2-HMAC-SHA256 hashes. API routes other than sign-in, health, and API documentation require a valid bearer token. The frontend keeps the access token in session storage and clears it on sign-out or an unauthorized response.

### New authentication endpoints

| Method | Endpoint | Access | Purpose |
|---|---|---|---|
| POST | `/auth/login` | Public | Sign in and receive an access token |
| GET | `/auth/me` | Signed in | Read the current account |
| POST | `/employees` | Manager | Create an employee account |
| GET | `/employees` | Manager | List employee accounts |
| PATCH | `/employees/{email}/team` | Manager | Change an employee's team |

After changing `.env`, restart the backend. Existing users and stand-up records are preserved; employee accounts are stored in the MongoDB `employees` collection.
