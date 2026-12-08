"""Print the markdown results table used in README.md from data/processed/s2_scenes.csv."""
import pandas as pd

d = pd.read_csv("data/processed/s2_scenes.csv", keep_default_na=False, na_values=[""])
s = pd.read_csv("data/sites.csv")[["site_id", "group", "lat", "lon"]]
d["hot"] = d["hot"].fillna(False).astype(bool)
d["plume"] = d["plume"].fillna(False).astype(bool)
rows = []
for sid, g in d.groupby("site_id"):
    a = g[g.assessable == True]  # noqa: E712
    rows.append(dict(site_id=sid, scenes=len(g), assessable=len(a), hot=int(a.hot.sum()), plume=int(a.plume.sum()),
                     top_reason=g[g.assessable != True].reason.value_counts().index[0] if (g.assessable != True).any() else ""))
t = s.merge(pd.DataFrame(rows), on="site_id")
t = t.sort_values(["group", "site_id"])
print("| Site | Group | Lat, Lon | S2 scenes | Assessable | Hot-spot scenes | Plume candidates |")
print("|---|---|---|---|---|---|---|")
for r in t.itertuples():
    print(f"| {r.site_id} | {r.group} | {r.lat:.3f}, {r.lon:.3f} | {r.scenes} | {r.assessable} | {r.hot} | {r.plume} |")
a = d[d.assessable == True]  # noqa: E712
print(f"\nTOTAL scenes {len(d)}, assessable {len(a)} ({100*len(a)/len(d):.1f}%), hot {int(a.hot.sum())}, plume {int(a.plume.sum())}")
print(d.reason.fillna('ok').value_counts().to_dict())
print("by group assessable/hot:", t.groupby('group')[['scenes','assessable','hot','plume']].sum().to_dict('index'))
