# ---- build stage -----------------------------------------------------------
FROM golang:1.25-alpine AS build

ARG VERSION=1.0.0
WORKDIR /src

# Cache dependency downloads separately from the source code.
COPY go.mod go.sum ./
RUN go mod download

COPY cmd ./cmd
COPY internal ./internal

# Static binary: no libc dependency, so the final stage can be distroless.
RUN CGO_ENABLED=0 GOOS=linux go build \
      -trimpath \
      -ldflags="-s -w -X main.version=${VERSION}" \
      -o /out/go-service ./cmd/service

# ---- runtime stage ---------------------------------------------------------
FROM gcr.io/distroless/static-debian12:nonroot

ARG VERSION=1.0.0
LABEL org.opencontainers.image.title="go-service" \
      org.opencontainers.image.description="High-load Go telemetry service with streaming z-score anomaly detection" \
      org.opencontainers.image.version="${VERSION}"

ENV PORT=8080 \
    PPROF_ADDR=:6060 \
    VERSION=${VERSION}

COPY --from=build /out/go-service /go-service

USER 65532:65532
EXPOSE 8080 6060

ENTRYPOINT ["/go-service"]
