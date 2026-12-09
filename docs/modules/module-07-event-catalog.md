# Module 07 event catalog

The executable catalog is `apps/notifications/constants.py::EVENT_CATALOG`. Bootstrap synchronizes it into `notification_event_definitions` and creates versioned English/Swahili templates for every supported channel.

Current domains include:

- account security and identity verification;
- creator application and publisher membership;
- organization and institution application/membership lifecycle;
- payment and order lifecycle;
- platform announcements and learning reminders;
- marketing communication (registered but intentionally suppressed until consent infrastructure exists).

Each catalog entry declares its owning module, category, required variables, supported channels and priority. The source module claim must match the event owner. Missing required variables are rejected before persistence.

## Extension procedure

1. Add or migrate a category if no existing category fits.
2. Register the event in `EVENT_CATALOG` or the database registry.
3. Add approved English/Swahili template versions for every supported channel.
4. Update Module 04 preference mapping if the category is new.
5. Run `bootstrap_notifications`, `verify_notifications`, focused tests and schema generation.

Events must never be created ad hoc by producers at runtime without owner approval and template coverage.
