import pandas as pd, numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
from sklearn.metrics import confusion_matrix, average_precision_score

from pathlib import Path
d = pd.read_csv(Path(__file__).with_name('sunamganj_combined_2000_2025.csv'),
                parse_dates=['date']).set_index('date')
r, q = d.rain_mm, d.river_discharge_m3s

thr = q[:'2017-12-31'].quantile(0.90)
X = pd.DataFrame({'q': q, 'q_change1': q.diff(1), 'q_change3': q.diff(3),
                  'rain1': r, 'rain3': r.rolling(3).sum(), 'rain7': r.rolling(7).sum()})
nxt = pd.concat([q.shift(-1), q.shift(-2)], axis=1)
y = (nxt.max(axis=1) > thr).astype(float).where(nxt.notna().all(axis=1))
ok = X.notna().all(axis=1) & y.notna()
tr = ok & (d.index <= '2017-12-29'); te = ok & (d.index >= '2018-01-01')
m = make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000)).fit(X[tr], y[tr])
pred = pd.Series((m.predict_proba(X[te])[:, 1] >= 0.5).astype(int), index=X[te].index)
prob = m.predict_proba(X[te])[:, 1]
base = (X.q[te] > thr).astype(int); t = y[te].astype(int); low = X.q[te] <= thr
cross = (q > thr) & (q.shift(1) <= thr)
print(f'threshold {thr:.2f}')
print('positives train', int(y[tr].sum()), int(tr.sum()), 'test', int(t.sum()), int(te.sum()))
print('test days above by year', (q['2018':] > thr).groupby(q['2018':].index.year).sum().to_dict())
print('test crossings by year', cross['2018':].groupby(cross['2018':].index.year).sum().to_dict())
for name, p in [('model', pred), ('baseline', base)]:
    for sub, mask in [('all', slice(None)), ('not-yet-high', low)]:
        tn, fp, fn, tp = confusion_matrix(t[mask], p[mask], labels=[0, 1]).ravel()
        print(f'{name} {sub}: TP={tp} FP={fp} FN={fn} TN={tn} precision={tp/(tp+fp) if tp+fp else float("nan"):.3f} recall={tp/(tp+fn) if tp+fn else float("nan"):.3f}')
    days = [c for c in cross['2018':][cross['2018':]].index if c - pd.Timedelta(days=2) >= pd.Timestamp('2018-01-01')]
    hit = sum(any(p.get(c - pd.Timedelta(days=k), 0) == 1 and q[c - pd.Timedelta(days=k)] <= thr for k in (1, 2)) for c in days)
    print(f'{name} crossings warned in advance: {hit}/{len(days)}')
print('AP model', round(average_precision_score(t, prob), 3), 'AP raw discharge', round(average_precision_score(t, X.q[te]), 3))

# Extra check (added after seeing the first results): warn when today's discharge exceeds a LOWER cut-off,
# with the cut-off chosen on training years only so it raises as many training alarms as the model does.
n_alarm = int((m.predict_proba(X[tr])[:, 1] >= 0.5).sum())
cut = np.sort(X.q[tr].values)[::-1][n_alarm - 1]
sb = (X.q[te] >= cut).astype(int)
print(f'--- simple lower cut-off {cut:.2f}')
for sub, mask in [('all', slice(None)), ('not-yet-high', low)]:
    tn, fp, fn, tp = confusion_matrix(t[mask], sb[mask], labels=[0, 1]).ravel()
    print(sub, f'TP={tp} FP={fp} FN={fn} TN={tn}')
days = list(cross['2018':][cross['2018':]].index)
print('crossings', sum(any(sb.get(c - pd.Timedelta(days=k), 0) == 1 and q[c - pd.Timedelta(days=k)] <= thr for k in (1, 2)) for c in days), '/', len(days))
