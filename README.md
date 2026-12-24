# AI-Based Personalized Learning System Using Multi-Agent Reinforcement Learning (MARL)

End-to-end web application built directly from the project specification:
- **Frontend**: HTML5, CSS3 (calm academic light design system), Vanilla JavaScript SPA + pure SVG charts (zero CDN breakage)
- **Backend**: Python + Django + REST JSON APIs + Gunicorn + WhiteNoise
- **AI Engine**: Multi-Agent Reinforcement Learning (Student, Tutor, Evaluator, Coordinator agents) with persistent Q-Learning + cooperative QMIX-inspired value mixing
- **Database**: SQLite (zero-config local dev) & **MySQL 8.0** (production ready via `DB_ENGINE=mysql` + `database/schema.sql`)
- **Hosting**: `Dockerfile`, `docker-compose.yml` (Django + MySQL 8 + Nginx), `render.yaml`, `Procfile`, `runtime.txt`

## Demo Accounts

| Role | Username | Password |
| --- | --- | --- |
| **Student** | `aarav` | `student123` |
| **Student (Mentor)** | `diya` | `student123` |
| **Tutor** | `dr.meera` | `tutor123` |
| **Admin** | `admin` | `admin123` |

## Quick Local Run (SQLite)

```bash
cd marl_learning
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_marl
python manage.py runserver 0.0.0.0:8000
```

## Production Hosting — Docker Compose (Django + MySQL 8 + Nginx)

```bash
cp .env.example .env
# Edit DJANGO_SECRET_KEY, DB_PASSWORD, MYSQL_ROOT_PASSWORD in .env
docker compose up -d --build
```

The stack launches:
1. `db` — MySQL 8.0 initialized from `database/schema.sql` with persistent volume & healthcheck
2. `web` — Django + Gunicorn running migrations, `collectstatic`, idempotent seeding, and `/health/`
3. `nginx` — Reverse proxy with gzip compression & security headers on port `80`

## Cloud Hosting Options

- **Render.com**: Push repo and deploy via `render.yaml` Blueprint (uses Gunicorn + WhiteNoise + `/health/`).
- **Railway / Heroku**: Uses `Procfile` (`sh scripts/entrypoint.sh`) and `runtime.txt`. Attach a MySQL plugin and set `DB_ENGINE=mysql`, `DB_HOST`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`.

## Architecture Mapping

See [`database/architecture.md`](database/architecture.md) for the full 7-block pipeline Mermaid diagram, ERD, and REST API contract.
