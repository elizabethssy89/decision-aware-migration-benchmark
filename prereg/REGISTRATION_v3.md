# v3 registration record

This file is not part of the v3 freeze (`prereg/FREEZE_v3.txt`); it records where and
when the frozen protocol was registered. Dates are UTC unless stated.

| | |
|---|---|
| Registry | OSF Registries |
| Registration | https://osf.io/szbr7 |
| Prior registration | v2, https://osf.io/e3rpy |
| Title | Does Complementary Targeting Add to Reconciliation? Real Parameters and Real Faults in Pricing-System Migrations (v3) |
| Template | Open-Ended Registration (started without an OSF project; files attached to the registration) |
| Contributors | Suying Song (sole author) |
| Licence | CC-BY 4.0 |
| Subjects | Software Engineering; Databases and Information Systems; Management Information Systems |
| Status | Embargoed. Approved by the author and shown as "Embargoed registration" on 2026-12-14 |
| Embargo ends | Set to 2028-11-29. The page shows "private until Tue Nov 28 2028", which appears to be the same date in a US time zone. The registration becomes public then, or earlier if the author ends the embargo |
| Exact registration timestamp | As shown on the OSF registration page; the registry's timestamp is authoritative |
| Frozen commit registered | `849b39d` (v3 freeze recorded 2026-12-14T16:46:17Z, 269 files) |
| Foreknowledge option chosen | "Authors have observed the data, but have not performed the proposed analyses." |

## Foreknowledge

The option above was chosen because some inputs that the analysis uses exist and have
been seen by the author: the public parameter series (`data/v3/public/`) and the G5
catalog of 8 faults (`faults/v3/G5.yaml`), which is why H6 is not tested (protocol
§5.2). An exploratory pilot (data seed 5699) set the sample size, the cap and the
budget model's chosen designs (protocol §10.1). The author also knows the v2 data and
results (protocol §§0, 13). At registration no confirmatory dataset (seeds 5601–5605)
had been built, no G1v3 fault drawn, no strategy run on any G1v3 or G5 fault, and no
confirmatory analysis performed. The registration summary states this.

## Files attached to the registration

Built from the frozen commit (`build/osf_v3/`, not tracked):

| File | SHA-256 |
|---|---|
| `preregistration_v3.md` | `10cbd16560ac352ff113f565dfcc6b51934274f3ab6469e1e9fa9cb5753d8c69` |
| `FREEZE_v3.txt` | `5fc8a11f98881cb2e49c3c2f802280ea5f917a0f003f13f15f438d4ba37634f7` |
| `repository_snapshot_849b39d.zip` (`git archive` of `849b39d`, no history) | `213ddff53441d7d480d6a2f1d9048e8b0bd5ae0e0205543191824b81b3e0b191` |
| `ai_use_statement.md` | `225a6c32ca66bfcc1ce8ee691e98abad38397d11aaa35cb5e310570faca895e8` |

To check a downloaded copy against this record:

    sha256sum preregistration_v3.md FREEZE_v3.txt repository_snapshot_849b39d.zip ai_use_statement.md

## Consequence

The start condition of the protocol is met: the frozen protocol is registered on OSF.
Confirmatory work may now begin, in the order of protocol §12, with
`python -m pdv.freeze verify-v3` run before each step:

1. generate data for seeds 5601–5605;
2. draw G1v3 faults with mutation seed 5650;
3. run G1v3 and G5;
4. run the analysis.

The registered protocol is not edited after registration. Deviations arising after
registration are logged in `prereg/DEVIATIONS_v3.md`, dated in UTC. That file is
created when the first deviation occurs, and the paper reports every entry.
