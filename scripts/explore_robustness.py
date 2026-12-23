"""Post hoc exploratory robustness checks (added 2026-12-16, after the v2 and v3 results;
not registered). Leave-one-operator-out, equal weight per operator family and other
incidence-stratum weights for the primary estimates, plus the pooled Cov(s, r) and its
within/between-stratum split. Output: results/exploratory_robustness.json.
"""
import sys, json, numpy as np, pandas as pd
from scipy import stats
def ws(obs, cls):
    st = obs.fault_id.map(cls); n_s = obs.groupby('fault_id').seed.transform('size')
    nf = st.map({c: obs[st == c].fault_id.nunique() for c in ('low','high')})
    w = (0.5/nf/n_s).to_numpy(); return w/w.sum()
def strat(x, s):
    lo, hi = x[s=='low'], x[s=='high']
    est = .5*lo.mean()+.5*hi.mean(); a, b = lo.var(ddof=1)/(4*len(lo)), hi.var(ddof=1)/(4*len(hi))
    se = np.sqrt(a+b); df = (a+b)**2/(a*a/(len(lo)-1)+b*b/(len(hi)-1))
    t = stats.t.ppf(.975, df); 
    tost = max(stats.t.sf((est+0.02)/se, df), stats.t.cdf((est-0.02)/se, df))
    return dict(est=round(est,4), ci=[round(est-t*se,4), round(est+t*se,4)], n=len(x), tost_p=float(f"{tost:.3g}"))
out = {}
for study, d, tgt in [('v2','results/v2/G1','S3'),('v3','results/v3/G1v3','S3c')]:
    obs = pd.read_csv(f'{d}/strategy_observations.csv')
    fa = pd.read_csv(f'{d}/faults.csv')
    if 'incidence_class' in fa and 'use' in fa: fa = fa[fa.use.isin(['low','high'])] if fa.use.isin(['low','high']).any() else fa
    pf = pd.read_csv(f'{d}/per_fault.csv')
    cls = pf.set_index('fault_id').incidence_class
    op = pf.set_index('fault_id').operator
    obs = obs[obs.fault_id.isin(cls.index)].reset_index(drop=True)
    w = ws(obs, cls); s = obs.S1.astype(float).to_numpy(); r = obs.S2b_exact_50.to_numpy()
    t3 = obs['S3_50'].astype(float).to_numpy()
    pi = (w*s).sum(); rbar = (w*r).sum()
    cov_sr = (w*(s-pi)*(r-rbar)).sum()
    # within / between strata
    st = obs.fault_id.map(cls).to_numpy(); within = between = 0
    for c in ('low','high'):
        m = st==c; wc = w[m].sum(); ps = (w[m]*s[m]).sum()/wc; pr = (w[m]*r[m]).sum()/wc
        within += (w[m]*(s[m]-ps)*(r[m]-pr)).sum(); between += wc*(ps-pi)*(pr-rbar)
    cov_st = (w*(s-pi)*(t3-(w*t3).sum())).sum()
    res = dict(pi=round(pi,4), mean_miss_prob=round(1-pi,4),
               faultlevel_missed=int((obs.groupby('fault_id').S1.mean()<0.5).sum()), n_faults=int(cls.size),
               cov_s_r=round(cov_sr,5), within=round(within,5), between=round(between,5), cov_s_t3=round(cov_st,5))
    # primary delta per fault
    obs['dl'] = obs[f'S1or{tgt}_50'] - obs['S1orS2b_50']
    f = obs.groupby('fault_id').dl.mean(); f = pd.DataFrame({'dl': f, 'cls': cls.reindex(f.index), 'op': op.reindex(f.index)})
    res['primary'] = strat(f.dl.to_numpy(), f.cls.to_numpy())
    res['op_counts'] = f.op.value_counts().to_dict()
    res['leave_one_operator_out'] = {o: strat(f[f.op!=o].dl.to_numpy(), f[f.op!=o].cls.to_numpy()) for o in f.op.value_counts().index[:2]}
    res['by_operator_mean'] = f.groupby('op').dl.mean().round(4).to_dict()
    # equal weight per operator family (within each, stratum halves)
    fam = f.op.where(f.op.isin(f.op.value_counts().index[:2]), 'other')
    res['equal_weight_by_family'] = round(float(f.groupby(fam).dl.mean().mean()),4)
    res['by_family_mean'] = f.groupby(fam).dl.mean().round(4).to_dict()
    # stratum weights sensitivity
    lo, hi = f.dl[f.cls=='low'].mean(), f.dl[f.cls=='high'].mean()
    res['low_share_sensitivity'] = {str(a): round(a*lo+(1-a)*hi,4) for a in (0.25,0.5,0.75)}
    if study == 'v3':
        tc = obs.S3c_50.astype(float).to_numpy()
        num = (w*(1-s)*(tc-t3)).sum(); res['H4_consistent_ratio'] = round(num/(1-pi),4)
    out[study] = res
import pathlib
pathlib.Path("results/exploratory_robustness.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
print(json.dumps(out, indent=1))
