# Smart Daily Stand-up & Status Reporter — Project Guide

This guide explains the application from the browser to the database and back.

## 1. What the application does

The project collects each employee's daily stand-up (yesterday's work, today's plan, and blockers), stores it in MongoDB, creates a team summary, detects a few simple risk signals, and can post reports to Slack.

There are two authenticated roles:

- **Manager** signs in, creates teams, creates employee accounts, assigns employees to teams, and views reports.
- **Employee** signs in, sees only their assigned team, and submits their own stand-up.

There is no public sign-up form. A manager provisions employee accounts.

## 2. Architecture at a glance

```text
React + Vite browser app
        |
        | JSON requests + Authorization: Bearer <token>
        v
FastAPI (main.py)
        |
        +--> security.py: password verification, token signing/verification
        |
        +--> database.py --> MongoDB Atlas
        |                    |-- teams
        |                    |-- employees
        |                    |-- standups
        |                    |-- counters
        |
        +--> Groq API (optional AI summary)
        |
        +--> Slack Incoming Webhook (optional notifications)
        |
        +--> APScheduler (daily 10:00 report, app timezone)
```

The Vite development server proxies `/api` requests to FastAPI. In production, configure `VITE_API_BASE_URL` to point at the deployed API or configure a same-origin reverse proxy.

## 3. Important files

| File | Responsibility |
|---|---|
| `main.py` | FastAPI routes, authorization middleware, stand-up/report logic, Slack messages, scheduler |
| `security.py` | PBKDF2 password hashing and signed, expiring bearer tokens |
| `database.py` | MongoDB client, indexes, and integer ID counters |
| `models.py` | Pydantic validation for teams and stand-ups |
| `tests/test_api.py` | API tests using fake in-memory collections |
| `frontend/src/App.jsx` | Login, employee portal, manager dashboard, people/team management |
| `frontend/src/api.js` | Central API client and bearer-token header |
| `frontend/src/styles.css` | UI styling |
| `frontend/vite.config.js` | Development proxy from Vite to FastAPI |
| `.env.example` | Safe configuration template; never put real secrets here |
| `README.md` | Setup and API reference |

## 4. Sign-in and security flow

1. The first manager is provisioned at backend startup from `BOOTSTRAP_MANAGER_NAME`, `BOOTSTRAP_MANAGER_EMAIL`, and `BOOTSTRAP_MANAGER_PASSWORD` in the private root `.env`.
2. The password is salted and hashed with PBKDF2-HMAC-SHA256. The plain password is not stored.
3. On sign-in, `POST /auth/login` verifies the hash and issues a signed token that expires after eight hours.
4. The frontend keeps the token in browser session storage and attaches it as a Bearer token to protected API calls.
5. Middleware validates the token and reloads the active user from MongoDB on each protected request. This means deactivating an account or changing its role takes effect without waiting for token expiry.
6. Employee requests are restricted to their assigned team and their own stand-up identity. The server overwrites the submitted employee name, team ID, stand-up ID, and timestamp with trusted account/server values.
7. Managers can administer teams and employee accounts and access workspace reports.

The JWT signing key must be private, random, and at least 32 characters. The documented placeholders are rejected. Use HTTPS in production. Session storage reduces persistence after closing the browser tab but is still accessible to JavaScript; protect the frontend against cross-site scripting and consider an HttpOnly secure cookie architecture for a higher-security production deployment.

## 5. Manager onboarding

1. Set a random `JWT_SECRET_KEY` and strong bootstrap manager credentials in root `.env`.
2. Start FastAPI. It creates the bootstrap manager only if that email does not already exist.
3. Sign in as the manager.
4. Open **People & teams** and create one or more teams.
5. Create each employee with their name, email, a temporary password of at least 12 characters, and a team assignment.
6. Share the temporary password securely. Do not send it in a public channel.

The bootstrap process does not reset an existing manager password. If the manager already exists, use that account's current password.

## 6. Employee stand-up flow

1. Employee signs in.
2. The app requests the employee profile and assigned team.
3. Employee submits yesterday, today, and optional blockers.
4. FastAPI takes the employee name and team assignment from the authenticated MongoDB account, not from the browser form.
5. The server generates the stand-up ID and creation timestamp.
6. The stand-up is saved in MongoDB.
7. Slack notification is attempted. A failed Slack call does not undo the saved stand-up; the API returns a delivery status.

## 7. Manager dashboard flow

1. Manager selects a team and report date.
2. The frontend requests dashboard, summary, and risk endpoints in parallel.
3. FastAPI converts the selected local calendar day into UTC-naive query boundaries, matching how timestamps are stored.
4. Dashboard results include daily updates, a team summary, and risk signals.
5. The frontend renders counts, summary text, employee activity, and risks.

## 8. How summaries and risks work

### AI summary

When `GROQ_API_KEY` is configured, the backend asks Groq's Llama model to summarize the updates. If Groq is unavailable or errors, it falls back to a deterministic text summary. The app can therefore still produce a basic summary without Groq.

### Risk checks

The current checks identify:
- **Stale task**: the employee's "today" task is unchanged from the previous day's "today" task.
- **Repeated blocker**: the same non-empty blocker is reported on consecutive days.
- **Missing update**: a previously active contributor has not submitted within the configured look-back window.

These are heuristic signals, not proof of a delivery problem. Current missing-update detection is based on users who have submitted at least one stand-up; it is not yet a full attendance check against the employee roster.

## 9. MongoDB collections

- `teams`: integer team ID, team name, lead name, creation date.
- `employees`: name, normalized email, password hash, role, team assignment, active flag, creation date.
- `standups`: integer stand-up ID, team ID, employee name, yesterday, today, blockers, creation date.
- `counters`: atomic sequences used to preserve integer team and stand-up IDs.

Indexes enforce unique team IDs, employee emails, and stand-up IDs, and speed up team/date and team/employee/date lookups.

## 10. API access summary

| Endpoint | Access | Purpose |
|---|---|---|
| `GET /health` | Public | API/database health |
| `POST /auth/login` | Public | Sign in |
| `GET /auth/me` | Signed in | Current profile |
| `GET /teams` | Signed in | Manager sees teams; employee sees assigned team |
| `POST /teams` | Manager | Create team |
| `POST /employees` | Manager | Create employee account |
| `GET /employees` | Manager | List employees |
| `PATCH /employees/{email}/team` | Manager | Reassign employee |
| `POST /standup` | Employee | Submit own stand-up |
| `GET /standup` | Manager | List stand-ups |
| `GET /dashboard/today/{team_id}` | Manager | Dashboard data |
| `GET /report/today/{team_id}` | Manager | Summary |
| `GET /risk/today/{team_id}` | Manager | Risk signals |
| `POST /notify/slack/{team_id}` | Manager | Send team report to Slack |

## 11. Run and verify locally

Backend, from the repository root:

```powershell
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m pytest -v
uvicorn main:app --reload
```

Frontend, in a second terminal:

```powershell
cd frontend
npm install
npm run build
npm run dev
```

Open the Vite URL printed in the terminal. API docs are at `http://127.0.0.1:8000/docs`.

The automated tests use fake in-memory database collections; they do not validate live MongoDB credentials, a real Groq key, or real Slack delivery. Verify those integrations separately with non-production test data before deployment.

## 12. Production checklist

- Use HTTPS for frontend and API.
- Use a strong unique `JWT_SECRET_KEY`; never commit `.env`.
- Rotate any credential that has ever been exposed.
- Restrict MongoDB network access and use a least-privilege database user.
- Configure exact allowed frontend origins.
- Configure Groq and Slack only if needed.
- Run the scheduler in exactly one backend instance to avoid duplicate scheduled reports.
- Add password reset/change, login rate limiting, account deactivation UI, audit logging, and stronger session/cookie controls before a public production launch.
