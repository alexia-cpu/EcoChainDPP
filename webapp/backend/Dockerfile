# Webapp bridge (Go). Build from webapp/: docker build -t ecochain-webapp-bridge backend
FROM golang:1.26-alpine AS build
WORKDIR /src
COPY go.mod go.sum ./
RUN go mod download
COPY . .
RUN CGO_ENABLED=0 go build -o /bridge ./cmd/server

FROM alpine:3.22
RUN adduser -D -u 10001 app
USER app
COPY --from=build /bridge /bridge
EXPOSE 8080
ENTRYPOINT ["/bridge"]
