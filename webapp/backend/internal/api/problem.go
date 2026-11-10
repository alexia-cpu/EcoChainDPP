package api

import (
	"encoding/json"
	"net/http"
)

// problem is an RFC 9457 error body.
type problem struct {
	Type   string `json:"type"`
	Title  string `json:"title"`
	Status int    `json:"status"`
	Detail string `json:"detail,omitempty"`
}

func writeProblem(w http.ResponseWriter, status int, title, detail string) {
	w.Header().Set("Content-Type", "application/problem+json")
	w.WriteHeader(status)
	json.NewEncoder(w).Encode(problem{Type: "about:blank", Title: title, Status: status, Detail: detail})
}

func notFound(w http.ResponseWriter) {
	writeProblem(w, http.StatusNotFound, "Not Found", "")
}

func invalid(w http.ResponseWriter, detail string) {
	writeProblem(w, http.StatusUnprocessableEntity, "Validation error", detail)
}
