package api

import (
	"errors"
	"net/http"

	"github.com/ecochain/backend/internal/store"
)

func (s *Server) getEntity(w http.ResponseWriter, r *http.Request) {
	id, ok := pathUUID(r, "entityId")
	if !ok {
		notFound(w)
		return
	}
	e, err := s.Store.GetEntity(r.Context(), id)
	if errors.Is(err, store.ErrNotFound) || errors.Is(err, store.ErrUnavailable) {
		notFound(w)
		return
	}
	if err != nil {
		s.fail(w, err)
		return
	}
	writeJSON(w, http.StatusOK, e)
}
