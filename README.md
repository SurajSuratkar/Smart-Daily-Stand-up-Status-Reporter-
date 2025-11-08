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

## 🏗️ Architecture

```text
User submits standup (API/Slack) 
        ↓
FastAPI stores update in database
        ↓
Groq LLaMA model summarizes all standups
        ↓
Risk detection agent flags issues
        ↓
Slack message auto-sent (individual or full summary)
