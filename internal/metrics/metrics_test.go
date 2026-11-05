package metrics

import (
	"io"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"
)

func TestBusinessAndHTTPMetrics(t *testing.T) {
	m := New()
	m.ProjectCreated()
	m.ProjectDeleted()
	m.TaskCreated()
	m.TaskCompleted()
	m.TaskDeleted()
	m.ObserveHTTPRequest(http.MethodPost, "POST /api/tasks", http.StatusCreated, 25*time.Millisecond)

	request := httptest.NewRequest(http.MethodGet, "/metrics", nil)
	request.Header.Set("Accept", "application/openmetrics-text")
	response := httptest.NewRecorder()
	m.Handler().ServeHTTP(response, request)

	if response.Code != http.StatusOK {
		t.Fatalf("unexpected status: got %d, want %d", response.Code, http.StatusOK)
	}
	body, err := io.ReadAll(response.Body)
	if err != nil {
		t.Fatalf("read metrics response: %v", err)
	}

	for _, expected := range []string{
		"task_tracker_projects_created_total 1",
		"task_tracker_projects_deleted_total 1",
		"task_tracker_tasks_created_total 1",
		"task_tracker_tasks_completed_total 1",
		"task_tracker_tasks_deleted_total 1",
		`task_tracker_http_requests_total{method="POST",route="POST /api/tasks",status="201"} 1`,
		"go_goroutines",
		"process_cpu_seconds_total",
		"# EOF",
	} {
		if !strings.Contains(string(body), expected) {
			t.Errorf("metrics response does not contain %q", expected)
		}
	}
}
