package http

import (
	"encoding/json"
	"io"
	"log/slog"
	"net/http"
	"net/http/httptest"
	"testing"

	appmetrics "task-tracker/internal/metrics"
	"task-tracker/internal/release"
)

func TestReleaseIdentityAndLivenessWithoutDatabase(t *testing.T) {
	t.Setenv("POD_NAME", "test-pod")
	handler := New(nil, nil, slog.New(slog.NewTextHandler(io.Discard, nil)), appmetrics.New())
	for _, path := range []string{"/api/version", "/health/live"} {
		t.Run(path, func(t *testing.T) {
			response := httptest.NewRecorder()
			handler.ServeHTTP(response, httptest.NewRequest(http.MethodGet, path, nil))
			if response.Code != http.StatusOK || response.Header().Get("X-App-Version") != release.Version || response.Header().Get("X-Pod-Name") != "test-pod" {
				t.Fatalf("unexpected identity response: %d %v %s", response.Code, response.Header(), response.Body.String())
			}
			if path == "/api/version" {
				var body map[string]string
				if err := json.Unmarshal(response.Body.Bytes(), &body); err != nil || body["version"] != release.Version || body["pod"] != "test-pod" {
					t.Fatalf("unexpected version body: %v, %v", body, err)
				}
			}
		})
	}
}
