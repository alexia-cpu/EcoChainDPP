// Package chain is the connection to the blockchain (PT5).
package chain

import (
	"context"
	"net/url"
	"time"

	"github.com/ecochain/backend/internal/upstream"
)

// Chain is the blockchain (PT5). Every method returns upstream.ErrUnavailable when PT5
// is not configured or does not answer.
type Chain interface {
	// TokenBalance is the ECO balance of address, in minimal units, as a string.
	TokenBalance(ctx context.Context, address string) (string, error)
	// Anchor records a credential digest on chain and returns the transaction hash.
	Anchor(ctx context.Context, digest string) (txHash string, err error)
	// AnchorTx returns the transaction that anchored digest, or "" if it is not anchored.
	AnchorTx(ctx context.Context, digest string) (txHash string, err error)
}

// PT5 has not published an API yet. This is the assumed wire format, all in one place:
//
//	GET  {base}/balances/{address}  → {"balance": "<minimal units>"}
//	POST {base}/anchors {"digest"}  → {"txHash": "0x…"}
//	GET  {base}/anchors/{digest}    → {"txHash": "0x…"}, or 404 if not anchored
const (
	balancePath = "/balances/"
	anchorsPath = "/anchors"
)

type httpChain struct{ c upstream.Client }

func NewHTTP(baseURL string, timeout time.Duration) Chain {
	return httpChain{upstream.NewClient(baseURL, timeout)}
}

func (h httpChain) TokenBalance(ctx context.Context, address string) (string, error) {
	var out struct {
		Balance string `json:"balance"`
	}
	if err := h.c.Do(ctx, "GET", balancePath+url.PathEscape(address), "", nil, &out); err != nil {
		return "", err
	}
	return out.Balance, nil
}

func (h httpChain) Anchor(ctx context.Context, digest string) (string, error) {
	var out struct {
		TxHash string `json:"txHash"`
	}
	body := upstream.JSON(map[string]string{"digest": digest})
	if err := h.c.Do(ctx, "POST", anchorsPath, "application/json", body, &out); err != nil {
		return "", err
	}
	return out.TxHash, nil
}

func (h httpChain) AnchorTx(ctx context.Context, digest string) (string, error) {
	var out struct {
		TxHash string `json:"txHash"`
	}
	err := h.c.Do(ctx, "GET", anchorsPath+"/"+url.PathEscape(digest), "", nil, &out)
	if upstream.IsStatus(err, 404) {
		return "", nil
	}
	if err != nil {
		return "", err
	}
	return out.TxHash, nil
}
