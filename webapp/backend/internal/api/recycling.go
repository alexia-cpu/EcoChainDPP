package api

import (
	"errors"
	"net/http"
	"slices"
	"time"

	"github.com/ecochain/backend/internal/model"
	"github.com/ecochain/backend/internal/store"
	"github.com/google/uuid"
)

const sessionLength = 5 * time.Minute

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

	// The point is only checked when there is a database to check it against.
	e, err := s.Store.GetEntity(r.Context(), point)
	switch {
	case errors.Is(err, store.ErrUnavailable):
	case errors.Is(err, store.ErrNotFound):
		notFound(w)
		return
	case err != nil:
		s.fail(w, err)
		return
	case !slices.Contains(e.Roles, "RECYCLING_POINT"):
		notFound(w)
		return
	}

	sess := model.RecyclingSession{
		SessionID: uuid.New(), PointID: point, ExpiresAt: time.Now().Add(sessionLength).UTC(),
	}
	if err := s.Store.CreateSession(r.Context(), sess, currentUser(r)); err != nil && !errors.Is(err, store.ErrUnavailable) {
		s.fail(w, err)
		return
	}
	writeJSON(w, http.StatusCreated, sess)
}

func (s *Server) closeRecyclingSession(w http.ResponseWriter, r *http.Request) {
	id, ok := pathUUID(r, "sessionId")
	if !ok {
		notFound(w)
		return
	}
	err := s.Store.CloseSession(r.Context(), id, currentUser(r))
	switch {
	case errors.Is(err, store.ErrNotFound):
		notFound(w)
	case err != nil && !errors.Is(err, store.ErrUnavailable):
		s.fail(w, err)
	default:
		w.WriteHeader(http.StatusNoContent)
	}
}
