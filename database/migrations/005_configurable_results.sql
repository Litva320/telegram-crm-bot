-- Allow business scenarios to define their own result codes.
-- Existing result values keep working, but the app no longer needs a schema
-- migration each time a niche-specific workflow adds a new outcome.

ALTER TABLE call_attempts
    DROP CONSTRAINT IF EXISTS call_attempts_result_check;
