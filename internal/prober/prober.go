package prober

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"strings"
	"time"
)

// Run executes a small end-to-end user journey against Task Tracker.
func Run(ctx context.Context, client *http.Client, targetURL string) error {
	targetURL = strings.TrimRight(targetURL, "/")
	if targetURL == "" {
		return fmt.Errorf("target URL is empty")
	}

	if err := expect(ctx, client, http.MethodGet, targetURL+"/api/projects", nil, http.StatusOK, nil); err != nil {
		return fmt.Errorf("list projects: %w", err)
	}

	var project struct {
		ID int64 `json:"id"`
	}
	projectPayload := map[string]string{
		"name":        fmt.Sprintf("synthetic-probe-%d", time.Now().UnixNano()),
		"description": "created by the availability prober",
	}
	if err := expect(ctx, client, http.MethodPost, targetURL+"/api/projects", projectPayload, http.StatusCreated, &project); err != nil {
		return fmt.Errorf("create project: %w", err)
	}
	if project.ID < 1 {
		return fmt.Errorf("create project: response contains invalid id")
	}
	defer func() {
		cleanupCtx, cancel := context.WithTimeout(context.Background(), 2*time.Second)
		defer cancel()
		_ = expect(cleanupCtx, client, http.MethodDelete, fmt.Sprintf("%s/api/projects/%d", targetURL, project.ID), nil, http.StatusNoContent, nil)
	}()

	var task struct {
		ID int64 `json:"id"`
	}
	taskPayload := map[string]any{
		"project_id":  project.ID,
		"title":       "Synthetic task",
		"description": "end-to-end availability check",
		"status":      "todo",
	}
	if err := expect(ctx, client, http.MethodPost, targetURL+"/api/tasks", taskPayload, http.StatusCreated, &task); err != nil {
		return fmt.Errorf("create task: %w", err)
	}
	if task.ID < 1 {
		return fmt.Errorf("create task: response contains invalid id")
	}

	taskPayload["status"] = "done"
	if err := expect(ctx, client, http.MethodPut, fmt.Sprintf("%s/api/tasks/%d", targetURL, task.ID), taskPayload, http.StatusOK, nil); err != nil {
		return fmt.Errorf("complete task: %w", err)
	}

	var completed struct {
		Status string `json:"status"`
	}
	if err := expect(ctx, client, http.MethodGet, fmt.Sprintf("%s/api/tasks/%d", targetURL, task.ID), nil, http.StatusOK, &completed); err != nil {
		return fmt.Errorf("read completed task: %w", err)
	}
	if completed.Status != "done" {
		return fmt.Errorf("read completed task: got status %q", completed.Status)
	}
	return nil
}

func expect(ctx context.Context, client *http.Client, method, url string, payload any, expectedStatus int, destination any) error {
	var body io.Reader
	if payload != nil {
		encoded, err := json.Marshal(payload)
		if err != nil {
			return err
		}
		body = bytes.NewReader(encoded)
	}

	request, err := http.NewRequestWithContext(ctx, method, url, body)
	if err != nil {
		return err
	}
	if payload != nil {
		request.Header.Set("Content-Type", "application/json")
	}
	response, err := client.Do(request)
	if err != nil {
		return err
	}
	defer response.Body.Close()

	if response.StatusCode != expectedStatus {
		responseBody, _ := io.ReadAll(io.LimitReader(response.Body, 1024))
		return fmt.Errorf("got HTTP %d, want %d: %s", response.StatusCode, expectedStatus, strings.TrimSpace(string(responseBody)))
	}
	if destination == nil || response.StatusCode == http.StatusNoContent {
		return nil
	}
	if err := json.NewDecoder(response.Body).Decode(destination); err != nil {
		return fmt.Errorf("decode response: %w", err)
	}
	return nil
}
