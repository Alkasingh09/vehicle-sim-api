# Vehicle Simulation API

A containerised REST API for defining virtual vehicles and running energy-consumption simulations on them, built with **Python, Django REST Framework, MySQL and Docker Compose** and designed for deployment on **AWS EC2**.

Each vehicle is a small set of physical parameters (a lightweight "digital twin"). Each simulation run estimates energy use, range or fuel consumption for that vehicle over a city, mixed or highway drive cycle. The project shows how a simulation service can be packaged and run in the cloud: versioned REST endpoints, a relational database, containerised services, health checks, structured logging and environment-based configuration.

---

## Table of contents

1. [Architecture](#architecture)
2. [Tech stack](#tech-stack)
3. [Project structure](#project-structure)
4. [How the components work](#how-the-components-work)
5. [Quick start with Docker](#quick-start-with-docker)
6. [Docker commands explained](#docker-commands-explained)
7. [Running tests](#running-tests)
8. [Running without Docker](#running-without-docker)
9. [API documentation](#api-documentation)
10. [Configuration](#configuration)
11. [Deploying to AWS EC2](#deploying-to-aws-ec2)
12. [Security notes](#security-notes)
13. [Troubleshooting](#troubleshooting)
14. [Roadmap](#roadmap)

---

## Architecture

```mermaid
flowchart LR
    Client["Client<br/>(curl, Postman, browser)"] -->|"HTTP :80 / :8000"| Web

    subgraph Host["Docker host (laptop or AWS EC2)"]
        subgraph Net["Private Docker network"]
            Web["web container<br/>Gunicorn + Django REST Framework"]
            DB[("db container<br/>MySQL 8.4")]
        end
        Vol[("mysql_data volume")]
    end

    Web -->|"SQL :3306"| DB
    DB --- Vol
```

Request flow:

1. A client calls `/api/v1/...` on the host's published port.
2. **Gunicorn** passes the request to Django. `RequestLoggingMiddleware` logs the method, path, status and duration.
3. A **DRF viewset** validates the input with a **serializer**, then reads or writes through the Django ORM.
4. `POST /runs/{id}/execute/` calls `services.execute_run`, which locks the row, runs the pure-Python **simulator**, and stores the result as JSON in MySQL.
5. Any error is converted by `exceptions.custom_exception_handler` into one consistent JSON error format.

MySQL is **not** published to the host. Only the `web` container can reach it, over the private Compose network.

## Tech stack

| Layer | Technology |
| --- | --- |
| Language | Python 3.12 |
| Web framework | Django 5.2 LTS, Django REST Framework 3.16 |
| Database | MySQL 8.4 (PyMySQL driver); SQLite for quick local tests |
| App server | Gunicorn (3 workers), WhiteNoise for static files |
| Containers | Docker, Docker Compose |
| Cloud | AWS EC2 (Ubuntu 24.04) |
| OS / scripting | Linux, Bash, POSIX sh |
| Version control | Git, GitHub |

## Project structure

```
vehicle-sim-api/
├── config/                     # Django project configuration
│   ├── settings.py             # Settings read from environment variables
│   ├── urls.py                 # Root routes: /admin/ and /api/v1/
│   └── wsgi.py                 # WSGI entry point used by Gunicorn
├── simulations/                # Django app containing the API
│   ├── models.py               # Vehicle and SimulationRun tables
│   ├── serializers.py          # JSON conversion + validation rules
│   ├── views.py                # CRUD viewsets, execute action, health check
│   ├── urls.py                 # DRF router -> REST routes
│   ├── services.py             # Business logic: run a simulation, save result
│   ├── simulator.py            # Pure-Python vehicle energy model
│   ├── exceptions.py           # Uniform JSON error responses
│   ├── middleware.py           # Per-request logging
│   ├── admin.py                # Django admin registration
│   ├── migrations/             # Database schema migrations
│   └── tests/                  # Unit tests (simulator) + API tests
├── scripts/
│   ├── ec2_setup.sh            # Installs Docker + Compose on a fresh EC2 instance
│   └── smoke_test.sh           # End-to-end API check against a running server
├── Dockerfile                  # Multi-stage image build
├── docker-compose.yml          # web + db services, volume, healthchecks
├── entrypoint.sh               # Wait for DB -> migrate -> collectstatic -> start
├── requirements.txt            # Pinned Python dependencies
├── .env.example                # Template for secrets and settings
├── .gitignore / .dockerignore
└── manage.py
```

## How the components work

**Models (`models.py`)**
- `Vehicle` stores name, manufacturer, powertrain (`EV`, `HEV`, `ICE`), mass, drag coefficient, frontal area and battery capacity. Database-level validators keep values in physically sensible ranges.
- `SimulationRun` links to a vehicle (foreign key, cascade delete) and stores the scenario inputs, a `status` (`PENDING`, `COMPLETED`, `FAILED`), the JSON `result` and timestamps. Indexes on `powertrain`, `status` and `scenario` speed up filtering.

**Serializers (`serializers.py`)** turn models into JSON and enforce business rules beyond field ranges:
- EV and HEV vehicles must have a battery capacity; ICE vehicles must not.
- City scenarios cannot exceed 70 km/h.
- `status`, `result` and timestamps are read-only, so clients cannot fake a result.
- Editing a completed run resets it to `PENDING` and clears the stale result.

**Views (`views.py`)** use DRF `ModelViewSet`s, which provide list, create, retrieve, update, partial update and delete. They add query-parameter filters (checked against the allowed choices), search, ordering and pagination. A custom `@action` adds `POST /runs/{id}/execute/`.

**Simulator (`simulator.py`)** is a physics model with no Django dependency. It calculates aerodynamic drag (0.5·ρ·Cd·A·v²), rolling resistance (Crr·m·g), a drive-cycle factor and drivetrain efficiency by scenario, plus a temperature-dependent auxiliary (HVAC) load. It returns energy, Wh/km, and EV range or fuel use. Keeping it separate means it can be tested on its own or moved into a worker or an AWS Lambda function later.

**Error handling (`exceptions.py`)**: every error has the same shape. Unexpected exceptions are logged with a full traceback, and the client gets a generic message, so internal details never leak.

**Logging**: Django, the app and the request middleware all log to stdout in one format (`timestamp | level | logger | message`). Docker collects stdout, so `docker compose logs` shows everything, with log rotation set in Compose.

**Health check (`/api/v1/health/`)** runs `SELECT 1` against MySQL. It returns `200` when healthy and `503` otherwise. The Docker `HEALTHCHECK` uses it, and a load balancer could too.

## Quick start with Docker

Prerequisites: Docker Engine 24+ with the Compose plugin (`docker compose version`), and Git.

```bash
# 1. Clone
git clone https://github.com/<your-username>/vehicle-sim-api.git
cd vehicle-sim-api

# 2. Create your environment file and fill in real values
cp .env.example .env
python3 -c "import secrets; print(secrets.token_urlsafe(50))"   # paste into DJANGO_SECRET_KEY
nano .env                                                         # set the MySQL passwords

# 3. Build the image and start both containers in the background
docker compose up -d --build

# 4. Watch start-up (wait for "MySQL is up." and Gunicorn "Listening at")
docker compose logs -f web

# 5. Check health
curl http://localhost:8000/api/v1/health/
# {"status":"ok","database":"ok"}

# 6. Run the end-to-end smoke test
bash scripts/smoke_test.sh
```

Open `http://localhost:8000/api/v1/` in a browser to use DRF's browsable API.

Optional: create an admin user for `http://localhost:8000/admin/`:

```bash
docker compose exec web python manage.py createsuperuser
```

## Docker commands explained

| Command | What it does |
| --- | --- |
| `docker compose build` | Builds the `web` image from the `Dockerfile`: starts from `python:3.12-slim`, installs `requirements.txt` with pip, and copies in the code. |
| `docker compose up -d --build` | Builds if needed, creates the network and volume, starts `db`, waits until its healthcheck passes (`depends_on: condition: service_healthy`), then starts `web`. `-d` runs in the background. |
| `docker compose ps` | Lists the containers with their state and health (`healthy`, `starting`, `unhealthy`). |
| `docker compose logs -f web` | Follows the API logs: start-up, migrations, request logs, errors. |
| `docker compose exec web <cmd>` | Runs a command inside the running `web` container, e.g. `python manage.py createsuperuser` or `python manage.py showmigrations`. |
| `docker compose exec db mysql -u root -p` | Opens a MySQL shell inside the database container. |
| `docker compose run --rm -e DB_ENGINE=sqlite web python manage.py test` | Starts a throwaway `web` container and runs the test suite on SQLite. `--rm` deletes the container afterwards. |
| `docker compose restart web` | Restarts the API container, e.g. after changing `.env`. |
| `docker compose down` | Stops and removes the containers and network. **Data stays** in the `mysql_data` volume. |
| `docker compose down -v` | Also deletes the volume, wiping the database. Use with care. |
| `docker images` / `docker image prune` | Lists images / removes dangling ones to free disk space. |

Key Dockerfile choices:
- **No OS packages**: the MySQL driver (PyMySQL) is pure Python, so the image needs no compilers or `apt-get`. Builds are faster, smaller and don't depend on Debian mirrors.
- **Non-root user** (`app`): the process cannot modify system files even if compromised.
- **Layer caching**: `requirements.txt` is copied and installed before the source code, so code changes don't reinstall dependencies.
- **`entrypoint.sh`**: waits for MySQL, applies migrations, collects static files, then `exec`s Gunicorn so it receives shutdown signals correctly.
- **`.dockerignore`**: keeps `.env`, Git history and caches out of the image.

## Running tests

The suite has 10 simulator unit tests and about 20 API tests. The API tests cover CRUD, validation, filters, execution, cascade delete and the error format.

```bash
# Inside Docker (no local Python setup needed)
docker compose run --rm -e DB_ENGINE=sqlite web python manage.py test -v 2

# Simulator unit tests only - plain Python, no Django or database needed
python3 -m unittest simulations.tests.test_simulator -v
```

Check that the committed migrations match the models:

```bash
docker compose run --rm -e DB_ENGINE=sqlite web python manage.py makemigrations --check --dry-run
```

## Running without Docker

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# For a quick start without MySQL, add to .env:  DB_ENGINE=sqlite  and  DJANGO_DEBUG=true
python manage.py migrate
python manage.py runserver
```

## API documentation

Base URL: `http://<host>:<port>/api/v1/`. All requests and responses use JSON. List endpoints are paginated (`?page=2`, 10 items per page by default).

### Endpoints

| Method | Path | Description | Success |
| --- | --- | --- | --- |
| GET | `/health/` | Service and database health | 200 (503 if DB down) |
| GET | `/vehicles/` | List vehicles. Filters: `powertrain`, `search`, `ordering` | 200 |
| POST | `/vehicles/` | Create a vehicle | 201 |
| GET | `/vehicles/{id}/` | Retrieve a vehicle | 200 |
| PUT | `/vehicles/{id}/` | Replace a vehicle | 200 |
| PATCH | `/vehicles/{id}/` | Update some fields | 200 |
| DELETE | `/vehicles/{id}/` | Delete a vehicle and its runs | 204 |
| GET | `/runs/` | List runs. Filters: `status`, `scenario`, `vehicle`, `ordering` | 200 |
| POST | `/runs/` | Create a run (starts `PENDING`) | 201 |
| GET | `/runs/{id}/` | Retrieve a run | 200 |
| PUT / PATCH | `/runs/{id}/` | Update inputs (resets result to `PENDING`) | 200 |
| DELETE | `/runs/{id}/` | Delete a run | 204 |
| POST | `/runs/{id}/execute/` | Execute the simulation and store the result | 200 (422 if it fails) |

### Vehicle fields

| Field | Type | Rules |
| --- | --- | --- |
| `name` | string | Required, unique, 2-100 characters |
| `manufacturer` | string | Required |
| `powertrain` | `EV` / `HEV` / `ICE` | Required |
| `mass_kg` | integer | 500 - 40,000 |
| `drag_coefficient` | decimal | 0.1 - 1.5 |
| `frontal_area_m2` | decimal | 1.0 - 12.0 |
| `battery_capacity_kwh` | decimal or null | Required for EV/HEV, must be null for ICE |

### Simulation run fields

| Field | Type | Rules |
| --- | --- | --- |
| `vehicle` | integer | Existing vehicle id |
| `scenario` | `CITY` / `MIXED` / `HIGHWAY` | Required |
| `distance_km` | decimal | 0.1 - 5,000 |
| `target_speed_kmh` | decimal | 5 - 250; max 70 for `CITY` |
| `ambient_temp_c` | decimal | -40 - 60, default 21 |
| `status`, `result`, `error_message`, `completed_at` | read-only | Set by the server |

### Examples

Create a vehicle:

```bash
curl -X POST http://localhost:8000/api/v1/vehicles/ \
  -H "Content-Type: application/json" \
  -d '{"name":"Virtual EV Sedan","manufacturer":"Demo Motors","powertrain":"EV",
       "mass_kg":1800,"drag_coefficient":"0.23","frontal_area_m2":"2.2","battery_capacity_kwh":"75"}'
```

```json
{
  "id": 1,
  "name": "Virtual EV Sedan",
  "manufacturer": "Demo Motors",
  "powertrain": "EV",
  "mass_kg": 1800,
  "drag_coefficient": "0.230",
  "frontal_area_m2": "2.20",
  "battery_capacity_kwh": "75.00",
  "run_count": 0,
  "created_at": "2026-12-04T10:00:00Z",
  "updated_at": "2026-12-04T10:00:00Z"
}
```

Create and execute a simulation run:

```bash
curl -X POST http://localhost:8000/api/v1/runs/ \
  -H "Content-Type: application/json" \
  -d '{"vehicle":1,"scenario":"HIGHWAY","distance_km":"100","target_speed_kmh":"100","ambient_temp_c":"21"}'

curl -X POST http://localhost:8000/api/v1/runs/1/execute/
```

```json
{
  "id": 1,
  "vehicle": 1,
  "vehicle_name": "Virtual EV Sedan",
  "scenario": "HIGHWAY",
  "distance_km": "100.00",
  "target_speed_kmh": "100.0",
  "ambient_temp_c": "21.0",
  "status": "COMPLETED",
  "result": {
    "model_version": "1.0.0",
    "duration_min": 60.0,
    "drag_force_n": 234.26,
    "rolling_force_n": 176.58,
    "wheel_energy_kwh": 11.983,
    "aux_energy_kwh": 0.3,
    "total_energy_kwh": 13.917,
    "consumption_wh_per_km": 139.2,
    "estimated_range_km": 485.0,
    "battery_used_percent": 18.6
  },
  "error_message": "",
  "completed_at": "2026-12-04T10:01:00Z",
  "created_at": "2026-12-04T10:00:30Z",
  "updated_at": "2026-12-04T10:01:00Z"
}
```

The result values come from the simulator for these inputs. Timestamps will differ.

Filtering, search and ordering:

```bash
curl "http://localhost:8000/api/v1/vehicles/?powertrain=EV&search=demo&ordering=-mass_kg"
curl "http://localhost:8000/api/v1/runs/?status=COMPLETED&vehicle=1"
```

### Error format

Every error uses one envelope:

```json
{
  "error": {
    "status_code": 400,
    "code": "validation_error",
    "message": "Request validation failed.",
    "details": {
      "battery_capacity_kwh": ["This field is required for EV and HEV vehicles."]
    }
  }
}
```

| Status | When |
| --- | --- |
| 400 | Validation failed, or an invalid filter value |
| 404 | Resource not found |
| 405 | Method not allowed |
| 422 | Simulation executed but failed (see `error_message`) |
| 429 | Rate limit exceeded (default 100 requests/minute per IP) |
| 503 | Database unavailable |
| 500 | Unexpected error (details are logged, not returned) |

## Configuration

All settings come from environment variables, which Docker Compose loads from `.env`.

| Variable | Default | Purpose |
| --- | --- | --- |
| `DJANGO_SECRET_KEY` | none (required) | Cryptographic signing key |
| `DJANGO_DEBUG` | `false` | Never `true` in production |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1` | Hostnames/IPs the app will serve |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | empty | Origins allowed for admin/browsable-API forms |
| `DJANGO_LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR` |
| `DJANGO_SECURE_COOKIES` | `false` | Set `true` once served over HTTPS |
| `DB_ENGINE` | `mysql` | `mysql` or `sqlite` |
| `MYSQL_DATABASE` / `MYSQL_USER` / `MYSQL_PASSWORD` | none | Application database credentials |
| `MYSQL_ROOT_PASSWORD` | none | MySQL root password (db container only) |
| `APP_PORT` | `8000` | Host port for the API (`80` on EC2) |
| `API_PAGE_SIZE` | `10` | Items per page |
| `API_ANON_RATE` | `100/minute` | Rate limit per client IP |
| `RUN_MIGRATIONS` | `true` | Apply migrations on container start |

## Deploying to AWS EC2

These steps deploy the same Docker Compose stack to a single EC2 instance.

### 1. Launch the instance

In the AWS Console → EC2 → **Launch instance**:

- **AMI:** Ubuntu Server 24.04 LTS
- **Instance type:** `t3.small` (2 GB RAM) recommended. `t2.micro`/`t3.micro` (1 GB) is free-tier eligible but may need a swap file to run MySQL.
- **Key pair:** create or choose one, and download the `.pem` file
- **Storage:** 20 GB gp3
- **Security group** (inbound rules):

| Type | Port | Source | Why |
| --- | --- | --- | --- |
| SSH | 22 | My IP | Admin access, restricted to you |
| HTTP | 80 | 0.0.0.0/0 | Public API |

Do **not** open port 3306. MySQL stays on the private Docker network.

### 2. Connect and install Docker

```bash
chmod 400 my-key.pem
ssh -i my-key.pem ubuntu@<EC2_PUBLIC_IP>

git clone https://github.com/<your-username>/vehicle-sim-api.git
cd vehicle-sim-api
bash scripts/ec2_setup.sh
exit                                    # log out so the docker group applies
ssh -i my-key.pem ubuntu@<EC2_PUBLIC_IP>
cd vehicle-sim-api
```

(Optional on 1 GB instances) add a 2 GB swap file:

```bash
sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile
sudo mkswap /swapfile && sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
```

### 3. Configure and start

```bash
cp .env.example .env
nano .env
#   DJANGO_SECRET_KEY=<new random value>
#   DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1,<EC2_PUBLIC_IP>
#   DJANGO_CSRF_TRUSTED_ORIGINS=http://<EC2_PUBLIC_IP>
#   MYSQL_PASSWORD / MYSQL_ROOT_PASSWORD = strong unique values
#   APP_PORT=80

docker compose up -d --build
docker compose ps                       # both services should become "healthy"
```

### 4. Verify

```bash
curl http://<EC2_PUBLIC_IP>/api/v1/health/
BASE_URL=http://<EC2_PUBLIC_IP> bash scripts/smoke_test.sh     # run from your own machine
```

### 5. Update after new commits

```bash
cd ~/vehicle-sim-api
git pull
docker compose up -d --build            # rebuilds the image; migrations run on start
docker image prune -f
```

The `restart: unless-stopped` policy brings both containers back automatically after an instance reboot.

### Production hardening (next steps)

- Assign an **Elastic IP** so the address survives stop/start.
- Put **Nginx** or an **Application Load Balancer** in front, add a domain name and HTTPS (Let's Encrypt or ACM), then set `DJANGO_SECURE_COOKIES=true`.
- Move the database to **Amazon RDS for MySQL** and change only `DB_HOST` and the credentials.
- Push images to **Amazon ECR** and run them on **ECS**.
- Store secrets in **AWS Secrets Manager** or **SSM Parameter Store** instead of a `.env` file.
- Send container logs to **CloudWatch Logs** (`awslogs` logging driver).

## Security notes

- Secrets live only in `.env`, which is excluded by `.gitignore` and `.dockerignore`. Only `.env.example` with placeholders is committed.
- The app refuses to start with `DEBUG=false` and no `DJANGO_SECRET_KEY`.
- The container runs as a non-root user. MySQL is not exposed outside the Docker network.
- Input is validated at both the serializer and model levels. Server-set fields are read-only.
- Errors never return stack traces to clients. Anonymous requests are rate-limited.
- The API currently has no authentication, which is suitable for a demo. Before real use, add DRF token or JWT authentication (see Roadmap).

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| `web` keeps restarting, logs say "MySQL did not become available" | Check that the MySQL values in `.env` match, then `docker compose logs db`. On first start MySQL can take ~30 s to initialise. |
| `DisallowedHost` / HTTP 400 on EC2 | Add the public IP or domain to `DJANGO_ALLOWED_HOSTS`, then `docker compose up -d`. |
| Changed DB password but login fails | MySQL only reads the password on first start. Run `docker compose down -v` (wipes data) and start again. |
| `cryptography package is required for sha256_password or caching_sha2_password` | Rebuild so `cryptography` from `requirements.txt` is installed: `docker compose build --no-cache web`. |
| `pip install` fails inside the build with `SSL: record layer failure` | The network is dropping downloads made from inside Docker. Download the packages on the host instead, then rebuild; the Dockerfile installs from `wheels/` automatically: `python -m pip download -r requirements.txt -d wheels --only-binary=:all: --python-version 3.12 --implementation cp --abi cp312 --platform manylinux2014_x86_64 --platform manylinux_2_28_x86_64 --platform manylinux_2_34_x86_64` |
| Port 80/8000 already in use | Change `APP_PORT` in `.env`. |
| `permission denied` on `docker` | Log out and back in after `ec2_setup.sh`, or prefix with `sudo`. |

## Roadmap

- Token/JWT authentication and per-user simulation history
- Asynchronous execution with Celery + Redis for long-running simulations
- GitHub Actions CI: run tests, build the image, push to Amazon ECR
- Kubernetes manifests (Deployment, Service, ConfigMap, Secret)
- OpenAPI/Swagger documentation (drf-spectacular)
- Time-series drive cycles (e.g. WLTP) instead of constant-speed scenarios

## License

MIT
