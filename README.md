# Asset Manager

A small web application for tracking IT assets: laptops, monitors, servers, network gear, phones and software licences. Who has each asset, where it is, what it cost and when its warranty ends.

Built with **Python (Flask)** and **SQLite**, packaged with **Docker**, and tested automatically with **GitHub Actions**.

## Features

- **Dashboard:** total assets, counts by status, value of assets in use, and warranties ending in the next 30 days.
- **Add, view, edit and delete assets.** Each asset gets an automatic tag such as `AST-00001`.
- **Search and filter** by name, tag, serial number, user, location, status or type.
- **Validation:** required fields, unique serial numbers, "Assigned" assets must name a person, warranty can't end before purchase.
- **Expired warranties** are highlighted in red.
- **Export to CSV** (respects the current filters).
- **JSON API** at `/api/assets` (same filters: `?q=`, `?status=`, `?type=`).
- **Health check** at `/health` for monitoring.

## Project structure

```
asset-manager/
├── app.py                  # Flask app: routes, validation, database
├── templates/              # HTML pages (Jinja2)
├── static/style.css        # Styling
├── tests/test_app.py       # Automated tests (pytest)
├── requirements.txt        # Runtime dependencies
├── requirements-dev.txt    # + test dependencies
├── Dockerfile              # Container image with a HEALTHCHECK
└── .github/workflows/ci.yml  # CI: run tests, build image, check /health
```

## Run it locally

Needs Python 3.10 or newer.

```bash
python -m venv .venv
source .venv/Scripts/activate      # Git Bash on Windows
# source .venv/bin/activate        # Linux / macOS
pip install -r requirements-dev.txt
python app.py
```

Open http://localhost:5000. The database is created automatically at `instance/assets.db`.

Run the tests:

```bash
pytest -v
```

## Run it with Docker

```bash
docker build -t asset-manager .
docker run -d --name asset-manager -p 5000:5000 -v asset-data:/data asset-manager
```

- `-v asset-data:/data` keeps the database when the container is replaced.
- `docker ps` shows the container as `healthy` once `/health` answers.

## Monitoring

| What | How |
|---|---|
| Application health | `GET /health` returns `{"status": "ok", "database": "ok"}` with HTTP 200, or HTTP 503 if the database fails |
| Container health | The Dockerfile's `HEALTHCHECK` calls `/health` every 30 seconds; Docker marks the container `unhealthy` after 3 failures |
| Request logs | Gunicorn writes every request to the container log: `docker logs -f asset-manager` |
| Every push | GitHub Actions runs the tests, builds the image, starts it and checks `/health` |

When hosted (for example on AWS EC2), point an uptime monitor such as an AWS CloudWatch Synthetics canary, a Route 53 health check or UptimeRobot at `http://<your-server>:5000/health`.

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `SECRET_KEY` | `dev-only-change-me` | Signs session cookies. **Set your own value when hosting.** |
| `DATABASE_PATH` | `instance/assets.db` (`/data/assets.db` in Docker) | SQLite database file |
| `PORT` | `5000` | Port for `python app.py` |
| `FLASK_DEBUG` | off | Set to `1` for auto-reload while developing |

## What I learned

- Building a CRUD web application with Flask and SQLite.
- Validating user input and using database constraints (unique serial numbers).
- Writing automated tests with pytest.
- Containerising an app with Docker, running as a non-root user, and adding a health check.
- Setting up CI with GitHub Actions to test and verify every change.

## Possible next steps

- Log in with user roles (admin / viewer).
- Keep a history of who had each asset.
- Deploy to AWS EC2 or ECS with Terraform.
- Switch SQLite to PostgreSQL (AWS RDS) for multiple users.
