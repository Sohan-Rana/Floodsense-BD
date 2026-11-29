# Experimental high river-flow risk model (Sunamganj)

An experimental 48-hour high river-flow risk model using modelled data.
**It is not an official flood warning.**

- Data: Open-Meteo Historical Weather API (daily rain) and Flood API (daily river discharge), 2000-2025.
  Check the current terms and attribution requirements: https://open-meteo.com/
- Train: 2000-2017. Test: 2018-2025.
- Threshold: 90th percentile of training discharge (1369.88 m3/s). This is not an official danger level.
- Target: discharge above the threshold on either of the next two days.

## Test results

| Measure | Model | Persistence rule |
|---|---|---|
| Positive days detected (of 119) | 108 | 105 |
| False-alarm days | 5 | 7 |
| Positive days detected while flow was not yet high (of 14) | 7 | 0 |
| False-alarm days while flow was not yet high | 3 | 0 |
| New crossings warned in advance (of 7) | 6 | 0 |

## Limitations
- Only 7 new crossings in the test period.
- Average precision: model 0.938, today's discharge alone 0.941.
- 86 of the days above the threshold were in 2024.
- Discharge is modelled, not gauge-measured. Real-time operation has not been tested.
- A lower cut-off rule, chosen on training data and added after the first results, matched the persistence rule.

## Run
```
pip install pandas numpy scikit-learn
python high_flow_model.py
```

## Data attribution
Weather and river discharge data by [Open-Meteo.com](https://open-meteo.com/), licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Changes: rain and discharge series were merged by date and columns were renamed.
Upstream sources include GloFAS (Copernicus Emergency Management Service) and Copernicus Climate Change Service reanalysis; their own terms also apply.
See https://open-meteo.com/en/licence
