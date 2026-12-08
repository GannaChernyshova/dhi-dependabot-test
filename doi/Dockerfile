# syntax=docker/dockerfile:1
#
# Option 0: Docker Official Image (DOI) python on both stages, for comparison
# with the DHI variants. curl and wget are installed with apk in the build stage.

# ---- build stage --------------------------------------------------------
FROM python:3.13-alpine3.23 AS build

RUN apk add --no-cache curl wget

WORKDIR /app
COPY --chmod=644 app/requirements.txt ./
RUN python -m venv /app/venv \
    && /app/venv/bin/pip install --no-cache-dir -r requirements.txt
COPY --chmod=644 app/server.py ./

# ---- runtime stage ------------------------------------------------------
FROM build AS runtime

WORKDIR /app
COPY --from=build /app ./

ENV BASE_IMAGE="DOI base image" \
    PATH="/app/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1

RUN adduser -D -u 1000 app
USER app
EXPOSE 3000
CMD ["python", "server.py"]
