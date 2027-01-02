# PredictGuard

PredictGuard is an academic predictive-maintenance backend that classifies an
industrial machine as operating normally or as experiencing a failure. The API
uses a trained Random Forest pipeline and does not retrain or alter the model.

## Objectives

- Provide a reproducible inference service for AI4I 2020 predictive-maintenance
  data.
- Keep preprocessing inside the trained pipeline.
- Apply the saved binary decision threshold consistently.
- Expose a documented FastAPI interface suitable for a future frontend.
- Demonstrate modular backend and MLOps artifact-loading practices.
- Persist predictions and SHAP explanations in MySQL.
- Provide paginated prediction history and aggregate database statistics.

## Dataset

The project uses the [UCI AI4I 2020 Predictive Maintenance Dataset](https://archive.ics.uci.edu/dataset/601/ai4i+2020+predictive+maint).
The CSV file used by the project is stored at `data/raw/ai4i2020.csv`; an
original ZIP is not present in this repository. The dataset contains machine
operating data and failure labels. PredictGuard uses only the six model features listed below;
failure-mode columns and identifiers are not used for inference.

## Binary classification

The model predicts two classes:

- `0`: Normal operation.
- `1`: Machine failure detected.

The trained pipeline calls `predict_proba()` and returns the probability of
class `1`. The saved threshold is `0.3`:

- Probability `>= 0.3`: Failure detected (`1`).
- Probability `< 0.3`: Normal operation (`0`).

The model artifact and threshold artifact must be loaded and used together.

## SHAP explainability

PredictGuard uses SHAP (SHapley Additive exPlanations) to explain each
prediction locally. A local explanation describes why the trained model
assigned a particular failure probability to one machine input. It does not
demonstrate physical causality.

The backend initializes one `shap.TreeExplainer` for the trained Random Forest
and reuses it across requests. The existing `ColumnTransformer` transforms the
input before SHAP evaluates the Random Forest. SHAP explains the probability of
class `1` (`Machine failure = 1`), and the explanation uses the same probability
scale as `failure_probability`.

The OneHotEncoder produces `Type_H`, `Type_L`, and `Type_M` transformed columns.
Their contributions are summed and presented as one original feature named
`Type`. The five numerical features retain their original names.

Each feature contribution has:

- `feature`: original feature name.
- `value`: value supplied by the caller.
- `shap_value`: local contribution.
- `impact`: `increases_failure`, `decreases_failure`, or `low_impact`.

A positive SHAP value increases the failure score, while a negative value
decreases it. Values close to zero have low impact. Features are sorted by the
absolute contribution, from largest to smallest.

The response includes `base_value`, `explained_value`, and the feature list.
For a successful explanation:

```text
base_value + sum(shap_value) ~= explained_value
```

The explained value is checked against the model's class-1 probability. If SHAP
cannot initialize or compute an explanation, the API still returns the valid
prediction and an explicit `explanation.available = false` fallback.

## MySQL persistence

PredictGuard stores every prediction in MySQL through SQLAlchemy ORM.
The database schema contains two related tables:

- `predictions`: machine inputs, prediction result, probability, threshold,
  message, timestamp, and explanation availability/base/explained values.
- `feature_contributions`: one row per original feature contribution. It uses
  an integer auto-increment contribution ID, `prediction_id` as a foreign key
  to `predictions` with cascade deletion, and a unique
  `(prediction_id, feature)` constraint.

Each prediction has a UUID primary key. Each feature contribution has an
integer auto-increment primary key. A unique constraint prevents duplicate
features for the same prediction, and a position column preserves the original
SHAP ordering. Numeric and categorical input values are stored separately as
`value_float` and `value_text`; no complex Python objects are serialized into
the database.

The database is initialized from ORM metadata when FastAPI starts. SQLAlchemy
sessions are transaction-scoped and closed after each request. Database errors
are returned as a generic HTTP 503 response and are never exposed with SQL
details or credentials.

## Model architecture

The final model is a Random Forest Classifier. It was trained without
`class_weight="balanced"`. The preprocessing pipeline is a `ColumnTransformer`
that:

- passes the five numerical features through without scaling;
- applies `OneHotEncoder` to the categorical `Type` feature.

The numerical features are not standardized because Random Forests do not require
feature scaling. The API sends the exact six feature names and order to the
trained pipeline; it does not manually encode or scale values.

## Input features

| Feature | Type | Description |
| --- | --- | --- |
| `Type` | Category | Product quality type: `L`, `M`, or `H`. |
| `Air temperature [K]` | Numerical | Air temperature in Kelvin. |
| `Process temperature [K]` | Numerical | Process temperature in Kelvin. |
| `Rotational speed [rpm]` | Numerical | Rotational speed in revolutions per minute. |
| `Torque [Nm]` | Numerical | Torque in Newton meters. |
| `Tool wear [min]` | Numerical | Tool wear in minutes. |

The API rejects missing fields, unknown `Type` values, non-finite values, and
physically invalid non-positive values for the temperature, speed, and torque
features. Tool wear must be non-negative.

## Project structure

```text
PredictGuard/
├── data/
│   ├── raw/
│   └── processed/
├── notebooks/
│   └── PredictGuard_Model.ipynb
├── artifacts/
│   ├── predictguard_model.pkl
│   └── predictguard_threshold.pkl
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── config.py
│   │   ├── database/
│   │   │   ├── base.py
│   │   │   └── connection.py
│   │   ├── models/
│   │   │   └── prediction.py
│   │   ├── repositories/
│   │   │   └── prediction_repository.py
│   │   ├── schemas/
│   │   ├── services/
│   │   └── utils/
│   └── requirements.txt
├── frontend/
├── tests/
│   ├── test_model.py
│   ├── test_api.py
│   ├── test_database.py
│   └── conftest.py
├── .env.example
├── .gitignore
├── README.md
└── requirements.txt
```

## Installation

Run these commands from PowerShell. The artifact paths are resolved relative to
the project root, so the API does not depend on the shell's current directory.

```powershell
Set-Location C:\Users\LENOVO\Documents\predictguard
py -3.10 -m venv .venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

The pinned scikit-learn version is required because the trained model artifact
was serialized with scikit-learn 1.6.1.

SHAP 0.46.0 is pinned for compatibility with Python 3.10, NumPy 1.26.4, and
scikit-learn 1.6.1.

SQLAlchemy 2.0.34 and `PyMySQL` 1.1.1 provide MySQL connectivity.
Pydantic Settings loads `DATABASE_URL` from the environment or `.env`.

## Configure MySQL

Install MySQL 8.x locally, then create a database. Open a MySQL shell:

```powershell
mysql -u root -p
```

Create the database and an application user:

```powershell
CREATE DATABASE predictguard CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'predictguard_user'@'localhost' IDENTIFIED BY 'change_me';
GRANT ALL PRIVILEGES ON predictguard.* TO 'predictguard_user'@'localhost';
FLUSH PRIVILEGES;
```

Create the local environment file:

```powershell
Set-Location C:\Users\LENOVO\Documents\predictguard
Copy-Item .env.example .env
```

Edit `.env` and replace the example credentials:

```text
DATABASE_URL=mysql+pymysql://predictguard_user:change_me@localhost:3306/predictguard
```

Never commit `.env`. The repository ignores it. For tests, PredictGuard uses an
isolated in-memory SQLite database and does not connect to development or
production MySQL.

FastAPI creates the ORM tables automatically when it starts. To initialize
tables explicitly:

```powershell
python -c "from backend.app.database.connection import create_database_tables; create_database_tables()"
```

## Run the API

```powershell
Set-Location C:\Users\LENOVO\Documents\predictguard
.\.venv\Scripts\Activate.ps1
python -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

Swagger UI is available at:

`http://127.0.0.1:8000/docs`

The OpenAPI document is available at:

`http://127.0.0.1:8000/openapi.json`

## History endpoints

- `GET /predictions?skip=0&limit=100`: newest predictions first.
- `GET /predictions/{prediction_id}`: complete persisted prediction and SHAP
  explanation.
- `GET /predictions/stats`: total, normal, failure, and failure-rate statistics.

Pagination values are validated: `skip >= 0`, `limit` between 1 and 1000.
Unknown UUIDs return HTTP 404. Database failures return a generic HTTP 503.

Example request:

```json
{
  "Type": "L",
  "Air temperature [K]": 298.1,
  "Process temperature [K]": 308.6,
  "Rotational speed [rpm]": 1551,
  "Torque [Nm]": 42.8,
  "Tool wear [min]": 0
}
```

Example response with SHAP:

```json
{
  "prediction": 1,
  "prediction_label": "Failure detected",
  "failure_probability": 0.9,
  "threshold": 0.3,
  "message": "Failure detected: the failure probability meets or exceeds the configured threshold.",
  "prediction_id": "91d848b4-7f35-4df8-a260-e46cb6583718",
  "explanation": {
    "available": true,
    "base_value": 0.0338515625,
    "explained_value": 0.9,
    "features": [
      {
        "feature": "Rotational speed [rpm]",
        "value": 2861.0,
        "shap_value": 0.47410251537447895,
        "impact": "increases_failure"
      }
    ]
  }
}
```

The values above are illustrative and are calculated from the trained model for
each request. The API response contains all six original features.

The `prediction_id` is generated by the database persistence layer and is
returned by `POST /predict`.

## Run tests

```powershell
Set-Location C:\Users\LENOVO\Documents\predictguard
.\.venv\Scripts\Activate.ps1
python -m pytest tests -v
```

The tests load the existing model and threshold artifacts. They do not train or
modify the model.

## Reproducible training and model version

The exploratory notebook remains under `notebooks/`. For a repeatable training
run from the repository root, use Python 3.10 and the backend dependencies:

```powershell
python -m ml.train
```

This command reads `data/raw/ai4i2020.csv` and saves a new, versioned model,
threshold, and `metadata.json` under `artifacts/versions/`. The manifest records
the dataset and artifact SHA-256 digests, split seed, parameters, library
versions, and train/validation/test metrics. It leaves the active files at the
root of `artifacts/` unchanged. A new model must be reviewed before it is
promoted to the files used by the API.

The current recipe retains the documented 0.3 threshold and Random Forest
parameters. The reproducibility run on 30 December 2026 reproduced the archived
test metrics (accuracy 0.978, precision 0.667, recall 0.706, F1 0.686; confusion
matrix `[[1908, 24], [20, 48]]`). Its train-fit F1 is nearly 1.0, so the large
train/test gap needs investigation before changing or promoting the model.
These metrics describe this split and are not a guarantee of production
performance.

The `/health` response includes `model_version`, the SHA-256 digest of the
loaded model artifact. The frontend displays its first 12 characters so a
running service can be matched to a build or deployment record.

## Container ports and delivery workflow

The backend listens on port 8000. The unprivileged frontend container listens
on port 8080; Compose publishes it on host port 3000 and Kubernetes exposes
Service port 80 to target port 8080. Nginx proxies API paths to `backend:8000`.

The main GitHub Actions workflow runs backend/ML tests and coverage, frontend
tests/lint/build, Terraform formatting/validation, SonarCloud Quality Gate, and
a temporary Docker Compose integration smoke test. Publishing to Docker Hub
occurs on a push to `main` after those jobs pass, using both `latest` and the
commit SHA. The K3s deployment job is intentionally gated by the repository
variable `PREDICTGUARD_DEPLOY_ENABLED=true`, the `KUBE_CONFIG` Actions secret,
and the `production` GitHub Environment. Configure required reviewers on that
environment before enabling the variable. The deployment job updates the
workload images to the immutable commit SHA, checks rollouts, and runs HTTPS
smoke tests; failed rollout/smoke checks trigger a Kubernetes rollout undo.
The current workstation kubeconfig points to loopback and cannot be used by a
GitHub-hosted runner as-is. `KUBE_CONFIG` must identify a runner-reachable K3s
API, or deployment must use an appropriately secured self-hosted runner.

Terraform uses `kubeconfig_path` as an optional input instead of a machine
specific path. For local commands, either rely on the default kubeconfig or
pass a path explicitly:

```powershell
terraform -chdir=terraform plan -var "kubeconfig_path=C:/path/to/kubeconfig"
```

Terraform owns Kubernetes workload configuration but ignores image changes,
which are managed by the CD job. Terraform state is still local and ignored by
Git; the CI workflow therefore runs format, initialization without a backend,
and validation, but does not run a remote plan or apply. A shared state backend
must be chosen and configured before Terraform is used by multiple operators or
automation.

## Deployment verification status

On 1 January 2027, the backend suite passed with 41 tests, the frontend suite
passed with 7 tests, frontend lint/build passed, and Terraform
`fmt -check`, `init -backend=false`, and `validate` passed. The existing Docker
Compose stack was left running; its database was not stopped or reset.

The merged commit `dae5b5f1a962ffaa93d0a458568f8df712c5d403` passed the five CI
checks and its immutable backend/frontend tags were deployed manually to K3s
Azure after backup verification. The public HTTPS health and prediction checks
passed, including an invalid request returning 422 and one valid SHAP-enabled
prediction whose record was read back from MariaDB. GitHub's `main` branch
protection rule could not be inspected because authenticated GitHub CLI access
was unavailable; this report does not claim that the five checks are required
by the branch rule.

K3s Azure is accessed with the explicit kubeconfig
`C:\Users\LENOVO\.kube\config-azure`. The default `kubectl` context is
`docker-desktop`, a separate cluster. Prometheus, kube-state-metrics, and
Grafana are installed in namespace `monitoring`; see [Monitoring on K3s](#monitoring-on-k3s).

For a lightweight, on-demand comparison of persisted input distributions with
the AI4I baseline, run `python -m ml.monitor_inputs --limit 1000`. This report
is descriptive: it does not set an alert threshold or claim that model quality
has changed.

## Monitoring on K3s

The monitoring stack is installed in a separate namespace and does not expose
Grafana or Prometheus through the public Ingress. Prometheus scrapes its own
health, kube-state-metrics (limited to the `predictguard` namespace), and
container CPU/memory from the K3s cAdvisor endpoint. Its ServiceAccount can
read the proxy endpoint for node `vm-predictguard` only. Grafana is available
as a read-only viewer through a localhost port-forward; it has no public
Ingress. Prometheus uses a seven-day retention window on ephemeral Pod storage,
so its time series are lost if that Pod is replaced.

Start an SSH tunnel in one PowerShell window:

```powershell
ssh -N -L 127.0.0.1:16443:127.0.0.1:6443 azureuser@9.205.94.233
```

Then verify the Azure context and install/update the manifests from the
repository root:

```powershell
$kubeconfig = 'C:\Users\LENOVO\.kube\config-azure'
kubectl --kubeconfig $kubeconfig config current-context
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\monitoring\apply.ps1
kubectl --kubeconfig $kubeconfig get pods -n monitoring
kubectl --kubeconfig $kubeconfig top pods -n monitoring
```

Open Grafana locally in a second window:

```powershell
kubectl --kubeconfig 'C:\Users\LENOVO\.kube\config-azure' port-forward `
  --address 127.0.0.1 service/grafana 13000:3000 -n monitoring
```

Visit `http://127.0.0.1:13000/d/predictguard-overview/predictguard-kubernetes-overview`.
To inspect Prometheus targets, run:

```powershell
kubectl --kubeconfig 'C:\Users\LENOVO\.kube\config-azure' port-forward `
  --address 127.0.0.1 service/prometheus 19090:9090 -n monitoring
```

Then open `http://127.0.0.1:19090/targets`.

The exported dashboard is [`monitoring/predictguard-dashboard.json`](monitoring/predictguard-dashboard.json).
The current API does not expose a Prometheus `/metrics` endpoint, so the
dashboard reports real Kubernetes workload, readiness, restart, CPU, memory,
replica, and scrape-target metrics. It does not claim API request counts or
latency. A FastAPI instrumentation dependency would require a separately tested
and published application image before those API metrics could be collected.

## Immutable deployment and rollback

The validated deployment tags are:

```text
bouchrator/predictguard-backend:dae5b5f1a962ffaa93d0a458568f8df712c5d403
bouchrator/predictguard-frontend:dae5b5f1a962ffaa93d0a458568f8df712c5d403
```

The frontend image listens on `8080`; Kubernetes Service port `80` targets
`8080`. Apply the backend and frontend manifests individually, wait for each
rollout, and verify `/health` before proceeding. Never use `latest` for a
deployment.

```powershell
$kubeconfig = 'C:\Users\LENOVO\.kube\config-azure'
kubectl --kubeconfig $kubeconfig apply -f .\k8s\backend-deployment.yaml
kubectl --kubeconfig $kubeconfig rollout status deployment/backend -n predictguard
kubectl --kubeconfig $kubeconfig apply -f .\k8s\frontend-deployment.yaml
kubectl --kubeconfig $kubeconfig apply -f .\k8s\frontend-service.yaml
kubectl --kubeconfig $kubeconfig rollout status deployment/frontend -n predictguard
kubectl --kubeconfig $kubeconfig get pods -n predictguard -o wide
```

To roll back, undo the backend/frontend Deployment revisions. The previous
frontend image listened on port `80`, so restore the Service target port after
the frontend rollback:

```powershell
kubectl --kubeconfig $kubeconfig rollout undo deployment/backend -n predictguard
kubectl --kubeconfig $kubeconfig rollout undo deployment/frontend -n predictguard
kubectl --kubeconfig $kubeconfig rollout status deployment/frontend -n predictguard
kubectl --kubeconfig $kubeconfig patch service frontend -n predictguard --type=json `
  -p '[{"op":"replace","path":"/spec/ports/0/targetPort","value":80}]'
```

## Terraform commands

These commands validate or plan only. Review the plan before any infrastructure
change; this project report does not authorize `apply` or `destroy`.

```powershell
terraform -chdir=terraform fmt -check -recursive
terraform -chdir=terraform init -backend=false -lockfile=readonly
terraform -chdir=terraform validate
terraform -chdir=terraform plan -var "kubeconfig_path=C:/Users/LENOVO/.kube/config-azure"
terraform -chdir=terraform destroy -var "kubeconfig_path=C:/Users/LENOVO/.kube/config-azure"
```

The editable report is [`rapport/RAPPORT_FINAL.docx`](rapport/RAPPORT_FINAL.docx),
the PDF is [`rapport/RAPPORT_FINAL.pdf`](rapport/RAPPORT_FINAL.pdf), and the
Markdown source is [`rapport/RAPPORT_FINAL.md`](rapport/RAPPORT_FINAL.md).
The screen captures are indexed in [`rapport/INVENTAIRE_CAPTURES.md`](rapport/INVENTAIRE_CAPTURES.md).
