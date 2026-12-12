# Member 4 - Kubernetes and Minikube

## 1. Overview
Deployed the Telecom Customer Churn API on a local Kubernetes cluster using Minikube and Docker.

## 2. Kubernetes Deployment
- Deployment name: telecom-churn-api
- Replicas: 2
- Container image: telecom-churn-api:local
- Image pull policy: Never
- Container port: 8000
- Model path: /app/models/model.joblib

## 3. Kubernetes Service
- Service name: telecom-churn-api-svc
- Service type: NodePort
- Service port: 8000
- Target port: 8000
- Protocol: TCP

## 4. Health Probes
Readiness and liveness probes are configured to use:
- HTTP path: /health
- Port: 8000

The health endpoint returned:
{"status":"ok","model_loaded":true}

## 5. Resource Management
Container resource requests:
- CPU: 250m
- Memory: 256Mi

Container resource limits:
- CPU: 500m
- Memory: 512Mi

## 6. Recovery Testing
Recovery was tested by deliberately deleting one running application Pod.

Command:
kubectl delete pod telecom-churn-api-cb4fd694b-d2mcf

Result:
- Kubernetes automatically created a replacement Pod.
- The replacement Pod reached Running and Ready status.
- The second Pod continued running.
- The deployment returned successfully rolled out.

Final Pod status:
- 2 Pods Running
- 2 Pods Ready
- 0 restarts reported in the final Pod listing

## 7. API Verification
Swagger UI was accessed through the Minikube service URL.

The POST /predict endpoint returned HTTP 200.

Example prediction:
- Prediction: Yes
- Churn probability: 0.6856705511750125

## 8. Conclusion
The Kubernetes deployment, service, health probes, resource configuration, and recovery test were successfully implemented and verified locally using Minikube.
