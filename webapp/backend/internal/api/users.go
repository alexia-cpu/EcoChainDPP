package api

import (
	"net/http"

	"github.com/ecochain/backend/internal/model"
)

// listMyDeposits: pt2-dpp-api has no deposits yet, so the history is empty.
func (s *Server) listMyDeposits(w http.ResponseWriter, r *http.Request) {
	if _, ok := parseLimit(r); !ok {
		invalid(w, "limit must be 1 to 100")
		return
	}
	writeJSON(w, http.StatusOK, model.NewPage([]model.Deposit(nil), nil))
}
