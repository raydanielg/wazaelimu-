# Module 05 Operations

Run in order: `migrate`, `bootstrap_creator_management`, `verify_creator_management`. Use `backfill_creator_profiles --dry-run` before any backfill. Bootstrap is idempotent and never approves users. Celery tasks expire evidence and publisher invitations; configure the project beat schedule in operations deployment. Do not seed legal agreements without owner-approved text and hashes.
