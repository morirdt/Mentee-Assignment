# Plan

How we take `hello_world.py` from a commit to a running, versioned service in AWS. The brief has a 2-hour budget, so we choose the simplest option that is still good practice and write down what we gave up.

Status, decisions and verification evidence are tracked in `PROGRESS.md`, a local working file that is not published.

## Working rules

1. **AWS changes need explicit approval.** Before anything creates, edits or deletes a cloud resource, Mori sees the exact change (for Terraform, the `plan` output) and approves it. Approval covers that change only. Read-only AWS calls start only after Mori approves the preflight in section 0.
2. **The pipeline is an AWS change too.** Once it is live, a merge to `main` deploys. Mori approves enabling it, and every push to `main` after that.
3. **Verify before moving on.** A section starts only when the previous one meets its definition of done. Verification must not modify the project: tests, read-only CLI/API calls, `curl`, `terraform plan`.
4. **No secrets in the repo.** It will be public. `INSTRUCTIONS.md` contains the console password and a phone number, so it is never committed.

## Architecture

```text
push to main
    |
    v
GitHub Actions:  test -> next version -> build -> smoke test + scan -> git tag -> push -> deploy -> check live version
                                                                                  |        |
                                                               OIDC, no stored keys        |
                                                                                  v        v
AWS (eu-west-2):                                                                 ECR ---> ECS Fargate service
                                                                                             ^
users ---------------------------- HTTP ---------------------------> load balancer (ALB) ----+
```

Terraform creates the AWS resources. The pipeline only publishes images and deploys them.

## Tradeoffs

Prices are for London, from the AWS price list on 2026-12-30. Everything together costs about $0.056/hour, or $1.34/day, at demo traffic.

| Choice | Why | What we give up | With more time or budget |
|---|---|---|---|
| **GitHub Actions**, not CodePipeline | The code is already on GitHub, it is free for public repos, and there is less to set up | The pipeline lives outside AWS | Same choice |
| **ECS Fargate**, not Lambda, EKS or EC2 | Runs a normal container with no servers to patch, and has rolling deploys and rollback built in | Costs money while idle (about $0.015/hour for the smallest task); Lambda would be close to free | Same choice, with autoscaling |
| **Own ALB**, not ECS Express Mode | Every part is visible in Terraform and easy to explain | More to configure, and about $0.036/hour with its two public IPs; Express Mode would also give us HTTPS | Compare Express Mode properly |
| **HTTP only** | HTTPS on our own ALB needs a domain and certificate, which we don't have | No encryption in transit; acceptable only because the response is public and holds no user data | Domain, ACM certificate, redirect to HTTPS |
| **Default VPC, public subnets** | No NAT gateway (it bills by the hour plus traffic) and no network to build | Tasks have public IPs, though their security group accepts traffic only from the ALB | Private subnets with NAT or VPC endpoints |
| **One task** | Half the compute cost; deploys still start the new task before stopping the old one | A crash means a short outage | Two or more tasks across zones |
| **One environment** | Fits the time budget | No staging step before live | Staging, then promote the same image |
| **Local Terraform state** | One person, short-lived project | No locking or sharing, and losing the file means importing resources by hand | S3 backend with locking |
| **Scan blocks only fixable vulnerabilities**, on a Debian slim base | Blocking on issues nobody has fixed yet would stop every release without making it safer | The image carries known, unfixed issues in system packages the app doesn't use | A smaller base such as distroless, plus alerts when a fix appears |
| **Small version script**, not semantic-release | Every change must release; standard tools skip some commit types by default | We own and test about 20 lines | Reconsider once changelogs matter |

---

## 0. Preflight

Find out what the playground allows before designing around it. This is the biggest risk to the schedule: the account restricts IAM and may be shared with other candidates.

**Tasks**

- [x] Add `INSTRUCTIONS.md`, Terraform state and `*.tfvars` to `.gitignore`
- [x] Mori approves read-only AWS calls using the `mentee` CLI profile (the default profile points at a different Region)
- [x] Confirm the identity, account and Region (`eu-west-2`)
- [x] Check whether a default VPC with public subnets in two zones exists
- [x] Check whether the GitHub OIDC provider exists; an account can have only one, so reuse it if present
- [x] Check whether the ECS and load balancer service-linked roles exist
- [x] Read the `candidate-exam-boundary` policy to see what our roles can do
- [x] Look for name clashes with existing resources

**If blocked:** if we can neither find nor create an OIDC provider, use CodeBuild with a GitHub connection. Long-lived AWS keys in GitHub secrets are the last resort, and need Mori's approval.

**Done when:** every check has an answer in `PROGRESS.md`, any design change is recorded, and `git check-ignore INSTRUCTIONS.md` confirms the file is ignored.

## 1. The service

A small FastAPI app served by uvicorn, with one process per container; ECS scales by adding containers. Everything it needs, including its tests and `Dockerfile`, is in `service/`. `GET /` returns a greeting and the version, and `GET /health` is for the load balancer. The version comes from the `APP_VERSION` environment variable, set when the image is built, and falls back to `0.0.0-dev` locally.

**Tasks**

- [x] Write `hello_world.py` and pinned dependencies
- [x] Write tests for both endpoints and the version fallback
- [x] Write the `Dockerfile`: slim Python base pinned by digest, dependencies installed before the code is copied, non-root user, uvicorn as the main process
- [x] Put the version in the image as `APP_VERSION` and as the `org.opencontainers.image.version` label
- [x] Add `.dockerignore`
- [x] Scan the full git history for secrets, then make the repo public (it is private today; Mori approves first)

**Done when:**

- Tests pass
- A container built with `APP_VERSION=1.2.3` returns `1.2.3` and shows the same value in `docker inspect`
- The container runs as non-root and stops cleanly on `docker stop`
- Trivy reports no fixable high or critical vulnerabilities
- The repo opens without logging in, and contains no secrets

## 2. Ship it

A push to `main` that touches `service/` or the release workflow publishes a new image. Documentation changes do not. Pull requests run the tests and build without any AWS access.

**Versioning.** Git tags are the source of truth. The script reads the commits since the last tag:

| Commits since last tag | Bump |
|---|---|
| Any with `!` after the type, or `BREAKING CHANGE:` | Major |
| Otherwise, any `feat:` | Minor |
| Anything else | Patch |

The first release is `0.1.0`. The image tag, the label, `APP_VERSION` and the git tag (`v0.1.0`) all carry the same version. ECR tags are immutable, so a version can never point at different contents later.

**Tasks**

- [x] Write the version script with tests for each bump, the first release, and a re-run on an already tagged commit
- [x] Terraform: ECR repository with immutable tags, scan on push, and a lifecycle rule that keeps recent images for rollback
- [x] Terraform: role `exam-github-deploy` with the `candidate-exam-boundary` boundary, limited to this repo's `main` branch and this ECR repository; check the repo's actual OIDC subject format before writing the trust policy
- [x] Mori reviews the `terraform plan` output and approves the apply
- [x] Write the workflow: third-party actions pinned to commit SHAs, minimal permissions, Docker layer cache, one release at a time
- [x] Make re-runs safe: reuse the tag if the commit already has one, and skip the push if the image already exists
- [x] Configure Dependabot for the base image, Python packages and actions
- [x] Mori approves the first push that publishes an image

**Done when:**

- A code push produces a new image in ECR with no manual step
- The git tag, ECR tag, image label and the version reported by the pulled image all match
- A documentation-only push publishes nothing
- Re-running a finished release succeeds without creating a new version
- GitHub holds no AWS keys

## 3. Run it

The pipeline registers a new ECS task definition with the new image and updates the service. We add ECS after the first image exists, so the service never starts with nothing to run.

After a failed deploy, ECS can roll back and report the service as stable on the **old** version. The pipeline therefore checks the live version itself rather than trusting "stable".

**Tasks**

- [x] Terraform: cluster, task definition, service, log group with short retention, ALB, target group and security groups
- [x] Terraform: role `exam-ecs-execution` with the permissions boundary; no task role, because the app never calls AWS
- [x] Extend `exam-github-deploy` to update this service only, and to pass only the execution role
- [x] Tell Terraform to ignore the service's task definition, so it doesn't undo pipeline deploys
- [x] Mori reviews the `terraform plan` output with an updated cost estimate and approves the apply
- [x] Add the deploy job, ending with a check that the public URL returns the version just released

**Done when:**

- The ALB URL returns the latest version, matching the image in the running ECS task
- A visible code change goes live from a push alone, and the URL keeps responding during the deploy
- The app cannot be reached by going around the ALB
- `terraform plan` shows no changes

## 4. Stretch

We do both, because each is a small addition to what already exists.

**Tasks**

- [x] **Failed builds stop the release:** the tag, push and deploy steps run only after the tests, container smoke test and Trivy scan pass
- [x] **Automatic rollback:** turn on the ECS deployment circuit breaker
- [x] **Manual rollback:** add a workflow that takes an existing version and deploys that image without rebuilding it
- [x] Mori approves the rollback demonstration, since it changes the live service

**Done when:**

- A deliberately failing test on a branch fails the checks, and the workflow's job dependencies show nothing can publish after a failure
- Rolling back makes the URL return the previous version, and rolling forward restores the latest
- Asking for a version that doesn't exist fails without touching the live service

## 5. Be ready to explain

The answers are in [README.md](README.md#design-questions), based on what we built. These were the starting positions:

| Topic | Starting answer |
|---|---|
| **Architecture** | The diagram and tradeoffs above |
| **Faster builds** | Already in: dependency layer before code, layer cache, small build context. Next: run independent jobs in parallel, use a prebuilt base image |
| **Base image fix, no code change** | It gets a **patch** bump. The base is pinned by digest, so Dependabot opens a pull request with the new digest; merging it triggers a normal release. The version identifies the whole image, not just the Python code, and immutable tags rule out reusing the old number |
| **Exposing the service** | Public through the ALB for the demo; the tasks accept traffic only from the ALB. In production: HTTPS and a WAF if it is public, or an internal ALB behind VPN or single sign-on if it is for staff |
| **The hard parts** | Taken from the challenges log in `PROGRESS.md` |
| **Before real traffic** | HTTPS, staging, two or more tasks with autoscaling, alarms, private subnets, blue/green or canary deploys, signed images, required reviews on `main` |
| **Infrastructure as code** | Terraform creates everything except what the playground provides. Next: remote state, plans on pull requests |

**Tasks**

- [x] Write `README.md`: what it is, architecture, how to run it locally, release, check the live version and roll back
- [x] Answer all seven topics, updating the table above wherever the build turned out differently
- [ ] Mori reads the answers and can defend each without notes

**Done when:** every topic has an answer that matches the final code, and every README command has been run as written.

## 6. Wrap-up

**Tasks**

- [x] Re-check every definition of done against the live system
- [x] Final secrets scan of the public repo
- [x] Mori decides whether to keep the resources for the review or remove them
- [ ] When the review is over and Mori approves: disable the pipeline, run `terraform destroy`, and confirm nothing billable is left

**Done when:** `PROGRESS.md` shows every section verified, and the keep-or-remove decision is recorded.

---

## If time runs short

Cut from the top, and record each cut in `PROGRESS.md`:

1. Manual rollback workflow (roll back with the AWS CLI instead)
2. Dependabot setup (explain it instead)
3. ALB (use the task's public IP, which changes on every deploy)

Never cut: tests blocking the release, OIDC instead of stored keys, the permissions boundary, the live version check, or keeping secrets out of the repo.
