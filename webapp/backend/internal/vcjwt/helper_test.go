package vcjwt

import (
	"encoding/base64"
	"encoding/json"
)

// Build makes an unsigned compact JWS around payload (the signature is a placeholder).
func Build(payload map[string]any) string {
	enc := base64.RawURLEncoding.EncodeToString
	p, _ := json.Marshal(payload)
	return enc([]byte(`{"alg":"ES256K","typ":"vc+jwt"}`)) + "." + enc(p) + "." + enc([]byte("sig"))
}
