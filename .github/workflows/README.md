# GitHub Actions Workflows

This directory contains the automation workflows for the EcoChainDPP project.

## Purpose

GitHub Actions is used to automate validation, build, and deployment tasks for the repository. The workflow definitions here are executed automatically on code changes and can also be triggered manually.

## Current workflow

### `ci_cd.yml`

The repository currently includes a workflow named `CI`.

#### Trigger events
- Push to `main`
- Pull request targeting `main`
- Manual execution from the GitHub Actions tab

#### What it does
The workflow runs on a self-hosted runner and performs these steps:

1. Checks out the repository code.
2. Prints a simple startup message.
3. Sets up Python 3.10.
4. Installs dependencies from `requirements.txt` if available.
5. Runs tests using `pytest` if test files are present.
6. Builds a Docker image if a `Dockerfile` exists.
7. Imports the generated image into K3s if applicable.
8. Pulls the latest code and applies Kubernetes manifests from `k8s/`.

## Notes

- The automation is designed for a self-hosted environment.
- Several steps are conditional and skip gracefully when files such as `requirements.txt`, test files, or a `Dockerfile` are not present.
- This workflow is intended to support CI/CD and deployment checks for the EcoChainDPP project.

## Related folders

- `k8s/` — Kubernetes manifests
- `Dockerfile` — container definition (if present)
- project source files — application code and configuration
