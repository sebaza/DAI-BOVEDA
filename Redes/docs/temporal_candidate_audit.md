# Candidate audit: temporal drift and label quality

**No promotion.** Refitting the T1 model without cohort year reduced overprediction in test and 2024 but worsened validation calibration. Correcting T2 scores improved Brier loss in all six evaluation terms without changing the risk ranking within a term. T5 has zero recorded academic events in large cohorts; that does not prove that no events occurred. The corrected T6 validation rule selects the program baseline, not Cox, for the primary outcome.

## Reproduce

From `Redes`, with local `DEV_*` configured, use the ML environment:

```powershell
$env:OPENBLAS_NUM_THREADS = '1'
$env:OMP_NUM_THREADS = '1'
foreach ($task in 't1','t2','t5') {
    .\.venv-ml\Scripts\python.exe -m evaluation.candidate_protocol --task $task --output "artefactos/temporal_audit_new/$task.json"
}
.\.venv-ml\Scripts\python.exe -m pytest tests/unit -q
```

The run uses a repeatable-read, read-only transaction. Each result file is new, aggregates only; existing paths are refused. For the measured results below see `artefactos/temporal_audit_20261130/{t1_final,t2,t5}.json`. Those files are intentionally local; T2 records the three input prediction archives' SHA-256 hashes. No served model, cached prediction or individual record is changed.

## T1: cohort-year ablation

Two logistic regressions trained from scratch, identical rows and preprocessing recipe, only the year feature removed in the candidate; the incumbent recipe selects C=0.03 on validation for both. Training: 11,247 observed episodes. E/O = predicted events divided by observed events; ideal is 1. Lower Brier is better.

| Population | Rows / events | AP: incumbent → candidate | E/O | Brier |
| --- | ---: | ---: | ---: | ---: |
| Validation, 2020–21 | 4,061 / 464 | .5007 → .5014 | .830 → .720 | .07416 → .07505 |
| Test, 2022–23 | 4,719 / 499 | .5371 → .5420 | 1.530 → 1.228 | .07166 → .06570 |
| Test, people absent from train | 4,511 / 480 | .5404 → .5450 | 1.525 → 1.225 | .07157 → .06571 |
| Observed 2024 cohort | 2,577 / 271 | .5384 → .5427 | 1.726 → 1.333 | .07631 → .06656 |

These are descriptive paired-sample results, not proof that the AP gain generalizes. The test was explored before and the later subset excludes unobserved outcomes. Freeze the candidate and confirm on a new, fully observed cohort before adoption.

### Label-maturity embargo (stronger temporal check)

The cohort split above is not a strictly prospective replay: some training and validation outcomes became known only after the next split's first prediction cut. In a second fit, retain a label only when its outcome horizon is **strictly earlier** than that next cut (`--task t1-embargo`). This leaves 9,014 training, 2,117 validation and 2,139 test episodes. On the retained 2022 test cohort, removing cohort year changes AP **.5893 → .5852**, E/O **.947 → 1.207**, and Brier **.06399 → .06515**. Thus the earlier apparent gain reverses under this stricter protocol; do **not** adopt the year-free model. Evidence: `artefactos/temporal_audit_20261130/t1_embargo.json`. This checks label availability for the compared splits, not every possible feature's point-in-time provenance.

## T2: same-semester calibration

Fit one intercept per target using scores and labels exclusively from the exact calendar semester one year earlier; if unavailable or single-class, abstain. Only score test and posterior semesters after base model validation. D127 archive key and registry must agree, IDs must match full split coverage uniquely. This is a retrospective result, conditional on previous-year labels being final when used.

| Target | Scored coverage | E/O before → after | Brier before → after |
| --- | ---: | ---: | ---: |
| 2023-I | 100% | .894 → 1.169 | .08034 → .08006 |
| 2023-II | 100% | .825 → 1.014 | .08585 → .08443 |
| 2024-I | 100% | .815 → .907 | .09884 → .09744 |
| 2024-II | 100% | .776 → .933 | .10047 → .09805 |
| 2025-I | 100% | .823 → 1.007 | .09924 → .09711 |
| 2025-II | 100% | .751 → .960 | .10245 → .09828 |

The six periods cover 335,986 attempts, not necessarily distinct students. E/O moved farther from 1 in 2023-I: the correction is not universally beneficial. Test prospectively; do not promise better within-semester ranking.

## T5 and T6: hold test outside selection

T5: replacing the test veto with validation-only selection retains `lr_umb` at both cuts in the saved D126 validation results. At k=2, 2019 has 0 academic events among 147 eliminations (2,203 rows); 2024 has 0 among 135 eliminations (2,555 rows, all with doubtful outcome horizons). Neither missing academic causes nor true zeros can be inferred from a false flag alone. Check institutional cause and effective dates before changing labels or publishing counts.

T6: candidate viability now uses train and validation event counts; test outcomes remain descriptive. Applying the validation-only selector to the stored 1,000-resample primary-outcome table at one year gives Cox profile minus program baseline AP = +.02395 (95% interval −.00036 to +.10328). The rule requires the whole interval above zero, so it keeps the baseline. This changes the benchmark recommendation, not the live model registry. The alternative enrollment-source sensitivity selects Cox; it does not supersede the primary source.
