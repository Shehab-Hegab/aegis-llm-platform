# Routing algorithm

## Phase 1 — eligibility (hard constraints)

The policy engine produces `eligible_model_ids`. A model is rejected if any of
these is true: disabled, unapproved, unhealthy, classification not allowed,
environment not allowed for the classification, region mismatch, task not
supported, capability tier below requirement, tenant model not allowed, missing
restricted-approval tag. Cost and latency are **not** consulted in this phase.

## Phase 2 — scoring (soft preferences)

For the eligible set:

```
effective_cost = (input_cost_per_1k + output_cost_per_1k) / 2
norm_cost      = (effective_cost - min_cost) / (max_cost - min_cost)   # 0 is cheapest
norm_latency   = tier_value(tier)        # low=0.20, medium=0.50, high=0.90
norm_capability= capability_tier / max_capability_tier
capacity_penalty = 1 - available_ratio   # available_ratio defaults to 1.0
score = 1 - (w_cost*norm_cost + w_latency*norm_latency
             + w_capacity*capacity_penalty + w_capability*norm_capability)
```

Higher score is better. Weights default to cost 0.35, latency 0.30, capacity
0.15, capability 0.20, normalised to sum to 1. A larger model is penalised
slightly via `norm_capability` so that "balanced" prefers a right-sized model;
over-provisioning is reported separately as `over_provision_penalty`.

## Strategies

| Strategy | Selection rule |
| --- | --- |
| `lowest_cost` | ascending illustrative cost, then `model_id` |
| `lowest_latency` | ascending latency tier value, then `model_id` |
| `highest_capability` | descending capability tier, then `model_id` |
| `balanced` | descending weighted score, then `model_id` |
| `capacity_aware` | descending available ratio, then score |
| `explicit` | only the client-requested approved model (still policy-filtered) |

## Decision flowchart

```mermaid
flowchart TD
    A[Request] --> B{Class known & tenant allowed?}
    B -- no --> D[deny: INVALID_CLASS / TENANT_CLASS_DENIED]
    B -- yes --> C{Region allowed for tenant?}
    C -- no --> D2[deny: REGION_DENIED]
    C -- yes --> E[Filter registry: approved, enabled, healthy]
    E --> F{Class allows environment & model regions?}
    F -- no --> R[Reject candidate with reason code]
    F -- yes --> G{Task + capability satisfied?}
    G -- no --> R
    G -- yes --> H{Residency tag satisfied?}
    H -- no --> R
    H -- yes --> I[Add to eligible set]
    I --> J{Any eligible?}
    J -- no --> K[deny: NO_ELIGIBLE_MODEL / fail closed]
    J -- yes --> L[Phase 2 scoring + strategy]
    L --> M[Selected model + explanation]
```

Deterministic tests exist for all six strategies and for the invariant that
cost cannot override residency (`tests/test_routing.py`).