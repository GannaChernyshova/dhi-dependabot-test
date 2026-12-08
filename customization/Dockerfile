# syntax=docker/dockerfile:1
#
# Option 2: customized DHI dev image (see customization.yaml). curl and wget are
# already installed, so there is no apk step.

# ---- build stage --------------------------------------------------------
FROM demonstrationorg/dhi-python-ann:3.13-alpine-dev_tools AS build

WORKDIR /app
COPY --chmod=644 app/requirements.txt ./
RUN python -m venv /app/venv \
    && /app/venv/bin/pip install --no-cache-dir -r requirements.txt
COPY --chmod=644 app/server.py ./

# ---- runtime stage ------------------------------------------------------
FROM demonstrationorg/dhi-python-ann:3.13-alpine3.23@sha256:6846386de458a2d0e0998aa85c0b898c82a16914b511fb2141a0466091ffc1ee AS runtime

WORKDIR /app
COPY --from=build /app ./

ENV BASE_IMAGE="customized DHI base image" \
    PATH="/app/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1

EXPOSE 3000
CMD ["python", "server.py"]
