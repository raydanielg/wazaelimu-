# Commerce RBAC

Permissions are registered in the Module 03 permission catalog and use its authorization service:

- `commerce.checkout.create`
- `commerce.checkout.cancel_own`
- `commerce.orders.read_own`
- `commerce.orders.read_admin`

Customer endpoints check the own-order permission and additionally constrain database queries by the authenticated customer. The `student_customer` baseline role receives checkout create/cancel and own-order read permissions. No administrator order-management API or manual payment confirmation operation is exposed.
