# FLYX Demo

A full-stack web application demonstrating flow efficiency improvements for a data center build team using DMAIC metrics.

## Overview

FLYX Demo shows how flow efficiency can be improved through:
- Readiness gates and dependency checks
- Skill-based routing
- WIP limits
- KPI measurement

## Tech Stack

- **Backend**: Python Flask
- **Database**: SQLite with SQLAlchemy ORM
- **Frontend**: HTML, Bootstrap 5, Chart.js
- **Authentication**: Session-based with role-based access control

## Project Structure

```
├── app.py              # Flask application factory
├── models.py           # SQLAlchemy database models
├── seed.py             # Database seeding with demo data
├── routes/             # Flask blueprints
│   ├── auth.py         # Authentication routes
│   ├── dashboard.py    # Dashboard routes
│   ├── tasks.py        # Task management routes
│   ├── simulation.py   # Simulation control routes
│   ├── admin.py        # Admin user management
│   └── api.py          # API endpoints for CSV export
├── utils/
│   └── kpi.py          # KPI calculation functions
├── templates/          # Jinja2 HTML templates
├── static/             # CSS and JavaScript files
└── instance/           # SQLite database files
```

## User Roles

| Role | Username | Password | Permissions |
|------|----------|----------|-------------|
| Admin | admin | admin123 | Full access, simulation, user management |
| Manager | mgr1, mgr2 | password123 | View dashboards, export CSV, run simulations |
| Build Lead | lead01-lead18 | password123 | Create tasks, view own KPIs |
| Technician | tech01-tech22 | password123 | Update task status, log blocks |

## Demo Data

On first run, the app seeds:
- 43 users (1 admin, 2 managers, 18 leads, 22 techs)
- 40 skills across 5 categories
- 8-12 skills per technician with realistic proficiency

## Simulation

1. **Generate 50 Task Demands**: Creates tasks distributed among leads
2. **Simulate 7 Days of Execution**: Runs realistic workflow with blocks and rework

## KPIs

- **First Time Right Rate**: Tasks accepted without rework
- **Average Lead Time**: Ready to acceptance time
- **Dependency Violation Rate**: Tasks started with unmet dependencies
- **Rework Events per Workflow**: Reopened tasks normalized per 10
- **Blocked Time**: Average time in blocked state
- **Flow Efficiency**: Value-add time / Lead time
- **Timing Anomaly Rate**: Percentage of tasks with timestamp sequence issues

## Process Compliance

The app tracks timing anomalies when timestamps are out of order:
- `started_at` before `ready_at`
- `completed_at` before `started_at`
- `accepted_at` before `completed_at`

Anomalies are displayed as system control gaps, not worker performance issues. Lead time and flow efficiency show "N/A" for anomalous tasks.

Task details page has two sections:
- **Execution Outcome**: Worker-focused metrics (status, FTR, blocked time)
- **Process Compliance**: System-focused metrics (compliance status, timing anomalies)

## Running the App

The app runs on port 5000. Access at the provided URL.
