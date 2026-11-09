package store

import (
	"context"
	_ "embed"
	"errors"
	"fmt"
	"strings"
	"time"

	"github.com/ecochain/backend/internal/model"
	"github.com/google/uuid"
	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgconn"
	"github.com/jackc/pgx/v5/pgxpool"
)

//go:embed schema.sql
var schema string

// Postgres is the store backed by PostgreSQL (DATABASE_URL).
type Postgres struct{ pool *pgxpool.Pool }

var _ Store = (*Postgres)(nil)

// NewPostgres connects and creates the tables that are missing.
func NewPostgres(ctx context.Context, url string) (*Postgres, error) {
	pool, err := pgxpool.New(ctx, url)
	if err != nil {
		return nil, err
	}
	if _, err := pool.Exec(ctx, schema); err != nil {
		pool.Close()
		return nil, fmt.Errorf("apply schema: %w", err)
	}
	return &Postgres{pool: pool}, nil
}

func (p *Postgres) Close() { p.pool.Close() }

// mapErr turns driver errors into the store's: no rows → ErrNotFound, unique violation →
// ErrConflict, connection trouble → ErrUnavailable. Other SQL errors are real failures.
func mapErr(err error) error {
	var pgErr *pgconn.PgError
	switch {
	case err == nil:
		return nil
	case errors.Is(err, pgx.ErrNoRows):
		return ErrNotFound
	case errors.As(err, &pgErr) && pgErr.Code == "23505":
		return ErrConflict
	case errors.As(err, &pgErr) && strings.HasPrefix(pgErr.Code, "22"): // data exception
		return fmt.Errorf("%w: %s", ErrInvalid, pgErr.Message)
	case errors.As(err, &pgErr), errors.Is(err, ErrBadCursor):
		return err
	default:
		return fmt.Errorf("%w: %v", ErrUnavailable, err)
	}
}

// --- users ---

const userCols = `user_id, email, display_name, account_type, roles, entity_id, wallet_address`

func scanUser(row pgx.Row) (model.User, error) {
	var u model.User
	err := row.Scan(&u.UserID, &u.Email, &u.DisplayName, &u.AccountType, &u.Roles, &u.EntityID, &u.WalletAddress)
	return u, mapErr(err)
}

func (p *Postgres) CreateUser(ctx context.Context, u model.User) (model.User, error) {
	return scanUser(p.pool.QueryRow(ctx, `INSERT INTO users (`+userCols+`) VALUES ($1, $2, $3, $4, $5, $6, $7)
		RETURNING `+userCols, u.UserID, u.Email, u.DisplayName, u.AccountType, u.Roles, u.EntityID, u.WalletAddress))
}

func (p *Postgres) GetUser(ctx context.Context, id uuid.UUID) (model.User, error) {
	return scanUser(p.pool.QueryRow(ctx, `SELECT `+userCols+` FROM users WHERE user_id = $1`, id))
}

func (p *Postgres) UpdateUser(ctx context.Context, id uuid.UUID, patch UserPatch) (model.User, error) {
	return scanUser(p.pool.QueryRow(ctx, `UPDATE users SET
		display_name = COALESCE($2, display_name), wallet_address = COALESCE($3, wallet_address)
		WHERE user_id = $1 RETURNING `+userCols, id, patch.DisplayName, patch.WalletAddress))
}

func (p *Postgres) ListDeposits(ctx context.Context, citizenID uuid.UUID, limit int, after string) ([]model.Deposit, *string, error) {
	cur, err := decodeCursor(after)
	if err != nil {
		return nil, nil, err
	}
	q := `SELECT deposit_id, product_id, dpp_id, citizen_id, point_id, result, reasons, classification,
		reward_status, reward_amount, reward_tx_hash, created_at FROM deposits WHERE citizen_id = $1`
	args := []any{citizenID, limit + 1}
	if cur != nil {
		q += ` AND (created_at, deposit_id) < ($3, $4)`
		args = append(args, cur.at, cur.id)
	}
	rows, err := p.pool.Query(ctx, q+` ORDER BY created_at DESC, deposit_id DESC LIMIT $2`, args...)
	if err != nil {
		return nil, nil, mapErr(err)
	}
	deposits, err := pgx.CollectRows(rows, func(row pgx.CollectableRow) (model.Deposit, error) {
		var (
			d                    model.Deposit
			status, amount, txID *string
		)
		err := row.Scan(&d.DepositID, &d.ProductID, &d.DppID, &d.CitizenID, &d.PointID, &d.Result, &d.Reasons,
			&d.Classification, &status, &amount, &txID, &d.CreatedAt)
		if status != nil {
			d.Reward = &model.Reward{Status: *status, Amount: deref(amount), TxHash: txID}
		}
		return d, err
	})
	if err != nil {
		return nil, nil, mapErr(err)
	}
	var next *string
	if len(deposits) > limit {
		deposits = deposits[:limit]
		last := deposits[limit-1]
		next = encodeCursor(last.CreatedAt, last.DepositID)
	}
	return deposits, next, nil
}

func deref(s *string) string {
	if s == nil {
		return ""
	}
	return *s
}

// --- entities and sessions ---

func (p *Postgres) GetEntity(ctx context.Context, id uuid.UUID) (model.Entity, error) {
	var e model.Entity
	err := p.pool.QueryRow(ctx, `SELECT entity_id, name, roles, registered_id, did, eth_address, location, active,
		created_at FROM entities WHERE entity_id = $1`, id).
		Scan(&e.EntityID, &e.Name, &e.Roles, &e.RegisteredID, &e.Did, &e.EthAddress, &e.Location, &e.Active, &e.CreatedAt)
	return e, mapErr(err)
}

func (p *Postgres) CreateSession(ctx context.Context, s model.RecyclingSession, citizenID uuid.UUID) error {
	_, err := p.pool.Exec(ctx, `INSERT INTO recycling_sessions (session_id, point_id, citizen_id, expires_at)
		VALUES ($1, $2, $3, $4)`, s.SessionID, s.PointID, citizenID, s.ExpiresAt)
	return mapErr(err)
}

func (p *Postgres) CloseSession(ctx context.Context, sessionID, citizenID uuid.UUID) error {
	tag, err := p.pool.Exec(ctx, `UPDATE recycling_sessions SET closed_at = COALESCE(closed_at, now())
		WHERE session_id = $1 AND citizen_id = $2`, sessionID, citizenID)
	if err != nil {
		return mapErr(err)
	}
	if tag.RowsAffected() == 0 {
		return ErrNotFound
	}
	return nil
}

// --- DPPs ---

// dppSelect reads a DPP with its current version.
const dppSelect = `SELECT d.dpp_id, d.product_id, v.version, v.credential, v.credential_digest, v.decoded, d.status,
	v.anchor_tx_hash, d.created_at, d.updated_at, v.issuer, v.valid_from
	FROM dpps d JOIN dpp_versions v ON v.dpp_id = d.dpp_id AND v.superseded_at IS NULL`

func scanDpp(row pgx.Row) (model.DPPRecord, error) {
	var d model.DPPRecord
	err := row.Scan(&d.DppID, &d.ProductID, &d.Version, &d.Credential, &d.CredentialDigest, &d.Decoded, &d.Status,
		&d.AnchorTxHash, &d.CreatedAt, &d.UpdatedAt, &d.Issuer, &d.ValidFrom)
	return d, err
}

func insertVersion(ctx context.Context, tx pgx.Tx, d model.DPPRecord, validFrom time.Time) error {
	_, err := tx.Exec(ctx, `INSERT INTO dpp_versions (dpp_id, version, credential, credential_digest, decoded, issuer,
		valid_from) VALUES ($1, $2, $3, $4, $5, $6, $7)`,
		d.DppID, d.Version, d.Credential, d.CredentialDigest, d.Decoded, d.Issuer, validFrom)
	return err
}

func (p *Postgres) CreateDpp(ctx context.Context, d model.DPPRecord, validFrom time.Time) error {
	return mapErr(pgx.BeginFunc(ctx, p.pool, func(tx pgx.Tx) error {
		_, err := tx.Exec(ctx, `INSERT INTO dpps (dpp_id, product_id, batch_number, status, created_at)
			VALUES ($1, $2, COALESCE($3::jsonb #>> '{credentialSubject,batchNumber}', ''), $4, $5)`,
			d.DppID, d.ProductID, d.Decoded, d.Status, d.CreatedAt)
		if err != nil {
			return err
		}
		return insertVersion(ctx, tx, d, validFrom)
	}))
}

func (p *Postgres) GetDpp(ctx context.Context, id uuid.UUID) (model.DPPRecord, error) {
	d, err := scanDpp(p.pool.QueryRow(ctx, dppSelect+` WHERE d.dpp_id = $1`, id))
	return d, mapErr(err)
}

func (p *Postgres) ListDpps(ctx context.Context, f DppFilter) ([]model.DPPRecord, *string, error) {
	cur, err := decodeCursor(f.Cursor)
	if err != nil {
		return nil, nil, err
	}
	q := dppSelect + ` WHERE ($2 = '' OR d.batch_number = $2) AND ($3 = '' OR d.status = $3)`
	args := []any{f.Limit + 1, f.BatchNumber, f.Status}
	if cur != nil {
		q += ` AND (d.created_at, d.dpp_id) < ($4, $5)`
		args = append(args, cur.at, cur.id)
	}
	rows, err := p.pool.Query(ctx, q+` ORDER BY d.created_at DESC, d.dpp_id DESC LIMIT $1`, args...)
	if err != nil {
		return nil, nil, mapErr(err)
	}
	items, err := pgx.CollectRows(rows, func(row pgx.CollectableRow) (model.DPPRecord, error) { return scanDpp(row) })
	if err != nil {
		return nil, nil, mapErr(err)
	}
	var next *string
	if len(items) > f.Limit {
		items = items[:f.Limit]
		last := items[f.Limit-1]
		next = encodeCursor(last.CreatedAt, last.DppID)
	}
	return items, next, nil
}

func (p *Postgres) AddDppVersion(ctx context.Context, d model.DPPRecord, validFrom time.Time) error {
	return mapErr(pgx.BeginFunc(ctx, p.pool, func(tx pgx.Tx) error {
		tag, err := tx.Exec(ctx, `UPDATE dpp_versions SET superseded_at = now()
			WHERE dpp_id = $1 AND version = $2 AND superseded_at IS NULL`, d.DppID, d.Version-1)
		if err != nil {
			return err
		}
		if tag.RowsAffected() == 0 {
			return pgx.ErrNoRows
		}
		if err := insertVersion(ctx, tx, d, validFrom); err != nil {
			return err
		}
		_, err = tx.Exec(ctx, `UPDATE dpps SET updated_at = now() WHERE dpp_id = $1`, d.DppID)
		return err
	}))
}

func (p *Postgres) ListDppVersions(ctx context.Context, id uuid.UUID) ([]model.DPPVersionSummary, error) {
	rows, err := p.pool.Query(ctx, `SELECT version, credential_digest, valid_from, created_at, superseded_at,
		anchor_tx_hash FROM dpp_versions WHERE dpp_id = $1 ORDER BY version`, id)
	if err != nil {
		return nil, mapErr(err)
	}
	versions, err := pgx.CollectRows(rows, func(row pgx.CollectableRow) (model.DPPVersionSummary, error) {
		var v model.DPPVersionSummary
		err := row.Scan(&v.Version, &v.CredentialDigest, &v.ValidFrom, &v.CreatedAt, &v.SupersededAt, &v.AnchorTxHash)
		return v, err
	})
	if err != nil {
		return nil, mapErr(err)
	}
	if len(versions) == 0 {
		return nil, ErrNotFound
	}
	return versions, nil
}

func (p *Postgres) GetDppVersion(ctx context.Context, id uuid.UUID, version int) (string, error) {
	var jwt string
	err := p.pool.QueryRow(ctx, `SELECT credential FROM dpp_versions WHERE dpp_id = $1 AND version = $2`, id, version).Scan(&jwt)
	return jwt, mapErr(err)
}

func (p *Postgres) SetAnchor(ctx context.Context, dppID uuid.UUID, version int, txHash string) error {
	tag, err := p.pool.Exec(ctx, `UPDATE dpp_versions SET anchor_tx_hash = $3 WHERE dpp_id = $1 AND version = $2`,
		dppID, version, txHash)
	if err != nil {
		return mapErr(err)
	}
	if tag.RowsAffected() == 0 {
		return ErrNotFound
	}
	return nil
}
