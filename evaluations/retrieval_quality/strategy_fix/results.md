# Safe retrieval strategy configuration

| Split | Cases | Baseline hits | Experimental hits | Baseline ms | Experimental ms |
|---|---:|---:|---:|---:|---:|
| development | 5 | 2 | 4 | 485.7 | 613.9 |
| held_out | 16 | 10 | 7 | 494.8 | 619.2 |
| all | 21 | 12 | 11 | 492.6 | 617.9 |

Same original21cases/unchanged chunk-ID anchor definition and split; not semantic relevance.
Baseline preserves original rank/top-k/excerpt placement but retains unrelated/uncertain evidence guards.
Caches warmed before timing; alternating strategy order, one trial per case. Descriptive CPU timing, not production benchmark.
No held-out tuning; old historical reports and baselines remain unchanged.

All emitted citations independently verified; mandatory human review/no-decision preserved. See results.json for abstentions and case references. No paid API calls.
