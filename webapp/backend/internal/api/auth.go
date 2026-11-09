package api

import (
	"crypto/rand"
	"encoding/base64"
	"errors"
	"net/http"

	"github.com/ecochain/backend/internal/model"
	"github.com/ecochain/backend/internal/store"
	"github.com/google/uuid"
)

// There is no user database yet, so there is no real authentication: login and refresh
// accept anything and hand out placeholder tokens, and no endpoint checks them.
// When auth arrives, currentUser is the one place that reads the token.
func currentUser(r *http.Request) uuid.UUID { return uuid.Nil }

func newTokenPair() model.TokenPair {
	return model.TokenPair{AccessToken: randomToken(), RefreshToken: randomToken(), ExpiresIn: 900, TokenType: "Bearer"}
}

func randomToken() string {
	b := make([]byte, 32)
	rand.Read(b)
	return base64.RawURLEncoding.EncodeToString(b)
}

func (s *Server) login(w http.ResponseWriter, r *http.Request) {
	var body model.LoginRequest
	if err := decodeJSON(r, &body); err != nil || body.Email == "" || body.Password == "" {
		invalid(w, "email and password are required")
		return
	}
	writeJSON(w, http.StatusOK, newTokenPair())
}

func (s *Server) refreshToken(w http.ResponseWriter, r *http.Request) {
	var body struct {
		RefreshToken string `json:"refreshToken"`
	}
	if err := decodeJSON(r, &body); err != nil || body.RefreshToken == "" {
		invalid(w, "refreshToken is required")
		return
	}
	writeJSON(w, http.StatusOK, newTokenPair())
}

func (s *Server) register(w http.ResponseWriter, r *http.Request) {
	var body model.RegisterRequest
	if err := decodeJSON(r, &body); err != nil {
		invalid(w, err.Error())
		return
	}
	switch {
	case !validEmail(body.Email):
		invalid(w, "email is not valid")
		return
	case !lenBetween(body.Password, 10, 128):
		invalid(w, "password must be 10 to 128 characters")
		return
	case !lenBetween(body.DisplayName, 1, 100):
		invalid(w, "displayName must be 1 to 100 characters")
		return
	case !validWallet(body.WalletAddress):
		invalid(w, "walletAddress is not an Ethereum address")
		return
	}

	u := model.User{
		UserID: uuid.New(), Email: body.Email, DisplayName: body.DisplayName,
		AccountType: "CITIZEN", Roles: []string{"CITIZEN"}, WalletAddress: body.WalletAddress,
	}
	created, err := s.Store.CreateUser(r.Context(), u)
	switch {
	case errors.Is(err, store.ErrConflict):
		writeProblem(w, http.StatusConflict, "Conflict", "email already registered")
	case errors.Is(err, store.ErrUnavailable):
		// Nothing was stored, so the user has no real id.
		u.UserID = uuid.Nil
		writeJSON(w, http.StatusCreated, u)
	case err != nil:
		s.fail(w, err)
	default:
		writeJSON(w, http.StatusCreated, created)
	}
}
