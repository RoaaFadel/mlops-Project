# Cost Analysis: Telecom Customer Churn Prediction Service

**Billing policies checked:** 12 December 2026. Policies and prices change, so confirm them on the official pages before relying on this document.

This document describes repository commit `84a453d`. Setup and deployment steps are in the [Runbook](RUNBOOK.md), and system design is in the [architecture document](architecture.md).

No billing account, invoice or usage report was inspected. The repository configures **no paid cloud infrastructure**.

| Label | Meaning |
|---|---|
| **Fact** | Read from the repository |
| **Measured** | Observed in a local test, with stated limits |
| **Free** | No service charge under the stated conditions |
| **Assumption** | Needs team confirmation (section 9) |
| **Estimate** | Calculated from facts, measurements or assumptions. Not a bill |

## 1. Cost breakdown

### 1.1 Current project (local development and CI)

Amounts are direct service charges in USD per month. They assume the conditions in the third column and exclude hardware, electricity, internet and team time.

| Service | Purpose | Pricing assumption | Estimated monthly charge |
|---|---|---|---|
| Git repository on GitHub | Source and committed model | Public repository | 0 |
| GitHub Actions | Tests, promotion gate, build, scan | Public repository, standard `ubuntu-latest` runners | 0 |
| Actions cache | pip cache in the `test` job | Within the included cache allowance | 0 |
| GHCR | Published API images | Current free policy for the Container registry | 0 |
| FastAPI, Uvicorn, scikit-learn | Prediction API | Open source, run locally or inside the image | 0 |
| Docker | Image build and container run | Docker Engine, or a Docker Desktop use that needs no subscription | 0 |
| Trivy | Image vulnerability scan | Open source, runs on the Actions runner | 0 |
| MLflow | Experiment tracking and registry | Self-hosted on a team member's machine | 0 |
| Minikube and kubectl | Local Kubernetes | Open source, existing hardware | 0 |

### 1.2 Costs not applicable to the current project

| Cost | Why it does not apply |
|---|---|
| Cloud virtual machines and Kubernetes control plane | The cluster is local Minikube |
| Cloud load balancer, public IP, DNS, TLS certificate | The Service is a local `NodePort`, with no ingress |
| Outbound data transfer from hosting | The API is not hosted publicly by anything in the repository |
| Managed MLflow, database, artifact bucket | MLflow is self-hosted and local by default |
| Persistent cloud volumes | The manifests define none, and the model is inside the image |
| Managed monitoring, logging and alerting | None is configured |
| Hosted model or paid inference API | The model runs inside the FastAPI process |

### 1.3 Indirect local costs

These are real but were not measured, so no amount is given:

- Developer hardware, already owned (assumption).
- Electricity: `average watts x hours / 1000 x local price per kWh`.
- Internet data for dependencies, base images and image pushes.

## 2. Compute, memory, storage and image

### 2.1 Repository facts

| Setting | Value |
|---|---|
| Replicas | 2 |
| CPU per Pod (request / limit) | 250m / 500m |
| Memory per Pod (request / limit) | 256Mi / 512Mi |
| Base image | `python:3.12-slim`, multi-stage build, runtime stage applies package upgrades |
| Runtime dependencies | `requirements-serve.txt`, which excludes MLflow |
| Model file | 4,282,274 bytes (about 4.3 MB), copied into the image |
| Persistent volumes, autoscaling | None defined |

Derived Kubernetes totals:

| State | CPU request / limit | Memory request / limit |
|---|---|---|
| Normal (2 Pods) | 500m / 1000m | 512Mi / 1024Mi |
| Rolling update (up to 3 Pods with default settings) | 750m / 1500m | 768Mi / 1536Mi |

These totals cover application Pods only. Kubernetes system components and Minikube need additional capacity.

### 2.2 Measurements

Earlier measurements taken on Linux with Python 3.12.3, outside Docker:

| Measurement | Value | Limitation |
|---|---|---|
| API process memory after startup and one health request | About 181 MiB | Not measured under load or in a container |
| Virtual environment with serving dependencies | About 376 MB on disk | Earlier local measurement; not the Docker image size |

The Docker image was built and run locally. The image content size reported by Docker was 169 MB, while its disk usage was 722 MB. These are different measurements and should not be treated as interchangeable. The figures describe this local build, not a universal image size:

```bash
Run the following commands while the test container is running. If needed, start it using the Docker run command in README.md.

docker image ls telecom-churn-api
docker stats --no-stream telecom-churn-api-test
```

### 2.3 Implications

- The idle measurement is below the 256Mi request, but this does not show the limits are right under load.
- The base image and scientific libraries are expected to outweigh the 4.3 MB model in the image (assumption until measured).
- The second replica doubles reserved resources in exchange for tolerating the loss of one Pod. On a single-node Minikube cluster it does not protect against node failure.

## 3. MLflow tracking and model storage

**Repository facts**

- Each run of `train_mlflow.py` trains three candidates and logs a model for each.
- `MODEL_SELECTION.md` reports joblib sizes of 3.55 KB (Logistic Regression), 4178.41 KB (Random Forest) and 141.11 KB (Gradient Boosting).
- The selected model is registered and also exported to `models/`, which is committed to Git.
- The repository includes no MLflow database, artifact store, retention rule or backup.

**Measured (synthetic data)**

One training execution against a new local MLflow server, using 600 synthetic rows, produced about **9.9 MB** in `mlartifacts/` and a `mlflow.db` of about 1 MB. MLflow stored the models in `skops` format, which was much larger than the joblib sizes reported for the same run. Joblib sizes therefore understate MLflow storage.

**Estimate**

Assuming about 10 MB of artifacts per execution:

| Training executions | Approximate artifact storage |
|---|---|
| 10 | 100 MB |
| 100 | 1 GB |
| 1,000 | 10 GB |

The real dataset may give a different size. Measure `mlartifacts/` after a real training run and replace this figure. This is local disk space, so it has no service charge.

**Implications**

- Storage grows with every execution unless old runs are removed. In the measured run, the two tree ensembles accounted for almost all of it.
- Deleting a run in MLflow does not immediately free its storage. Permanent removal needs a separate cleanup step such as `mlflow gc`. Never remove the `champion` model or one needed for rollback.
- Every committed model version stays in Git history, even after the file is replaced.
- A shared MLflow server would add costs for a server, a database, artifact storage, backups and access control.

## 4. GitHub Actions and GHCR

### 4.1 What the workflow consumes

| Trigger or step | Resource use |
|---|---|
| Push or pull request to `main`, or manual run | Three jobs: `test`, `promotion-gate`, `build-scan-push` |
| pip cache in the `test` job | Actions cache storage |
| Image build and Trivy scan | Runner time and network. No Docker layer cache is configured |
| Push to `main` | Image pushed to GHCR with a `sha-` tag and `latest` |
| Workflow artifacts | None uploaded |

A newer run on the same ref cancels the older one, which avoids some wasted runner time.

### 4.2 Billing conditions

- [GitHub Actions billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions): standard GitHub-hosted runners are free in public repositories. Private repositories have plan-based allowances and are charged beyond them. Larger runners are always charged.
- [GitHub Packages billing](https://docs.github.com/en/billing/concepts/product-billing/github-packages): public packages are free, and Container registry storage and bandwidth are currently free. GitHub says it will give at least one month's notice of a change.

Actual billing depends on repository visibility, account plan, runner type, usage, budget settings and the policy in force at the time. Making the repository private would change the Actions position.

The repository configures no image retention policy, so `sha-` tags accumulate with each push to `main`. Whether images have been published, and the package's visibility, were not verified.

## 5. Minikube compared with hypothetical cloud Kubernetes

The left column describes the current configuration. The right column is **hypothetical**.

| Cost area | Minikube (current) | Cloud Kubernetes (hypothetical) |
|---|---|---|
| Control plane | Runs locally | May carry an hourly fee, depending on provider and tier |
| Worker capacity | Developer machine | Billed virtual machines or Pod resources |
| Availability | Single machine in a default setup | Extra nodes or zones raise cost |
| Exposure | `NodePort` | Load balancer or ingress, public IP, DNS and TLS |
| Registry | Image loaded locally | GHCR or a provider registry |
| Storage | Local disk | Node disks, artifact storage, backups |
| Network | Local | Outbound and cross-zone data transfer |
| Operations | Manual | Logging, monitoring and maintenance time |

The manifests are not cloud-ready as written. They use `telecom-churn-api:local` with `imagePullPolicy: Never`, and provide no TLS or API authentication.

## 6. Hypothetical cloud production estimate

**Nothing in this section is deployed.** It shows how a future estimate would be built.

### 6.1 Assumptions

| Assumption | Illustrative value |
|---|---|
| Hours per month | 730 |
| Replicas | 2, running continuously |
| Requests per month | 1 million |
| Average response including headers | 1 KB, rounded up |
| Environments | One |
| Region, provider, availability target | Not decided |

### 6.2 Breakdown

| Service | Purpose | Estimated quantity | Pricing assumption | Estimated monthly cost |
|---|---|---|---|---|
| Kubernetes control plane | Cluster management | 1 cluster, 730 h | Provider tier rate | Not estimated |
| Compute | API Pods | 365 vCPU-hours and 365 GiB-hours requested | Node or Pod rate | Not estimated |
| Node disks | OS and image storage | Depends on node choice | Per GB-month | Not estimated |
| Load balancer or ingress, public IP | External access | 1, 730 h | Hourly and usage rate | Not estimated |
| Outbound data | Prediction responses | About 1 GB | Per GB | Not estimated |
| Container registry | API images | Image size not yet measured | GHCR free policy or provider rate | Not estimated |
| MLflow server, database, artifacts | Shared tracking, if required | Depends on training frequency | Compute and storage rates | Not estimated |
| Logging, monitoring, backups | Operations | Not defined | Provider rates | Not estimated |

No amount is given because no provider, region or price list has been chosen.

The quantities come from `replicas x request x 730`: 2 x 0.25 vCPU and 2 x 0.25 GiB. They exclude rolling updates and system components. With node-based pricing you pay for whole nodes, including unused capacity.

### 6.3 Formula

```text
Monthly cost = sum of (quantity x dated unit price) for each row above
               + taxes - eligible credits
```

### 6.4 Steps before quoting a figure

1. Confirm provider, region, availability target and expected average and peak request rates.
2. Load test the container. The recorded p95 model latency of 29.18 ms times single in-process predictions, so it cannot be used as API throughput.
3. Set `replicas = max(2, ceil(peak requests per second / tested requests per second per Pod))`, then add headroom.
4. Choose nodes that fit those replicas, rolling updates and system components.
5. Take unit prices from the provider's official calculator and record the date.
6. Present low, expected and high scenarios.
7. After deployment, compare with real bills and set a budget alert.

## 7. Recommendations for this student project

1. **Stay on Minikube** for development and demonstration. Current requirements do not justify a paid cluster.
2. **Keep the repository public** only if the team and course rules allow it. This keeps standard runners free.
3. **Stop Minikube** (`minikube stop`) after use. For everyday development, run the API with `uvicorn` alone and keep the two-replica deployment for demonstrations.
4. **Keep MLflow local** and remove unneeded runs periodically, preserving the champion and a rollback version.
5. **Keep the serving image lean** by continuing to exclude MLflow and test tools. `prometheus-client` is listed but unused, so remove it unless monitoring is planned.
6. **Set a GHCR cleanup rule** that keeps the deployed image and a few earlier versions.
7. **Consider Docker layer caching** if CI build time becomes a problem, while still rebuilding regularly to receive security updates.
8. **Consider skipping CI for documentation-only changes**, taking care that required status checks still complete.
9. **Before any cloud trial**, check student credits and their expiry, set budget alerts, and delete all resources afterwards. Budget alerts do not necessarily stop spending.

## 8. What would change these figures

| Change | Effect |
|---|---|
| Repository made private | Actions use draws on the account plan's allowance and may be charged |
| Larger GitHub-hosted runner | Charged, even for public repositories |
| GHCR free policy ends | Image storage and transfer may be charged |
| Cloud deployment or shared MLflow server | Section 6 costs apply |

## 9. Assumptions needing team confirmation

| # | Question |
|---|---|
| 1 | Will the repository stay public? |
| 2 | Which account plan owns the repository, and is any usage budget set? |
| 3 | Has a GHCR image been published, and is the package public or private? |
| 4 | Does anyone use Docker Desktop, and do its terms allow free use for them? |
| 5 | Is MLflow run only on personal machines, or on a shared server? |
| 6 | Has anyone used cloud resources or credits that are not recorded in the repository? |
| 7 | Is cloud deployment in scope? If so, which provider, region and traffic level? |

---

## 10. Lab 6: Local LLM and agent cost analysis

### 10.1 Deployment facts

| Item | Value |
|---|---|
| Model | Qwen 2.5 3B |
| Model runtime | Ollama |
| API compatibility | OpenAI-compatible endpoint |
| Published image | `ghcr.io/roaafadel/mlops-project-llm:ef2ef98` |
| Runtime deployment | Local Docker container |
| CPU limit | 2 CPUs |
| Memory limit | 4 GiB |
| Host port | 8003 |
| Cloud deployment | Not performed |
| Paid inference API | Not used |

The GHCR image was built and published through GitHub Actions. It was then pulled and run locally with Docker resource limits. This is not evidence of a production cloud deployment.

### 10.2 Local benchmark measurements

The following measurements were collected on the local machine. The container was restricted to 2 CPUs and 4 GiB of memory.

| Concurrency | Median TTFT | Worst TTFT | Throughput |
|---|---:|---:|---:|
| 1 request | 0.41 seconds | 0.43 seconds | 4.7 tokens/second |
| 4 requests | 0.49 seconds | 0.67 seconds | 7.8 tokens/second |

TTFT means time to first token. These are local measurements, not cloud-provider performance guarantees.

### 10.3 Cost interpretation

| Cost item | Current status |
|---|---|
| LLM inference | No external API charge; inference ran locally |
| Docker compute | Uses existing local hardware |
| Model storage | Uses local disk |
| GHCR storage | Published image; package billing depends on account and package conditions |
| Cloud GPU or VM | Not deployed |
| Cloud inference cost per million tokens | Not applicable; no cloud inference provider was used |

A cloud cost per million tokens cannot be calculated from these local measurements. A future cloud deployment would require a selected provider, instance type, region, utilization level and current pricing.

### 10.4 Lab 6 quality and testing results

| Measurement | Result |
|---|---:|
| Automated LLM unit tests | 21 passed |
| Golden evaluation questions | 20 |
| Exact-match evaluation | 95% |
| Required evaluation threshold | 70% |
| Arabic exact match | 100% |
| English exact match | 93.75% |

The evaluation used the local golden dataset and exact-match scoring with the judge disabled. One English question about the one-year contract discount returned the wrong discount value. The overall evaluation still exceeded the configured threshold.

MLflow recorded the evaluation run and the agent tracing experiment locally.
