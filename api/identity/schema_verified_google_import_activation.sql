-- Operator-installed, additive migration. Run as the trusted identity schema
-- owner after the import activation receipt schema is present. No account is
-- activated merely by installing this function. The live API remains unable
-- to update status directly or call the general operator approval primitive.
BEGIN;
SET LOCAL lock_timeout = '7s';
SET LOCAL statement_timeout = '25s';
SELECT pg_catalog.pg_advisory_xact_lock(739110211);

CREATE FUNCTION public.activate_verified_google_import(p_google_subject text)
RETURNS text
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $fn$
DECLARE v_subject text;
        v_status text;
        v_proof uuid;
BEGIN
 -- Only the trusted API verifier may invoke this function, after verifying
 -- the Google signature, issuer, audience, nonce and one-time challenge.
 IF p_google_subject IS NULL OR p_google_subject = '' THEN
   RETURN NULL;
 END IF;
 SELECT a.subject, a.status INTO v_subject, v_status
 FROM public.identity_accounts a
 JOIN public.identity_provider_links p ON p.subject = a.subject
 WHERE p.provider='google' AND p.provider_subject=p_google_subject
   AND p.source='auth' AND p.login_eligible
   AND a.source_active AND a.identity_origin='operly_import'
   AND a.source_operly_user_id=a.subject
   AND a.status IN ('pending','active')
 FOR UPDATE OF a,p;
 IF NOT FOUND THEN RETURN NULL; END IF;
 -- A concurrent verified sign-in may already have activated this account.
 IF v_status = 'active' THEN RETURN v_subject; END IF;

 v_proof := pg_catalog.gen_random_uuid();
 INSERT INTO public.identity_import_proofs(proof_id,subject,proof_method)
 VALUES(v_proof,v_subject,'google');
 -- Reuse the existing individually receipted activation transaction.
 -- SECURITY INVOKER executes under this narrowly scoped definer.
 PERFORM public.approve_imported_identity(v_subject,v_proof);
 RETURN v_subject;
END
$fn$;
REVOKE ALL ON FUNCTION public.activate_verified_google_import(text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.activate_verified_google_import(text) TO dz_identity_api;
COMMIT;
