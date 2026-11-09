package api

import (
	"net/http"
	"time"

	"github.com/ecochain/backend/internal/model"
	"github.com/google/uuid"
)

const sessionLength = 5 * time.Minute

// Recycling sessions are not in pt2-dpp-api yet: a session is handed out (so the app's
// scan flow works) but not stored anywhere.
func (s *Server) openRecyclingSession(w http.ResponseWriter, r *http.Request) {
	var body struct {
		PointID string `json:"pointId"`
	}
	if err := decodeJSON(r, &body); err != nil {
		invalid(w, err.Error())
		return
	}
	point, err := uuid.Parse(body.PointID)
	if err != nil {
		invalid(w, "pointId must be a UUID")
		return
	}
	writeJSON(w, http.StatusCreated, model.RecyclingSession{
		SessionID: uuid.New(), PointID: point, ExpiresAt: time.Now().Add(sessionLength).UTC(),
	})
}

func (s *Server) closeRecyclingSession(w http.ResponseWriter, r *http.Request) {
	if _, ok := pathUUID(r, "sessionId"); !ok {
		notFound(w)
		return
	}
	w.WriteHeader(http.StatusNoContent)
}
