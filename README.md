# Self-Healing Kubernetes Cluster Demo

This project is a minimal reliability demo for a video search workload. It shows:

- Liveness, readiness, and startup probes
- Horizontal Pod Autoscaling based on CPU
- Chaos testing with Chaos Mesh pod termination
- A simple HTTP app that can generate CPU load on demand

## Project Layout

- `main.py`: Flask app with health and load endpoints
- `Dockerfile`: container image definition
- `k8s/`: Kubernetes manifests

## App Endpoints

- `GET /`: basic service state
- `GET /health/live`: liveness probe endpoint
- `GET /health/ready`: readiness probe endpoint
- `POST /load`: starts CPU load to trigger HPA

Example load request:

```bash
curl -X POST http://localhost:8080/load \
  -H "Content-Type: application/json" \
  -d "{\"seconds\": 60, \"workers\": 2}"
```

## Run Locally

```bash
python -m venv .venv
. .venv/Scripts/activate
pip install -r requirements.txt
python main.py
```

## Build the Image

For `minikube`:

```bash
minikube image build -t reliability-demo:latest .
```

For `kind`:

```bash
docker build -t reliability-demo:latest .
kind load docker-image reliability-demo:latest
```

## Deploy to Kubernetes

Apply the base manifests:

```bash
kubectl apply -k k8s/
kubectl get pods -n video-search
kubectl get hpa -n video-search
```

Expose the service locally:

```bash
kubectl port-forward -n video-search svc/reliability-demo 8080:80
```

## Validate Self-Healing

Check probes:

```bash
kubectl describe pod -n video-search -l app=reliability-demo
```

Force a liveness failure in one pod and watch Kubernetes replace it:

```bash
kubectl exec -n video-search deploy/reliability-demo -- sh -c "touch /tmp/fail-liveness"
kubectl get pods -n video-search -w
```

Remove the failure file if you are attached to a surviving container:

```bash
kubectl exec -n video-search deploy/reliability-demo -- sh -c "rm -f /tmp/fail-liveness /tmp/fail-readiness"
```

Test readiness without killing the pod:

```bash
kubectl exec -n video-search deploy/reliability-demo -- sh -c "touch /tmp/fail-readiness"
kubectl get endpoints -n video-search reliability-demo -w
```

## Trigger Autoscaling

The HPA needs Metrics Server.

```bash
kubectl top pods -n video-search
curl -X POST http://localhost:8080/load \
  -H "Content-Type: application/json" \
  -d "{\"seconds\": 120, \"workers\": 4}"
kubectl get hpa -n video-search -w
kubectl get pods -n video-search -w
```

## Chaos Engineering

Install Chaos Mesh in the cluster first, then apply the experiment:

```bash
kubectl apply -f k8s/chaos-pod-kill.yaml
kubectl describe podchaos -n video-search reliability-demo-pod-kill
kubectl get pods -n video-search -w
```

The `PodChaos` resource kills one matching pod for 30 seconds. The Deployment controller recreates it, and readiness ensures only healthy pods receive traffic.

## Demo Talking Points

- `startupProbe` prevents premature restarts during application boot
- `readinessProbe` removes unhealthy pods from service endpoints before users see errors
- `livenessProbe` restarts stuck pods automatically
- HPA scales replica count horizontally under CPU pressure
- Chaos Mesh validates that recovery behavior works under intentional failure
