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

The project uses the AI4I 2020 Predictive Maintenance Dataset. The raw dataset
is stored in `data/raw/ai4i2020.csv` and the original ZIP is retained as
`data/raw/ai4i_dataset.zip`. The dataset contains machine operating data and
failure labels. PredictGuard uses only the six model features listed below;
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