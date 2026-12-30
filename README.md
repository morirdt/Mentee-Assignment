# Ship it: from `hello_world.py` to the cloud

A small FastAPI service that reports its own version. Every code change pushed to `main` is tested, versioned, built, scanned, published to AWS and deployed, with no manual step.

**Live:** <http://hello-world-776677402.eu-west-2.elb.amazonaws.com>

## How it works

```mermaid
flowchart LR
    dev[Push to main] --> build
    subgraph gha[GitHub Actions]
        build[Build job<br/>test, version, build,<br/>smoke test, scan] --> publish[Publish job<br/>git tag, push image] --> deploy[Deploy job<br/>update service,<br/>check live version]
    end
    subgraph aws[AWS eu-west-2]
        ecr[ECR<br/>images] --> ecs[ECS Fargate<br/>service]
        alb[Load balancer] --> ecs
        ecs --> logs[CloudWatch Logs]
    end
    publish --> ecr
    deploy --> ecs
    user[Users] -->|HTTP| alb
```

| Path | What it is |
|---|---|
| `service/` | The app, its tests and its `Dockerfile` |
| `scripts/next_version.py` | Decides the next version from the commit messages |
| `.github/workflows/release.yml` | Test, build, publish, then call the deploy |
| `.github/workflows/deploy.yml` | Deploy one version; also used to roll back |
| `infra/` | Terraform for all the AWS resources |
| `PLAN.md` | The approach, tradeoffs and costs |

## Use it

Run it locally:

```bash
docker build --build-arg APP_VERSION=0.0.1 -t hello-world service
docker run --rm -d --name hello-world -p 18080:8080 hello-world
curl http://localhost:18080
docker stop hello-world
```

Run the tests (needs [uv](https://docs.astral.sh/uv/)):

```bash
cd service
uv run --no-project --python 3.14 --with-requirements requirements-dev.txt python -m pytest . ../scripts
```

**Release:** push a change in `service/` to `main`. The commit message decides the version:

| Commit message | Bump |
|---|---|
| `feat!: ...`, or a body line starting `BREAKING CHANGE:` | Major |
| `feat: ...` | Minor |
| Anything else | Patch |

See which version is live:

```bash
curl http://hello-world-776677402.eu-west-2.elb.amazonaws.com
```

See which version is inside any image, without running it:

```bash
docker inspect -f '{{index .Config.Labels "org.opencontainers.image.version"}}' hello-world
```

Roll back by deploying an older version. It must still be in ECR, which keeps the last 20 images:

```bash
gh workflow run deploy.yml -f version=0.1.0
```

The next push to `main` rolls forward again, so fix or revert the bad change first.

## Design questions

### Architecture

- **GitHub Actions** runs the pipeline because the code is already on GitHub and it needs the least setup.
- **ECR** stores the images. Tags are immutable, so a version always means the same contents.
- **ECS Fargate** runs the container with no servers to patch, and gives us rolling deploys. Lambda would be cheaper when idle, and Kubernetes would be far more than one service needs.
- **A load balancer** gives a stable address and sends traffic only to healthy containers.
- **OIDC** connects GitHub to AWS. GitHub gets temporary credentials for one role, usable only from this repo's `main` branch, so there are no AWS keys to leak.

The image that gets published is the exact file that was tested and scanned, not a rebuild.

### Faster builds

Already in place: dependencies are installed in their own layer before the code is copied, layers are cached between runs, and only two files enter the build context. The version is set last, so a new version number doesn't invalidate the cache.

A full release takes about 4 minutes, and most of that is ECS replacing the container. Next I would run tests in parallel with the image build, and tune the health check and connection draining times.

### Versioning a base image fix

It gets a new **patch** version. The version identifies the whole image, not just the Python code, and immutable tags rule out reusing the old number.

The `Dockerfile` pins the base image by digest. Dependabot checks daily and opens a pull request when the image changes. Merging it is an ordinary commit without a `feat:` prefix, so the pipeline releases a patch. The fix goes through the same tests and scan as any other change, and git shows exactly when it shipped.

### Exposing the service

Users reach it through the load balancer. The container accepts traffic only from the load balancer; a direct request to its own IP address times out.

It is open to everyone over HTTP, which is acceptable only because it returns a greeting and a version. A real public service needs a domain, HTTPS and a web application firewall. An internal one should use a private load balancer behind a VPN or single sign-on.

### The hard parts

- **Trusting GitHub from AWS.** This repo's tokens use GitHub's newer identity format, which includes numeric IDs. The trust policy in most tutorials would have been rejected. We checked what the repo really sends before writing the policy.
- **"Stable" does not mean "deployed".** After an automatic rollback, ECS also reports the service as stable, but on the old version. The pipeline therefore asks the live URL for its version and fails if it is not the one just released.
- **A scan finding for a package we never installed.** `setuptools` was bundled inside `pip`. The running service doesn't need `pip`, so the build removes it.
- **Occasional 502 errors waiting to happen.** uvicorn closed idle connections after 5 seconds, but the load balancer reuses them for up to 60. We reproduced the dropped connection locally and raised uvicorn's limit to 65 seconds.

### Before real traffic

- **Security:** HTTPS, a firewall, private subnets, required reviews on `main`, signed images, and API docs turned off or restricted.
- **Reliability:** two or more containers across zones, autoscaling, and alarms on errors and latency.
- **Releases:** a staging environment that promotes the same image, then blue/green or canary deploys so a bad version reaches few users.
- **Testing:** integration tests against staging, and a load test.

### Infrastructure as code

Terraform in `infra/` creates every AWS resource except those the account already had: the network, the GitHub identity provider and the permissions boundary. Terraform owns the infrastructure and the pipeline owns the running version, so neither undoes the other.

State is a local file, which is fine for one person. A team needs shared state with locking, and a Terraform plan on every pull request.

## Known limits

These are deliberate, to fit a two-hour budget. [PLAN.md](PLAN.md#tradeoffs) has the full list with costs.

- One container and one environment, over HTTP only.
- The scan blocks only vulnerabilities that have a fix. The Debian base image has some high and critical findings with no fix yet.
- Rolling back by hand is tested. ECS's automatic rollback is turned on but has not been tested with a broken release.
