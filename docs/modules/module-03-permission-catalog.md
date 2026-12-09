# Module 03 Permission Catalog

Generated from the actual seeded RBAC registry.

## Permissions

| Permission code | Module | Resource | Action | Sensitive | MFA | Recent auth |
|---|---|---|---|---:|---:|---:|
| `access.approvals.approve` | `access_control` | `approvals` | `approve` | yes | yes | yes |
| `access.approvals.list` | `access_control` | `approvals` | `list` | no | no | no |
| `access.approvals.reject` | `access_control` | `approvals` | `reject` | yes | yes | yes |
| `access.approvals.view` | `access_control` | `approvals` | `view` | no | no | no |
| `access.assignments.assign` | `access_control` | `assignments` | `assign` | yes | no | yes |
| `access.assignments.list` | `access_control` | `assignments` | `list` | no | no | no |
| `access.assignments.restore` | `access_control` | `assignments` | `restore` | yes | no | no |
| `access.assignments.revoke` | `access_control` | `assignments` | `revoke` | yes | no | yes |
| `access.assignments.suspend` | `access_control` | `assignments` | `suspend` | yes | no | no |
| `access.assignments.view` | `access_control` | `assignments` | `view` | no | no | no |
| `access.audit.list` | `access_control` | `audit` | `list` | yes | no | no |
| `access.audit.view` | `access_control` | `audit` | `view` | yes | no | no |
| `access.permissions.list` | `access_control` | `permissions` | `list` | no | no | no |
| `access.permissions.manage` | `access_control` | `permissions` | `manage` | yes | yes | yes |
| `access.permissions.register` | `access_control` | `permissions` | `create` | yes | yes | yes |
| `access.permissions.verify` | `access_control` | `permissions` | `audit` | no | no | no |
| `access.permissions.view` | `access_control` | `permissions` | `view` | no | no | no |
| `access.privileged_roles.assign` | `access_control` | `privileged_roles` | `assign` | yes | yes | yes |
| `access.roles.activate` | `access_control` | `roles` | `restore` | yes | no | no |
| `access.roles.assign` | `access_control` | `role_permissions` | `assign` | yes | yes | yes |
| `access.roles.audit` | `access_control` | `roles` | `audit` | no | no | no |
| `access.roles.clone` | `access_control` | `roles` | `create` | yes | no | no |
| `access.roles.create` | `access_control` | `roles` | `create` | yes | no | no |
| `access.roles.deactivate` | `access_control` | `roles` | `suspend` | yes | no | no |
| `access.roles.list` | `access_control` | `roles` | `list` | no | no | no |
| `access.roles.revoke` | `access_control` | `role_permissions` | `revoke` | yes | yes | yes |
| `access.roles.update` | `access_control` | `roles` | `update` | yes | no | no |
| `access.roles.view` | `access_control` | `roles` | `view` | no | no | no |
| `access.scopes.list` | `access_control` | `scopes` | `list` | no | no | no |
| `access.scopes.register` | `access_control` | `scopes` | `create` | yes | no | no |
| `access.scopes.view` | `access_control` | `scopes` | `view` | no | no | no |
| `content.analytics.view` | `content` | `analytics` | `view` | no | no | no |
| `content.categories.manage` | `content` | `categories` | `manage` | no | no | no |
| `content.own_resources.create` | `content` | `own_resources` | `create` | no | no | no |
| `content.own_resources.delete` | `content` | `own_resources` | `delete` | no | no | no |
| `content.own_resources.submit` | `content` | `own_resources` | `publish` | no | no | no |
| `content.own_resources.update` | `content` | `own_resources` | `update` | no | no | no |
| `content.own_resources.view` | `content` | `own_resources` | `view` | no | no | no |
| `content.policies.manage` | `content` | `policies` | `manage` | yes | no | no |
| `content.resources.approve` | `content` | `resources` | `approve` | yes | no | no |
| `content.resources.publish` | `content` | `resources` | `publish` | yes | no | no |
| `content.resources.reject` | `content` | `resources` | `reject` | yes | no | no |
| `content.resources.suspend` | `content` | `resources` | `suspend` | yes | no | no |
| `content.resources.view` | `content` | `resources` | `view` | no | no | no |
| `creator.earnings.view` | `creator` | `earnings` | `view` | no | no | no |
| `creator.payouts.create` | `creator` | `payouts` | `create` | no | no | no |
| `creator.sales.view` | `creator` | `sales` | `view` | no | no | no |
| `finance.commission.configure` | `finance` | `commission` | `configure` | yes | yes | yes |
| `finance.ledger.reconcile` | `finance` | `ledger` | `reconcile` | yes | yes | yes |
| `finance.ledger.view` | `finance` | `ledger` | `view` | yes | no | no |
| `finance.payouts.approve` | `finance` | `payouts` | `approve` | yes | yes | yes |
| `finance.payouts.review` | `finance` | `payouts` | `view` | yes | no | no |
| `finance.refunds.approve` | `finance` | `refunds` | `approve` | yes | yes | yes |
| `finance.refunds.review` | `finance` | `refunds` | `view` | yes | no | no |
| `finance.reports.export` | `finance` | `reports` | `export` | yes | yes | no |
| `identity.settings.manage` | `identity` | `settings` | `manage` | no | no | no |
| `learning.activity.track` | `learning` | `activity` | `track` | no | no | no |
| `library.own.view` | `library` | `own` | `view` | no | no | no |
| `marketplace.orders.cancel` | `marketplace` | `orders` | `cancel` | no | no | no |
| `marketplace.orders.create` | `marketplace` | `orders` | `create` | no | no | no |
| `marketplace.resources.view` | `marketplace` | `resources` | `view` | no | no | no |
| `moderation.decisions.record` | `moderation` | `decisions` | `create` | no | no | no |
| `moderation.queue.view` | `moderation` | `queue` | `view` | no | no | no |
| `operations.operations.manage` | `operations` | `operations` | `manage` | yes | no | no |
| `platform.settings.manage` | `platform` | `settings` | `manage` | yes | yes | yes |
| `ratings.ratings.create` | `ratings` | `ratings` | `create` | no | no | no |
| `reporting.reports.view` | `reporting` | `reports` | `view` | no | no | no |
| `support.requests.create` | `support` | `requests` | `create` | no | no | no |
| `users.users.manage` | `users` | `users` | `manage` | yes | no | no |

## Role-permission matrix

### `student_customer` — Student / Customer

- Type: `system`
- Privileged: no
- MFA required: no
- Recent authentication required: no

- `identity.settings.manage`
- `learning.activity.track`
- `library.own.view`
- `marketplace.orders.cancel`
- `marketplace.orders.create`
- `marketplace.resources.view`
- `ratings.ratings.create`
- `support.requests.create`

### `creator` — Creator

- Type: `system`
- Privileged: no
- MFA required: no
- Recent authentication required: no

- `content.analytics.view`
- `content.own_resources.create`
- `content.own_resources.delete`
- `content.own_resources.submit`
- `content.own_resources.update`
- `content.own_resources.view`
- `creator.earnings.view`
- `creator.payouts.create`
- `creator.sales.view`
- `identity.settings.manage`
- `learning.activity.track`
- `library.own.view`
- `marketplace.orders.cancel`
- `marketplace.orders.create`
- `marketplace.resources.view`
- `ratings.ratings.create`
- `support.requests.create`

### `reviewer_moderator` — Reviewer / Moderator

- Type: `system`
- Privileged: yes
- MFA required: no
- Recent authentication required: no

- `content.resources.approve`
- `content.resources.reject`
- `content.resources.view`
- `identity.settings.manage`
- `learning.activity.track`
- `library.own.view`
- `marketplace.orders.cancel`
- `marketplace.orders.create`
- `marketplace.resources.view`
- `moderation.decisions.record`
- `moderation.queue.view`
- `ratings.ratings.create`
- `support.requests.create`

### `finance_officer` — Finance Officer

- Type: `system`
- Privileged: yes
- MFA required: yes
- Recent authentication required: no

- `finance.ledger.reconcile`
- `finance.ledger.view`
- `finance.payouts.approve`
- `finance.payouts.review`
- `finance.refunds.approve`
- `finance.refunds.review`
- `finance.reports.export`
- `identity.settings.manage`
- `learning.activity.track`
- `library.own.view`
- `marketplace.orders.cancel`
- `marketplace.orders.create`
- `marketplace.resources.view`
- `ratings.ratings.create`
- `support.requests.create`

### `administrator` — Administrator

- Type: `system`
- Privileged: yes
- MFA required: yes
- Recent authentication required: yes

- `access.assignments.assign`
- `access.assignments.list`
- `access.assignments.restore`
- `access.assignments.revoke`
- `access.assignments.suspend`
- `access.assignments.view`
- `access.audit.list`
- `access.audit.view`
- `access.permissions.list`
- `access.permissions.verify`
- `access.permissions.view`
- `access.roles.activate`
- `access.roles.assign`
- `access.roles.audit`
- `access.roles.clone`
- `access.roles.create`
- `access.roles.deactivate`
- `access.roles.list`
- `access.roles.revoke`
- `access.roles.update`
- `access.roles.view`
- `access.scopes.list`
- `access.scopes.view`
- `content.categories.manage`
- `content.policies.manage`
- `finance.commission.configure`
- `finance.refunds.approve`
- `identity.settings.manage`
- `learning.activity.track`
- `library.own.view`
- `marketplace.orders.cancel`
- `marketplace.orders.create`
- `marketplace.resources.view`
- `operations.operations.manage`
- `platform.settings.manage`
- `ratings.ratings.create`
- `reporting.reports.view`
- `support.requests.create`
- `users.users.manage`

### `super_administrator` — Super Administrator

- Type: `system`
- Privileged: yes
- MFA required: yes
- Recent authentication required: yes

- `access.approvals.approve`
- `access.approvals.list`
- `access.approvals.reject`
- `access.approvals.view`
- `access.assignments.assign`
- `access.assignments.list`
- `access.assignments.restore`
- `access.assignments.revoke`
- `access.assignments.suspend`
- `access.assignments.view`
- `access.audit.list`
- `access.audit.view`
- `access.permissions.list`
- `access.permissions.manage`
- `access.permissions.register`
- `access.permissions.verify`
- `access.permissions.view`
- `access.privileged_roles.assign`
- `access.roles.activate`
- `access.roles.assign`
- `access.roles.audit`
- `access.roles.clone`
- `access.roles.create`
- `access.roles.deactivate`
- `access.roles.list`
- `access.roles.revoke`
- `access.roles.update`
- `access.roles.view`
- `access.scopes.list`
- `access.scopes.register`
- `access.scopes.view`
- `content.analytics.view`
- `content.categories.manage`
- `content.own_resources.create`
- `content.own_resources.delete`
- `content.own_resources.submit`
- `content.own_resources.update`
- `content.own_resources.view`
- `content.policies.manage`
- `content.resources.approve`
- `content.resources.publish`
- `content.resources.reject`
- `content.resources.suspend`
- `content.resources.view`
- `creator.earnings.view`
- `creator.payouts.create`
- `creator.sales.view`
- `finance.commission.configure`
- `finance.ledger.reconcile`
- `finance.ledger.view`
- `finance.payouts.approve`
- `finance.payouts.review`
- `finance.refunds.approve`
- `finance.refunds.review`
- `finance.reports.export`
- `identity.settings.manage`
- `learning.activity.track`
- `library.own.view`
- `marketplace.orders.cancel`
- `marketplace.orders.create`
- `marketplace.resources.view`
- `moderation.decisions.record`
- `moderation.queue.view`
- `operations.operations.manage`
- `platform.settings.manage`
- `ratings.ratings.create`
- `reporting.reports.view`
- `support.requests.create`
- `users.users.manage`
