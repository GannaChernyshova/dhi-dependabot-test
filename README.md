# dhi-dependabot-test

A small Python app built three ways, to compare Docker Hardened Images (DHI) with Docker Official Images (DOI).

## Before you start

- **DHI** are minimal, low-CVE images maintained by Docker. Each comes in two variants:
  - **`-dev`**: has a shell and a package manager (`apk`). Use it to build.
  - **runtime**: no shell or package manager. Use it to run.
- **Mirror**: your org's copy of DHI images on Docker Hub, here `demonstrationorg/dhi-python-ann`.
- **Customization**: DHI builds a copy of an image with extra packages, published as a new tag in the mirror.
- **Tools**: Docker Desktop, which includes `docker scout` and the DHI CLI as `docker dhi`. Locally, run
  `docker dhi ...`. CI installs the standalone [`dhictl`](https://github.com/docker-hardened-images/dhictl/releases)
  binary instead. Both take the same subcommands and flags.

```bash
docker login    # Docker Hub account with DHI access
```

```
app/                               Python app (server.py, requirements.txt)
doi/Dockerfile                     DOI build
dhi/Dockerfile                     DHI build
customization/Dockerfile           DHI build on the customized image
customization/customization.yaml   DHI customization definition
```

Each Dockerfile has a `build` stage, which installs `requirements.txt` into a venv, and a `runtime` stage, which runs `server.py` on
port 3000. The server reports which base image it runs on. Build from the repo root.


## 1. Dependabot

`.github/dependabot.yml` checks `dhi/` and `customization/` daily. When Docker Hub has a newer tag or digest for a
`FROM` line, it opens a PR. `.github/workflows/build.yml` builds all three Dockerfiles on every push and PR.

Add both secrets under **Actions** and **Dependabot** (Settings > Secrets and variables). Dependabot PRs only read
the Dependabot store.

| Secret | Value |
| --- | --- |
| `DHI_DOCKERHUB_USERNAME` | Docker Hub user with access to `your_DHI_org` |
| `DHI_DOCKERHUB_TOKEN` | Access token for that user, also used as `DHI_API_TOKEN` |

Also add these repository **variables** (same page, Variables tab):

| Variable | Value |
| --- | --- |
| `DHI_ORG` | Docker Hub org that holds the DHI mirror, e.g. `demonstrationorg` |
| `DHI_CUSTOMIZATION_ID` | Customization id, e.g. `cz_08j7wqirdnx2k` |

## 2. Compare DOI and DHI

| Dockerfile | Build stage | Runtime stage |
| --- | --- | --- |
| `doi/Dockerfile` | `python:3.13-alpine3.23` + `apk add curl wget` | same as build stage |
| `dhi/Dockerfile` | `dhi-python-ann:3.13-alpine3.23-dev` + `apk add curl wget` | `dhi-python-ann:3.13-alpine3.23` |

```bash
docker buildx build --provenance=true --sbom=true -f doi/Dockerfile -t demo-python:doi .
docker buildx build --provenance=true --sbom=true -f dhi/Dockerfile -t demo-python:dhi .
docker scout compare local://demo-python:dhi --to local://demo-python:doi

docker run --rm -p 3000:3000 demo-python:dhi    # curl localhost:3000
```

A local build doesn't carry DHI's VEX statements, so Scout may list CVEs that DHI marks as not affecting the image.
To see DHI's own assessment, scan the base image from the registry:
`docker scout cves demonstrationorg/dhi-python-ann:3.13-alpine3.23`.

## 3. Customize a DHI image

`customization/customization.yaml` adds `curl` and `wget` to `3.13-alpine3.23-dev` and publishes the result as
`dhi-python-ann:3.13-alpine-dev_tools`. `customization/Dockerfile` builds on it, with no `apk` step.

```bash
docker buildx build --provenance=true --sbom=true -f customization/Dockerfile -t demo-python:customized .
```

### Create the customization manually

Run this once, before the first build of `customization/Dockerfile`. Until the customization exists and its first
build finishes, the `dhi-python-ann:3.13-alpine-dev_tools` tag doesn't exist, and that build fails.

These steps use `docker dhi`, which ships with Docker Desktop, so there's nothing to install. It uses your
`docker login` session. Your Docker Hub account needs push access to the `dhi-python-ann` mirror. If you
installed the standalone binary, replace `docker dhi` with `dhictl`.

1. Log in and set the org:

   ```bash
   docker login
   export DHI_ORG=demonstrationorg
   ```

   Run all the steps in the same terminal. If `DHI_ORG` is empty, `docker dhi` gets `--org ""` and fails with
   `You are not allowed to read data for this team`. Check it with `echo "$DHI_ORG"`.

2. Render the yaml without the `id:` line. A new customization must not have an id. `envsubst` comes with
   gettext (`brew install gettext` on macOS).

   ```bash
   envsubst '$DHI_ORG' < customization/customization.yaml | sed '/^id:/d' > /tmp/customization.yaml
   cat /tmp/customization.yaml    # check: destination demonstrationorg/dhi-python-ann
   ```

3. Create the customization and note the id it prints:

   ```bash
   docker dhi customization create --org "$DHI_ORG" /tmp/customization.yaml
   # Successfully created customization 'tools' (ID: cz_...)
   export DHI_CUSTOMIZATION_ID=cz_...
   ```

   If you lose the id, find it with `docker dhi customization list --org "$DHI_ORG" --repo dhi-python-ann`.

4. Wait for the first build to finish. It can take several minutes.

   ```bash
   docker dhi customization build list --org "$DHI_ORG" "$DHI_CUSTOMIZATION_ID"
   ```

5. Check that the tag exists, then build the image:

   ```bash
   docker buildx imagetools inspect demonstrationorg/dhi-python-ann:3.13-alpine-dev_tools
   docker buildx build -f customization/Dockerfile -t demo-python:customized .
   ```

6. Optional: pin the digest that `imagetools inspect` printed in the `FROM` line of `customization/Dockerfile`
   (`...:3.13-alpine-dev_tools@sha256:<digest>`). Dependabot then opens PRs when DHI rebuilds the image.

7. Set the `DHI_CUSTOMIZATION_ID` repository variable to the new id so the CI workflows edit this customization.
   Repository variables apply to all branches, so this also changes which customization `main` points to.

You can also create the customization in the Docker Hub UI: open the `dhi-python-ann` repository in your org, select
**Customize**, choose `3.13-alpine3.23-dev`, add the `curl` and `wget` packages, set the tag suffix to `tools`, and
create it. See [Customize a Docker Hardened Image](https://docs.docker.com/dhi/how-to/customize/).

Don't use the **DHI Customization Recreate** workflow for the first creation. It deletes the customization in
`DHI_CUSTOMIZATION_ID` before creating the new one.

### Update the customization

The yaml is a template: the Hub org (`DHI_ORG`) and the customization id (`DHI_CUSTOMIZATION_ID`) come from
environment variables locally and from repository variables in CI. To change the customization, edit the yaml, then either
merge to `main` or run:

```bash
export DHI_ORG=demonstrationorg DHI_CUSTOMIZATION_ID=<customization id>
envsubst '$DHI_ORG $DHI_CUSTOMIZATION_ID' < customization/customization.yaml > /tmp/customization.yaml
docker dhi customization edit --org "$DHI_ORG" /tmp/customization.yaml
docker dhi customization build list --org "$DHI_ORG" "$DHI_CUSTOMIZATION_ID"
```

| Workflow | Trigger | Action |
| --- | --- | --- |
| DHI Customization Edit | push to `main` changing the yaml, or manual | `dhictl customization edit` |
| DHI Customization Recreate | manual | deletes the customization, creates it again, prints the new id; set it as `DHI_CUSTOMIZATION_ID` |
