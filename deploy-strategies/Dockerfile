FROM golang:1.26-alpine AS build
WORKDIR /src
COPY go.mod go.sum ./
RUN go mod download
COPY cmd/server ./cmd/server
COPY cmd/migrate ./cmd/migrate
COPY internal ./internal
COPY web ./web
ARG APP_VERSION=dev
RUN CGO_ENABLED=0 go build -trimpath -ldflags="-s -w -X task-tracker/internal/release.Version=${APP_VERSION}" -o /out/server ./cmd/server && \
    CGO_ENABLED=0 go build -trimpath -ldflags="-s -w" -o /out/migrate ./cmd/migrate

FROM alpine:3.23
RUN addgroup -S app && adduser -S -G app app
WORKDIR /app
COPY --from=build /out/server /out/migrate ./
USER app
EXPOSE 8080 9090
ENTRYPOINT ["/app/server"]
