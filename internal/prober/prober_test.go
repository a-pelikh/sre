package prober

import (
	"bytes"
	"encoding/json"
	"io"
	"net/http"
	"strings"
	"testing"
)

func TestRun(t *testing.T) {
	projectDeleted := false
	client := &http.Client{Transport: roundTripFunc(func(r *http.Request) (*http.Response, error) {
		status := http.StatusOK
		var value any
		switch r.Method + " " + r.URL.Path {
		case "GET /api/projects":
			value = []any{}
		case "POST /api/projects":
			status, value = http.StatusCreated, map[string]any{"id": 7}
		case "POST /api/tasks":
			status, value = http.StatusCreated, map[string]any{"id": 11}
		case "PUT /api/tasks/11":
			value = map[string]any{"id": 11, "status": "done"}
		case "GET /api/tasks/11":
			value = map[string]any{"id": 11, "status": "done"}
		case "DELETE /api/projects/7":
			projectDeleted = true
			status = http.StatusNoContent
		default:
			status = http.StatusNotFound
		}
		return probeResponse(status, value), nil
	})}

	if err := Run(t.Context(), client, "http://task-tracker"); err != nil {
		t.Fatalf("Run() error = %v", err)
	}
	if !projectDeleted {
		t.Fatal("synthetic project was not deleted")
	}
}

func TestRunReportsFailure(t *testing.T) {
	client := &http.Client{Transport: roundTripFunc(func(_ *http.Request) (*http.Response, error) {
		return probeResponse(http.StatusServiceUnavailable, map[string]string{"error": "unavailable"}), nil
	})}

	if err := Run(t.Context(), client, "http://task-tracker"); err == nil {
		t.Fatal("Run() error = nil, want failure")
	}
}

type roundTripFunc func(*http.Request) (*http.Response, error)

func (f roundTripFunc) RoundTrip(request *http.Request) (*http.Response, error) {
	return f(request)
}

func probeResponse(status int, value any) *http.Response {
	body := io.NopCloser(strings.NewReader(""))
	if value != nil {
		var encoded bytes.Buffer
		_ = json.NewEncoder(&encoded).Encode(value)
		body = io.NopCloser(&encoded)
	}
	return &http.Response{
		StatusCode: status,
		Header:     make(http.Header),
		Body:       body,
	}
}
