# Module 05 Open Product Decisions

These decisions must not be invented by engineering. Module 05 implements policy/configuration seams and safe defaults; production values require product/legal approval.

| Decision | Required owner input | Engineering treatment |
|---|---|---|
| Who may become a creator? | Approved creator eligibility policy | Configurable `creators.eligibility` policy; safe default requires active account and verified email or phone. |
| Which documents are required? | Approved verification policy | Configurable `creators.verification_requirements`; no legal/document requirements are fabricated. |
| Who may become a publisher? | Approved business policy | Configurable `publishers.eligibility`; active verified account required by default. |
| Creator approval workflow | Product approval policy | Manual admin/reviewer approval is mandatory in the initial workflow. |
| Creator agreement | Approved legal document | Agreement versions must be explicitly published with content hash; no legal text is seeded or fabricated. |
| Publisher agreement | Approved legal document | Same controlled version/hash workflow as creator agreements. |
| KYC provider | Product/vendor decision | Provider-independent adapter boundary only; no provider is claimed operational. |
| Payout configuration | Finance/payment owner | Nullable external `payout_profile_reference` only; no wallet, payout or credential implementation. |
| Publisher legal organization | Module 06 integration decision | Optional external `organization_reference`; no duplicate organization registry. |

## Safe production posture

Until these decisions are resolved, deployment must keep creator/publisher activation disabled or operate only under explicitly approved manual policy configuration. Missing required agreements or verification policy must fail closed.
