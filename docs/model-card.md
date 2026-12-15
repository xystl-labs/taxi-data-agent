# Daily revenue trend model card

The target is whether A(T) exceeds A(T-1), predicted before day T. Ties are Decreasing; missing amounts do not generate labels. Encoding is fixed: Decreasing=0, Increasing=1.

## Protocol

Features are revenue at T-1/T-2/T-7, trend at T-1/T-7, the complete preceding seven-day mean, weekday, and month. Eight days of history are required, so model samples begin on day nine; Gold retains every date.

- Training: 2025-01-09 through 2025-12-31, 357 days.
- Tuning fit: through 2025-09-30, 265 days; validation: 2025-10-01 through 2025-12-31, 92 days.
- Final test: 2026-01-01 through 2026-05-31, 151 days.
- Depths 3, 5, and 7 are compared by validation macro-F1, preferring shallower trees on ties. Depth 7 was selected and refit on the full training period.
- Depth 5 is the prespecified coursework baseline, retained independently rather than selected after inspecting test results.

Encoders are fit only on their respective training data. Same-day revenue, the current label, and future values are excluded from inputs. Prior actuals within the test period support rolling one-day prediction, not a January forecast of all 151 future days. Without arrival timestamps, real-time feature availability cannot be proven.

## Final test results

| Model | Accuracy | Macro-F1 |
| --- | ---: | ---: |
| Fixed decision tree, depth 5 | 85.43% | 0.8538 |
| Validation-selected tree, depth 7 | 78.81% | 0.7873 |
| Training majority class | 49.67% | 0.3319 |
| Previous-day trend | 60.93% | 0.6092 |
| Previous-week trend | 76.82% | 0.7680 |

Precision, recall, class support, and all confusion matrices are in [validation-summary.json](validation-summary.json). Zero-denominator metrics are reported as zero with support counts.

Fixed-baseline confusion matrix, actual rows and predicted columns, ordered Decreasing/Increasing:

```text
[[69,  6],
 [16, 60]]
```

The fixed tree correctly classified 129 days and missed 22. Its accuracy exceeds the previous-week baseline by 8.61 percentage points on this holdout. The selected tree underperformed, illustrating instability in this single validation window. Neither statistical significance nor performance on other periods is established.

## Assignment reference and limitations

A separate date-filter-only, raw-double aggregation with the original depth-5 features reproduced 129/151. Matching aggregate metrics does not prove unchanged daily amounts or identical predictions after cleaning.

There is one final chronological holdout, without multiple rolling backtests, arrival-delay simulation, or a business-impact experiment. Heuristic anomaly scores have no labeled ground truth; anomaly-detection accuracy is not claimed. Observed trips do not guarantee complete source delivery.

Further model tuning should use a predefined new validation protocol or new unseen data rather than repeatedly optimizing against this test period.
