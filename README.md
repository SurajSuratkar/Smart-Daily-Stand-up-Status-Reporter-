# 🤖 Smart Daily Stand-up & Status Reporter  
**AI-powered automated stand-up assistant for teams — built with FastAPI, Groq, SQLModel, and Slack integration.**

---

## 🚀 Overview

**Smart Daily Stand-up & Status Reporter** automates your team’s daily stand-up process.

It collects updates from team members, summarizes them using AI, detects risks (like stale tasks or blockers), and sends a beautifully formatted report to Slack — both instantly and daily at 10 AM.

This project demonstrates **AI automation**, **NLP summarization**, **risk detection**, and **workflow orchestration** — all built in Python using modern frameworks.

---

## 🧩 Features

| Feature | Description |
|----------|--------------|
| 🤖 **AI Summarization (Groq)** | Uses LLaMA 3.1 model to generate concise team summaries |
| 📅 **Automated Scheduler** | Sends a full stand-up summary report every day at 10 AM |
| 🧍 **Individual Updates** | Instantly posts each team member’s update to Slack |
| ⚠️ **Risk Detection** | Flags stale tasks, repeated blockers, and missing updates |
| 💬 **Slack Integration** | Sends professional Slack messages using Block Kit formatting |
| 🧠 **Database Persistence** | Stores all updates using SQLModel + SQLite |
| 🛠️ **Extensible Design** | Supports follow-up agents, dashboards, and integrations |

---

 🏗️ Architecture

User submits standup (API/Slack) 
        ↓
FastAPI stores update in database
        ↓
Groq LLaMA model summarizes all standups
        ↓
Risk detection agent flags issues
        ↓
Slack message auto-sent (individual or full summary)



Installation & Setup
1️⃣ Clone the Repository
git clone https://github.com/<your-username>/smart-daily-standup-reporter.git
cd smart-daily-standup-reporter

2️⃣ Create a Virtual Environment
python -m venv venv
source venv/bin/activate  # on macOS/Linux
venv\Scripts\activate     # on Windows

3️⃣ Install Dependencies
pip install -r requirements.txt

4️⃣ Create an Environment File

Make a .env file in the project root:

GROQ_API_KEY=your_groq_api_key_here
SLACK_WEBHOOK_URL=https://hooks.slack.com/services/XXXX/YYYY/ZZZZ


Or copy the example:

cp .env.example .env

5️⃣ Start the Server
uvicorn main:app --reload
