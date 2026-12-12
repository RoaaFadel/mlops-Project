# Runbook: Telecom Customer Churn API

Operating instructions for first-time setup, deployment and recovery. System design is described in [architecture.md](architecture.md), and costs in [COST.md](COST.md).

## How to read the status labels

| Label | Meaning |
|---|---|
| ✅ **Verified** | The relevant operation was successfully tested locally on CachyOS Linux. Some commands were run using fish and `minikube kubectl --`; not every command in this runbook has been tested verbatim |
| 📄 **In repository** | Appears in the CI workflow, Dockerfile or project documents, but was **not run** for this runbook |
| ⚠️ **Needs validation** | Operational command that was **not run** |

A label applies to the step or code block that follows it. Docker build and container health/prediction were tested locally. Minikube deployment, image loading, Service requests and Pod replacement were also tested. Commands and container names in this runbook may differ from those used during verification; untested procedures remain marked for validation.

Run all commands from the repository root, in bash unless stated otherwise.

## Contents

1. Prerequisites
2. Virtual environment
3. Dependencies
4. Run the API
5. Health check
6. Valid prediction
7. Invalid input
8. Automated tests
9. Promotion gate
10. MLflow training
11. Docker build and run
12. Docker health and logs
13. Minikube deployment
14. Kubernetes status and logs
15. Updating the deployed image
16. Rollback and recovery
17. Troubleshooting
18. Cleanup

## 1. Prerequisites

| Software | Needed for | Check |
|---|---|---|
| Git | Getting the code | `git --version` |
| Python **3.12** with `venv` and `pip` | API, tests, training | `python3.12 --version` |
| curl | API checks | `curl --version` |
| Docker | Sections 11 to 15 | `docker info` |
| Minikube and kubectl | Sections 13 to 16 | `minikube version`, `kubectl version --client` |

CI and the Docker image use Python 3.12. The default `python3` on your system may be a different version, so call `python3.12` explicitly when creating the environment.

✅ Get the code:

```bash
git clone https://github.com/RoaaFadel/mlops-Project.git
cd mlops-Project
```

The committed `models/model.joblib` is enough to serve predictions. The training dataset is not in the repository.

## 2. Virtual environment

1. ✅ Create it with Python 3.12:

   ```bash
   python3.12 -m venv .venv
   ```

2. ✅ Activate it (bash or zsh):

   ```bash
   source .venv/bin/activate
   ```

   ⚠️ In the fish shell, use `source .venv/bin/activate.fish` instead.

3. ✅ Confirm the version shows 3.12:

   ```bash
   python --version
   ```

**If `python3.12` is not installed** ✅, [uv](https://docs.astral.sh/uv/) can create the environment (uv must be installed first). This was tested on a machine that already had Python 3.12, so the automatic Python download was not tested.

```bash
uv venv --python 3.12
source .venv/bin/activate
uv pip install -r requirements-dev.txt
```

## 3. Dependencies

| File | Contents | Use for |
|---|---|---|
| `requirements-serve.txt` | Runtime packages | Running the API only, Docker image |
| `requirements.txt` | Runtime packages and MLflow | Training |
| `requirements-dev.txt` | `requirements.txt`, pytest and httpx | Recommended for development |

✅ With the environment active:

```bash
pip install -r requirements-dev.txt
```

## 4. Run the API

1. ✅ Start the service:

   ```bash
   uvicorn src.app.main:app --host 127.0.0.1 --port 8000
   ```

2. Keep this terminal open and use a second one for requests.
3. Open `http://localhost:8000/docs` for interactive API documentation.
4. Press `Ctrl+C` to stop.

Use `--host 0.0.0.0` only if other machines must reach the service. The API has no authentication.

The model path defaults to `models/model.joblib` and can be changed with the `MODEL_PATH` environment variable. The service starts even if the model cannot be loaded, and then returns `503`.

## 5. Health check

✅

```bash
curl -i http://localhost:8000/health
```

| Result | Meaning |
|---|---|
| `200` and `{"status":"ok","model_loaded":true}` | Ready |
| `503` | Model not loaded (see section 17) |
| Connection refused | Service not running or wrong port |

## 6. Valid prediction

✅

```bash
curl -X POST http://localhost:8000/predict \
  -H "Content-Type: application/json" \
  -d '{"tenure_months": 24, "monthly_charges": 75.5, "support_calls": 2, "contract": "one-year", "internet_service": "fiber"}'
```

```json
{"prediction":"No","churn_probability":0.4745042619914659}
```

✅ A second example that predicts churn:

```bash
curl -X POST http://localhost:8000/predict \
  -H "Content-Type: application/json" \
  -d '{"tenure_months": 2, "monthly_charges": 99.0, "support_calls": 6, "contract": "month-to-month", "internet_service": "fiber"}'
```

```json
{"prediction":"Yes","churn_probability":0.9445424756016831}
```

These values belong to the committed model. A different model gives different probabilities.

| Field | Allowed values |
|---|---|
| `tenure_months`, `monthly_charges`, `support_calls` | Finite number, 0 or more |
| `contract` | `month-to-month`, `one-year`, `two-year` |
| `internet_service` | `fiber`, `dsl`, `none` |

All five fields are required. Numeric checking is lenient: `"24"`, `true` and a fractional `support_calls` are accepted, so clients should send proper numbers.

## 7. Invalid input

✅ Missing fields:

```bash
curl -i -X POST http://localhost:8000/predict \
  -H "Content-Type: application/json" \
  -d '{"tenure_months": 24}'
```

✅ Unknown category:

```bash
curl -i -X POST http://localhost:8000/predict \
  -H "Content-Type: application/json" \
  -d '{"tenure_months": 24, "monthly_charges": 75.5, "support_calls": 2, "contract": "monthly", "internet_service": "fiber"}'
```

All of the following return `422` (✅ verified):

| Case | Example change to a valid request |
|---|---|
| Missing field | Remove `contract` |
| Unknown category | `"contract": "monthly"` |
| Negative number | `"tenure_months": -1` |
| Extra field | Add `"customer_id": "C-1"` |
| Malformed JSON | Send an unfinished body |

The `detail` list in the response names the field and the reason.

## 8. Automated tests

✅

```bash
python -m pytest -v
```

Expected: 15 passed, with deprecation warnings. Use `python -m pytest` so the `src` package is found.

The tests use a fake model. They do not validate `model.joblib` or the training code.

## 9. Promotion gate

✅

```bash
python scripts/check_promotion.py models/metadata.json
```

Expected: a line starting with `GATE PASSED` and exit code 0.

The gate requires both `models/model.joblib` and the metadata file, the keys `auc`, `f1`, `promotion_status` and `run_id`, status `PROMOTED`, and AUC of at least 0.70. It does not contact MLflow or check that the metadata belongs to the model file.

## 10. MLflow training

Training is manual. CI never trains a model. The procedure below was ✅ verified using **synthetic data** in a throwaway clone. It was not run on the project dataset.

**Warning:** training overwrites both files in `models/`.

1. Obtain the dataset from the team and save it as `data/raw/telecom_churn.csv`, or set `DATA_FILE`. It needs the five fields in section 6 and a `churn` column containing `Yes` or `No`.

2. ✅ In one terminal, activate the environment and start a local MLflow server:

   ```bash
   mlflow server --host 127.0.0.1 --port 5000
   ```

   It creates `mlflow.db` and `mlartifacts/`, which Git ignores.

3. ✅ In a second terminal, activate the environment and train. `GIT_SHA` records the current commit:

   ```bash
   GIT_SHA=$(git rev-parse HEAD) python -m src.train.train_mlflow
   ```

   For a server at another address, set `MLFLOW_TRACKING_URI`.

4. ✅ Check the result:

   ```bash
   python scripts/check_promotion.py models/metadata.json
   python -m pytest -v
   ```

5. Restart the API and send the requests in section 6. The tests alone do not check the new model.

6. To keep the model, commit both files in `models/` through a pull request. To discard it, ✅ run:

   ```bash
   git restore models/
   ```

A new MLflow server numbers registry versions from 1, so the new `registry_version` can be lower than the committed value of 3. Use one shared server if version numbers must be continuous.

Do **not** use `python -m src.train.train` for a release. It trains only Logistic Regression and writes metadata without `promotion_status`, so the gate fails.

## 11. Docker build and run

1. ⚠️ Check that Docker is running:

   ```bash
   docker info
   ```

2. 📄 Build the image:

   ```bash
   docker build -t telecom-churn-api:local .
   ```

3. Stop any local `uvicorn` process, which would occupy port 8000.

4. ⚠️ Run the container:

   ```bash
   docker run -d --name telecom-churn-api-test -p 8000:8000 telecom-churn-api:local
   ```

5. Repeat the requests in sections 5 and 6.

## 12. Docker health and logs

1. ⚠️ Check status. The health check runs every 30 seconds, so `starting` is normal at first:

   ```bash
   docker ps --filter name=telecom-churn-api-test
   docker inspect --format '{{.State.Health.Status}}' telecom-churn-api-test
   ```

2. ⚠️ Read logs:

   ```bash
   docker logs --tail 100 telecom-churn-api-test
   ```

3. 📄 Confirm the process is not root (expected user ID: 10001):

   ```bash
   docker exec telecom-churn-api-test id -u
   ```

4. ⚠️ Remove the container before running it again:

   ```bash
   docker rm -f telecom-churn-api-test
   ```

## 13. Minikube deployment

Deployment is manual. There is no automated Kubernetes deployment or GitOps configuration, and the image that CI publishes to GHCR is not used by these manifests.

`k8s/deployment.yaml` uses `telecom-churn-api:local` with `imagePullPolicy: Never`, so the image **must be loaded into Minikube**.

1. ⚠️ Start the cluster:

   ```bash
   minikube start --driver=docker
   ```

2. ⚠️ Confirm that kubectl points to Minikube. The expected output is `minikube`:

   ```bash
   kubectl config current-context
   ```

3. 📄 Build the image:

   ```bash
   docker build -t telecom-churn-api:local .
   ```

4. ⚠️ Load it into Minikube and confirm it is listed:

   ```bash
   minikube image load telecom-churn-api:local
   minikube image ls
   ```

5. ⚠️ Apply the manifests and wait for the rollout:

   ```bash
   minikube kubectl -- apply -f k8s/
   minikube kubectl -- rollout status deployment/telecom-churn-api --timeout=180s
   ```

6. ⚠️ Get the service URL:

   ```bash
   minikube service telecom-churn-api-svc --url
   ```

   With the Docker driver on some systems, this command must stay open.

7. ⚠️ Replace `http://localhost:8000` in sections 5 and 6 with that URL. Alternatively, forward the port and keep the URL unchanged:

   ```bash
   minikube kubectl -- port-forward service/telecom-churn-api-svc 8000:8000
   ```

## 14. Kubernetes status and logs

⚠️ Status:

```bash
minikube kubectl -- get deployment telecom-churn-api
minikube kubectl -- get pods -l app=telecom-churn-api -o wide
minikube kubectl -- get service telecom-churn-api-svc
```

Expected: two Pods, `Running` and `1/1` ready.

⚠️ Logs and diagnosis:

```bash
minikube kubectl -- logs -l app=telecom-churn-api --tail=100 --prefix
minikube kubectl -- describe pod -l app=telecom-churn-api
minikube kubectl -- get events --sort-by=.lastTimestamp
```

⚠️ For a restarting Pod, copy its name from `minikube kubectl -- get pods`, replace `POD_NAME`, and read the previous container's log:

```bash
minikube kubectl -- logs POD_NAME --previous
```

⚠️ Check which model is running:

```bash
minikube kubectl -- exec deployment/telecom-churn-api -- cat /app/models/metadata.json
```

## 15. Updating the deployed image

Use a new tag for every release so that the previous image stays available. Replace `v2` with an unused tag.

1. Run the tests and the gate (sections 8 and 9).
2. ⚠️ Build, load and deploy:

   ```bash
   docker build -t telecom-churn-api:v2 .
   minikube image load telecom-churn-api:v2
   minikube kubectl -- set image deployment/telecom-churn-api telecom-churn-api=telecom-churn-api:v2
   minikube kubectl -- rollout status deployment/telecom-churn-api --timeout=180s
   ```

3. Check health, a prediction and the running model (section 14).

`k8s/deployment.yaml` still says `:local`. Running `minikube kubectl -- apply -f k8s/` again switches the Deployment back to that tag.

## 16. Rollback and recovery

### 16.1 Roll back a release

1. ⚠️ View the revisions:

   ```bash
   minikube kubectl -- rollout history deployment/telecom-churn-api
   ```

2. ⚠️ Return to the previous revision:

   ```bash
   minikube kubectl -- rollout undo deployment/telecom-churn-api
   minikube kubectl -- rollout status deployment/telecom-churn-api
   ```

This needs at least two revisions. It restores an earlier model only if that revision used a **different image tag** that is still on the node.

### 16.2 Replace or restart Pods

📄 `MEMBER4_KUBERNETES.md` reports that a deleted Pod was replaced automatically. This was successfully reproduced during local Minikube testing. The Deployment returned to 2/2 ready replicas.

```bash
minikube kubectl -- delete pod POD_NAME
```

⚠️ Restart all Pods (this does not fix a bad image or model):

```bash
minikube kubectl -- rollout restart deployment/telecom-churn-api
minikube kubectl -- rollout status deployment/telecom-churn-api
```

### 16.3 Restore model files

✅ To discard uncommitted changes to the model:

```bash
git restore models/
```

To restore from an earlier commit:

1. ✅ List commits that changed the model:

   ```bash
   git log --full-history --oneline -- models/
   ```

2. ✅ Restore both files **together**, replacing `GOOD_COMMIT`, then run the gate:

   ```bash
   git checkout GOOD_COMMIT -- models/
   python scripts/check_promotion.py models/metadata.json
   ```

3. Start the API and test a prediction. Commit through a pull request and deploy with a new tag (section 15).

**Choose the commit carefully.** Commit `5e564af` contains an earlier model whose `run_id` is the placeholder `local-pr`. It passes the gate but cannot be traced to an MLflow run. Commit `fb5a6e5` introduced the current Random Forest model. Restoring files does not move the MLflow `champion` alias.

### 16.4 After any recovery

Check `/health`, send a sample prediction, and record what failed, what was done, and the image tag and model now running.

## 17. Troubleshooting

"Reproduced" means the error itself was triggered during preparation.

| Symptom | Likely cause | Action |
|---|---|---|
| `python3.12: command not found` | Python 3.12 not installed | Install it or use uv (section 2) |
| Dependency installation fails | Wrong Python version | Delete `.venv` and recreate it with 3.12 |
| `address already in use` (reproduced) | Port 8000 occupied | Stop the other process or use `--port 8001` |
| `No module named 'src'` | Wrong directory or plain `pytest` | Go to the repository root and use `python -m pytest` |
| `/health` returns `503` (reproduced) | Model not loaded | Read the log traceback, then check `MODEL_PATH` and installed versions |
| `/predict` returns `422` (reproduced) | Invalid request | Read `detail` and compare with section 6 |
| `/predict` returns `500` | Model error | Read the logs and restore a known good model |
| `GATE FAILED ... is missing` (reproduced) | Model or metadata absent | `git restore models/` |
| Other `GATE FAILED` message | Missing key, wrong status or low AUC | Retrain or restore. Do not edit metadata by hand |
| Training: connection refused on port 5000 (reproduced) | No MLflow server | Start one (section 10) |
| Training: CSV not found | Dataset not committed | Get it from the team or set `DATA_FILE` |
| Docker: cannot connect to the daemon | Docker not running | On systemd Linux: `sudo systemctl start docker` |
| Docker: permission denied on the socket | User lacks Docker access | Follow Docker's Linux post-installation steps |
| Docker: container name already in use | Old container exists | `docker rm -f telecom-churn-api-test` |
| Pod `ErrImageNeverPull` | Image not in Minikube | Repeat steps 3 and 4 of section 13 |
| Pods not ready and restarting | `/health` failing | Check Pod logs for a model load error |
| Pod `Pending` | Not enough cluster resources | Describe the Pod and give Minikube more CPU or memory |
| Pod `OOMKilled` | Above the 512Mi limit | Investigate memory use before raising the limit |
| Old model served after rebuild | Running Pods use the old image | Deploy with a new tag (section 15) |
| CI fails at Trivy | Fixable HIGH or CRITICAL vulnerability | Update the package or base image and retest |
| No image in GHCR | Pull request or manual run | Images are pushed only for push events on `main` |

## 18. Cleanup

1. Stop `uvicorn`, `mlflow server` and port forwarding with `Ctrl+C`.
2. ⚠️ Remove the Kubernetes resources and stop Minikube:

   ```bash
   minikube kubectl -- delete -f k8s/
   minikube stop
   ```

3. ⚠️ Remove the container and local image (add any release tags you built):

   ```bash
   docker rm -f telecom-churn-api-test
   docker rmi telecom-churn-api:local
   ```

4. ⚠️ Leave the virtual environment and delete it:

   ```bash
   deactivate
   rm -rf .venv
   ```

5. ⚠️ Optional and **irreversible**: delete local MLflow history. This removes all runs and registry entries stored there.

   ```bash
   rm -rf mlflow.db mlartifacts mlruns
   ```

6. ⚠️ Optional: `minikube delete` removes the whole cluster, including other projects in it.

## Not covered by this project

The repository implements no monitoring, alerting, automated deployment, automated rollback or MLflow backup.
