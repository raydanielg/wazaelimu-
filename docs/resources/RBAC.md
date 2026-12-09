# Resource RBAC

Permissions are registered with Module 03. Creator permissions include create/read/update/save/validate/submit/version/archive own-resource operations. Administrative permissions include read/manage/archive/suspend/restore/type/history operations. Catalogue read permissions exist for authenticated authorization contexts, while public catalogue endpoints intentionally allow anonymous access to already-filtered published data.

Object-level authorization is mandatory: a permission alone does not grant access to another owner's resource. Publisher actors must hold an active authorized publisher membership. Contributors do not gain editing rights.
