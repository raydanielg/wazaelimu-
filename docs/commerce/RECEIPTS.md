# Receipts

Commerce issues a durable receipt representation only when an order is confirmed paid, partially refunded, or refunded by a trusted payment projection. The receipt preserves customer-safe identity, line title/creator display, price, discount, total, currency, and order reference. It contains no payment credentials.

Current output is JSON and is explicitly labeled `purchase_receipt_not_tax_invoice`. PDF/document service integration and Module 10 storage are not implemented. Merchant-of-record, legal tax fields, and approved customer data remain product/legal/accounting decisions.
