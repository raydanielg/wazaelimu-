# Discounts and Coupons

`DiscountCampaign`, `Coupon`, and `CouponRedemption` persistence is present for future use. Campaigns start in `draft`; coupons start `inactive`; an active campaign must have an approver and approval timestamp; a coupon can only be active against an active campaign. Percentage values above 100 and invalid windows are rejected.

No discount is currently evaluated in pricing, no coupon is accepted by the API, and no redemption limits are consumed. This avoids silently activating unapproved promotions. Before enabling discounts, implement campaign eligibility evaluation, transactional/concurrency-safe reservation and redemption, per-customer limits, rate limits for invalid codes, and reversals on approved refund/cancellation policies.
