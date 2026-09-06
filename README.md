# API gateway

Forwards movie requests to inventory and publishes billing orders to RabbitMQ.

## Setup

Use Python 3.12. Run these commands from this repository:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
```

To run the application, copy `.env.example` to `.env`, configure and start its dependencies as described in the example, then run `.venv/bin/python server.py`.

## Tests

Unit tests need no running databases or network services:

```bash
.venv/bin/python -m pytest -q
```

Unit coverage: Inventory request/response forwarding, unavailable inventory, invalid billing input, successful publishing, and broker failures.

Integration coverage: Real HTTP forwarding to inventory and message delivery to RabbitMQ.

Build and health-check the service while starting its disposable test dependency:

```bash
docker compose  -f compose.test.yaml up -d --build --wait --wait-timeout 120
.venv/bin/python -m pytest -q -m integration
```

For a standalone checkout or GitLab job, supply equivalent running dependencies using these test-only variables:

| Variable                 | Local test default |
| ------------------------ | ------------------ |
| `TEST_RABBITMQ_HOST`     | `127.0.0.1`        |
| `TEST_RABBITMQ_PORT`     | `15673`            |
| `TEST_RABBITMQ_USER`     | `test_user`        |
| `TEST_RABBITMQ_PASSWORD` | `test_password`    |

The forwarding integration test starts a small HTTP server inside pytest, so it does not depend on another repository. RabbitMQ tests use a unique queue per test and delete it afterward. Unavailable dependencies fail the integration tests rather than silently skipping them.

Tests disable dotenv loading and set application configuration before imports. They do not read your `.env`. In GitLab, set the RabbitMQ test variables to the service alias and internal port `5672`.

To run both groups and produce a JUnit report for GitLab:

```bash
.venv/bin/python -m pytest -q -m "unit or integration" --junitxml=junit.xml
```

Separate CI jobs can use `-m unit` and `-m integration`, each with `--junitxml=junit.xml`. The report is ignored by Git; publish it through the future pipeline's `artifacts:reports:junit` setting.

When finished:

```bash
docker compose  -f compose.test.yaml down -v
```

The test database and broker storage are temporary. Run pytest separately in each service repository because each application uses the Python package name `app`.
