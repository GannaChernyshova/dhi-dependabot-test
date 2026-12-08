# syntax=docker/dockerfile:1
#
# Option 3: stock DHI dev image, pinned to the major tag only (no digest).
# The tag moves whenever DHI publishes a new build, so a rebuild with
# --pull --no-cache always picks up the latest image. The dhi-webhook
# workflow does that when the Docker Hub webhook on the mirror fires.

# ---- build stage --------------------------------------------------------
FROM demonstrationorg/dhi-node-anna:26-alpine3.24-dev AS build

RUN apk add --no-cache curl wget

WORKDIR /app
COPY --chmod=644 app/package.json ./
RUN npm install --omit=dev
COPY --chmod=644 app/server.js ./

# ---- runtime stage ------------------------------------------------------
FROM demonstrationorg/dhi-node-anna:26-alpine3.24 AS runtime

WORKDIR /app
COPY --from=build /app ./

ENV BASE_IMAGE="DHI base image (webhook rebuild)"

EXPOSE 3000
CMD ["node", "server.js"]
