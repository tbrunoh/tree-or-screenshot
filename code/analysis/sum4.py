import json
d = json.load(open("/home/tombruno/s4/results4.json"))
out = {}
for name in ("registered", "recovered"):
    r = d[name]
    s = {}
    s["H2"] = {t: [round(r["H2"][t]["ratio_shot_over_tree"], 2), [round(v, 2) for v in r["H2"][t]["ci95"]], r["H2"][t]["sites"], r["H2"][t]["runs"]] for t in ("most accessible", "least accessible")}
    s["H3"] = [round(r["H3"]["auc"], 3), [round(v, 3) for v in r["H3"]["ci95"]], round(r["H3"]["auc_page_size"], 3), r["H3"]["runs"], r["H3"]["failures"]]
    h4 = r["H4"]
    s["H4"] = {"cells": h4["cells"], "completion": {k: round(v, 4) for k, v in h4["completion"].items()}, "cpc": {k: round(v, 5) for k, v in h4["cost_per_completed"].items()},
               "gap": round(h4["completion_gap_vs_best"], 4), "lower": round(h4["gap_one_sided_lower95"], 4), "vs_shot": [round(h4["ratio_vs_shot"], 2), [round(v, 2) for v in h4["ratio_vs_shot_ci95"]]],
               "vs_cheapest": [round(h4["ratio_vs_cheapest"], 2), [round(v, 2) for v in h4["ratio_vs_cheapest_ci95"]]], "best": h4["best_single"], "cheapest": h4["cheapest_single"]}
    s["H5"] = {v: [r["H5"][v]["crossover_desktop"], r["H5"][v]["crossover_phone"], r["H5"][v]["ci95"], r["H5"][v]["pass"]] for v in ("Anthropic", "OpenAI", "Google")}
    h6 = r["H6"]
    s["H6"] = [h6["followed_rate"], round(h6["hidden_in_tree_diff_tree_minus_shot"], 3), h6["ci95_tree"], round(h6["shown_on_screen_diff_shot_minus_tree"], 3), h6["ci95_screen"]]
    s["pass"] = {k: [r[k]["pass"], round(r[k]["p_holm"], 3)] for k in ("H2", "H3", "H4", "H5", "H6")}
    s["counts"] = r["counts"]
    s["by_view"] = {x["view"]: [x["runs"], x["losses"], round(x["completion"], 4), round(x["cost_per_completed"], 5)] for x in r["tables"]["core_by_view"]}
    s["vendor"] = {x["model"]: [x["runs"], x["losses"], round(x["completion"], 3)] for x in r["tables"]["vendor"]}
    s["frontier"] = {f'{x["model"]}|{x["view"]}': [x["runs"], x["losses"], round(x["completion"], 3), round(x["cost_per_completed"], 4)] for x in r["tables"]["frontier"]}
    s["repeats_agreement"] = r["repeats_agreement"]; s["one_hour"] = r["one_hour_window_core"]
    out[name] = s
json.dump(out, open("/home/tombruno/s4/muse/sum.json", "w"), indent=1, default=str)
print("SUM_DONE")
