# v2 registration record

This file is not part of the v2 freeze (`prereg/FREEZE_v2.txt`); it records where and
when the frozen protocol was registered. Dates are UTC.

| | |
|---|---|
| Registry | OSF Registries |
| Registration | https://osf.io/e3rpy |
| Title | Does Quote Sampling Add to Reconciliation? A Pre-Registered Benchmark … in Pricing-System Migrations (v2) |
| Template | Open-Ended Registration |
| Licence | CC-BY 4.0 |
| Status | Embargoed. Approved by the author and shown as "Embargoed registration" on 2026-11-23 |
| Embargo ends | 2028-11-29. The registration becomes public then, or earlier if the author ends the embargo |
| Exact registration timestamp | As shown on the OSF registration page; the registry's timestamp is authoritative |
| Frozen commit registered | `cdf14e6` (v2 freeze recorded 2026-11-15T05:41:10Z) |
| Foreknowledge option chosen | "Authors have observed the data, but have not performed the proposed analyses." (Seed 540 is the v1 dataset; see protocol §0 and the registration summary.) |

## Files attached to the registration

Built from the frozen commit (`build/osf/`, not tracked):

| File | SHA-256 |
|---|---|
| `preregistration_v2.md` | `d277648b5ea313d070e91114b06e6018dbaca66c94c5c502fa21197b4dea9d05`, equal to its entry in `FREEZE_v2.txt` |
| `FREEZE_v2.txt` | `c736bad1fc6315e9ce9d55da1a7a4ce151647057e7d02f738664ee34b28deb6c` |
| `repository_snapshot_cdf14e6.zip` (`git archive` of `cdf14e6`, no history) | `82ac1331c64d9df023ba34fbc645b6b3c950eb36bab284944a0a7364c0f14c4a` |
| `ai_use_statement.md`, as committed in `6f47a6d` | `225a6c32ca66bfcc1ce8ee691e98abad38397d11aaa35cb5e310570faca895e8` |

To check a downloaded copy against this record:

    sha256sum preregistration_v2.md FREEZE_v2.txt repository_snapshot_cdf14e6.zip

## Consequence

The start condition of the protocol is met: the frozen protocol is registered on OSF.
Confirmatory work may now begin, in the order of §12 step 8:

1. generate data for seeds 5401–5404;
2. draw G1 faults with mutation seed 5450, n = 400, cap 3,000;
3. run G2 and G4;
4. run the §8 analysis.

The registered protocol is not edited after registration: editing §13 would change the
hash of a frozen file. Deviations arising after registration are therefore logged in
`prereg/DEVIATIONS_v2.md`, dated in UTC, as the continuation of §13. That file is
created when the first deviation occurs, and the paper reports every entry.
