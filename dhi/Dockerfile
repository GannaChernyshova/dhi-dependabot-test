# syntax=docker/dockerfile:1
#
# Option 1: stock DHI dev image. curl and wget are installed with apk in the
# build stage.

# ---- build stage --------------------------------------------------------
FROM demonstrationorg/dhi-python-ann:3.13-alpine3.23-dev@sha256:315610b633d2ef6afded2e2e62203f92ee91cb6cccabb417d0e1714a4bb28db4 AS build

RUN apk add --no-cache curl wget

WORKDIR /app
COPY --chmod=644 app/requirements.txt ./
RUN python -m venv /app/venv \
    && /app/venv/bin/pip install --no-cache-dir -r requirements.txt
COPY --chmod=644 app/server.py ./

# ---- runtime stage ------------------------------------------------------
FROM demonstrationorg/dhi-python-ann:3.13-alpine3.23@sha256:6846386de458a2d0e0998aa85c0b898c82a16914b511fb2141a0466091ffc1ee AS runtime

WORKDIR /app
COPY --from=build /app ./

ENV BASE_IMAGE="DHI base image" \
    PATH="/app/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1

EXPOSE 3000
CMD ["python", "server.py"]
