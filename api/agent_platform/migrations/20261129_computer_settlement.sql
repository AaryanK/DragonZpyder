-- Apply to the Personal conversation database after operator review.
-- Retain original exposure and billing evidence; no automatic write-off.
BEGIN;
ALTER TABLE dz_computer_allocations DROP CONSTRAINT IF EXISTS dz_computer_allocations_held_usd_check;
ALTER TABLE dz_computer_allocations ADD CONSTRAINT dz_computer_allocations_held_usd_check CHECK (held_usd>=0);
CREATE TABLE IF NOT EXISTS dz_computer_settlements (
    run_id uuid PRIMARY KEY REFERENCES dz_computer_allocations(run_id),
    previous_hold_usd numeric(20,10) NOT NULL CHECK (previous_hold_usd>=0),
    actual_usd numeric(20,10) NOT NULL CHECK (actual_usd>=0),
    billing_ref text NOT NULL UNIQUE CHECK (billing_ref ~ '^[A-Za-z0-9_.:-]{6,120}$'),
    settled_at timestamptz NOT NULL DEFAULT now()
);
-- Invoker privileges only. The operator must independently verify the actual
-- cost against a per-allocation Railway billing receipt. Destruction alone
-- is not billing evidence. A missing VM ID or uncertain state is not eligible.
CREATE OR REPLACE FUNCTION dz_settle_destroyed_computer_allocation(
    target_run uuid, billed_usd numeric, receipt_ref text
) RETURNS text LANGUAGE plpgsql AS $$
DECLARE
    allocation dz_computer_allocations%ROWTYPE;
    prior dz_computer_settlements%ROWTYPE;
BEGIN
    IF billed_usd IS NULL OR billed_usd < 0 OR billed_usd > 1000000
        OR scale(billed_usd)>10 OR receipt_ref IS NULL
        OR receipt_ref !~ '^[A-Za-z0-9_.:-]{6,120}$' THEN
        RETURN 'invalid_receipt';
    END IF;
    PERFORM pg_advisory_xact_lock(hashtextextended('dragonzpyder-computer-admission-v1',0));
    SELECT * INTO allocation FROM dz_computer_allocations WHERE run_id=target_run FOR UPDATE;
    IF NOT FOUND OR allocation.state<>'destroyed' OR allocation.sandbox_id IS NULL THEN
        RETURN 'not_eligible';
    END IF;
    SELECT * INTO prior FROM dz_computer_settlements WHERE run_id=target_run;
    IF FOUND THEN
        IF prior.actual_usd=billed_usd AND prior.billing_ref=receipt_ref THEN
            RETURN 'already_settled';
        END IF;
        RETURN 'conflict';
    END IF;
    IF EXISTS(SELECT 1 FROM dz_computer_settlements WHERE billing_ref=receipt_ref) THEN
        RETURN 'conflict';
    END IF;
    INSERT INTO dz_computer_settlements(run_id,previous_hold_usd,actual_usd,billing_ref)
        VALUES(target_run,allocation.held_usd,billed_usd,receipt_ref);
    UPDATE dz_computer_allocations SET held_usd=billed_usd,updated_at=now()
        WHERE run_id=target_run;
    RETURN 'settled';
END;
$$;
COMMIT;
