package api

import (
	"errors"
	"net/http"

	"github.com/ecochain/backend/internal/model"
	"github.com/ecochain/backend/internal/store"
	"github.com/google/uuid"
)

// zeroUser is what /users/me answers when there is no user to read.
func zeroUser() model.User {
	return model.User{UserID: uuid.Nil, AccountType: "CITIZEN", Roles: []string{"CITIZEN"}}
}

// withBalance fills tokenBalance from the blockchain; "0" when there is no wallet or PT5
// does not answer.
func (s *Server) withBalance(r *http.Request, u model.User) model.User {
	balance := "0"
	if u.WalletAddress != nil {
		if b, err := s.Chain.TokenBalance(r.Context(), *u.WalletAddress); err == nil && b != "" {
			balance = b
		} else if err != nil {
			s.Log.Debug("token balance", "err", err)
		}
	}
	u.TokenBalance = &balance
	return u
}

func (s *Server) getMe(w http.ResponseWriter, r *http.Request) {
	u, err := s.Store.GetUser(r.Context(), currentUser(r))
	if errors.Is(err, store.ErrUnavailable) || errors.Is(err, store.ErrNotFound) {
		u, err = zeroUser(), nil
	}
	if err != nil {
		s.fail(w, err)
		return
	}
	writeJSON(w, http.StatusOK, s.withBalance(r, u))
}

func (s *Server) updateMe(w http.ResponseWriter, r *http.Request) {
	var body struct {
		DisplayName   *string `json:"displayName"`
		WalletAddress *string `json:"walletAddress"`
	}
	if err := decodeJSON(r, &body); err != nil {
		invalid(w, err.Error())
		return
	}
	if body.DisplayName != nil && !lenBetween(*body.DisplayName, 0, 100) {
		invalid(w, "displayName must be at most 100 characters")
		return
	}
	if !validWallet(body.WalletAddress) {
		invalid(w, "walletAddress is not an Ethereum address")
		return
	}

	patch := store.UserPatch{DisplayName: body.DisplayName, WalletAddress: body.WalletAddress}
	u, err := s.Store.UpdateUser(r.Context(), currentUser(r), patch)
	if errors.Is(err, store.ErrUnavailable) || errors.Is(err, store.ErrNotFound) {
		u, err = zeroUser(), nil
		if patch.DisplayName != nil {
			u.DisplayName = *patch.DisplayName
		}
		u.WalletAddress = patch.WalletAddress
	}
	if err != nil {
		s.fail(w, err)
		return
	}
	writeJSON(w, http.StatusOK, s.withBalance(r, u))
}

func (s *Server) listMyDeposits(w http.ResponseWriter, r *http.Request) {
	limit, ok := parseLimit(r)
	if !ok {
		invalid(w, "limit must be 1 to 100")
		return
	}
	items, next, err := s.Store.ListDeposits(r.Context(), currentUser(r), limit, r.URL.Query().Get("cursor"))
	if errors.Is(err, store.ErrUnavailable) {
		items, next, err = nil, nil, nil
	}
	if errors.Is(err, store.ErrBadCursor) {
		invalid(w, "cursor is not valid")
		return
	}
	if err != nil {
		s.fail(w, err)
		return
	}
	writeJSON(w, http.StatusOK, model.NewPage(items, next))
}
