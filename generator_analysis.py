#!/usr/bin/env python3
"""
Generator optimization: standalone analysis (standard library only).

Run:  python3 generator_analysis.py

What it does
  1. Computes expected soil pairs per cycle for every generator (rule R1).
  2. Evaluates every legal 2-upgrade pair for every generator and ranks them.
  3. Prints totals for N generators, the spread-vs-X break-even, and a
     sjes check for mixed setups.

Model summary
  * output/s = (value per cycle) * (speed multiplier) / (cycle seconds)
  * speed bonuses add first: 1 + 0.25 (pc, fw, inf) + 0.35 (fuel)
    + 0.20 per flycatch + 0.15 per berb + 0.05 extra fuel (where it applies)
    + crystal (animals only)
  * global value multiplier 0.7 on every item, unless upgrade X exempts it
  * soil (max 1 per generator): per pair 1 sulph (10, exempt under X) and
    1 frag (1, never exempt); pairs per cycle = ceil(main item count / 2)
  * spread: 10% chance of a dia (value 8, exempt under X) per generator item;
    soil items do not roll spread, spread dias do not create soil items
"""

import itertools
import math

# ----------------------------------------------------------------------------
# Parameters
# ----------------------------------------------------------------------------
PENALTY = 0.7            # multiplier applied to non-exempt item values
BASE_SPEED = 1 + 0.05 + 0.10 + 0.10 + 0.35   # pc + fw + inf + fuel
FUEL5 = 0.05             # extra fuel bonus
FLY = 0.20               # flycatch speed
BERB = 0.15              # berb speed
SPREAD_P = 0.10          # dia chance per generator item
DIA_VALUE = 8.0
SULPH, FRAG = 10.0, 1.0  # soil pair items
N_GENS = 30
CRYSTAL_BEST = 0.15      # all five animal types owned: 10% + 5 * 1%
CRYSTAL_SINGLE = 0.11    # only one animal type owned
ANIMALS = {"CHK", "COW", "PIG", "RAB", "SHP"}
FUEL5_SURE = {"BLA", "MGM", "SLM", "VMP"}
FUEL5_UNSURE = {"REV", "TAR", "VOI", "SVE"}


def combine(base, increments):
    """Distribution of base + sum of independent (increment, probability)."""
    dist = {base: 1.0}
    for inc, p in increments:
        new = {}
        for n, q in dist.items():
            new[n] = new.get(n, 0) + q * (1 - p)
            new[n + inc] = new.get(n + inc, 0) + q * p
        dist = new
    return dist


def mean(dist):
    return sum(n * p for n, p in dist.items())


def exp_pairs(dist):
    """Expected soil pairs per cycle: E[ceil(n/2)]."""
    return sum(p * math.ceil(n / 2) for n, p in dist.items())


# Count distribution of each generator's "main" item (drives soil pairs).
STR_DIST = combine(2, [(1, 0.50), (2, 0.33)])               # TAR str, REV rotflesh
LEATH_DIST = combine(2, [(1, 0.50), (1, 0.50), (1, 0.08)])  # SVE leath
OB_DIST = combine(2, [(1, 0.50)])                           # VOI ob

# name: cycle seconds, items [(name, expected count, value, exempt under X)],
#       main count distribution
GENS = {
    "BLA": dict(t=30, items=[("item", 1, 9, 1)], main={1: 1.0}),
    "MGM": dict(t=32, items=[("item", 2, 8, 1)], main={1: .25, 2: .5, 3: .25}),
    "SLM": dict(t=24, items=[("item", 2, 5, 1)], main={1: .25, 2: .5, 3: .25}),
    "VMP": dict(t=190, items=[("item", 1, 100, 0)], main={1: 1.0}),
    "CHK": dict(t=24, items=[("a", 1, 4, 0), ("b", 1, 3, 0)], main={2: 1.0}),
    "COW": dict(t=20, items=[("a", 1, 4, 0), ("b", 1, 3, 0)], main={2: 1.0}),
    "PIG": dict(t=20, items=[("item", 1, 5, 1)], main={1: 1.0}),
    "RAB": dict(t=20, items=[("rawrab", 1, 4, 0), ("rabfoot", .7, 5, 0),
                             ("rabhide", .7, 5, 0)], main={1: 1.0}),
    "SHP": dict(t=18, items=[("a", 1, 5, 1), ("b", 1, 2, 0)], main={2: 1.0}),
    "REV": dict(t=16, items=[("rotflesh", 3.16, 2, 0), ("dia", .2, 8, 1)],
                main=STR_DIST),
    "TAR": dict(t=16, items=[("str", 3.16, 3, 0), ("speye", 1, 3, 0),
                             ("iron", .2, 3, 1)], main=STR_DIST),
    "VOI": dict(t=48, items=[("ob", 2.5, 7, 0), ("quar", .4, 4, 1),
                             ("eep", .000625, 140, 1)], main=OB_DIST),
    "SVE": dict(t=16, items=[("leath", 3.08, 3, 0), ("rawmut", .4, 5, 0),
                             ("gold", .2, 3, 1)], main=LEATH_DIST),
}


def soil_pairs(g):
    return exp_pairs(GENS[g]["main"])


# ----------------------------------------------------------------------------
# Value model
# ----------------------------------------------------------------------------
def available(g):
    ups = ["F", "Sp", "So", "X"]            # flycatch, spread, soil, penalty-removal
    if g in ANIMALS:
        ups += ["B", "J"]                    # berb, sjes
    if g == "CHK":
        ups.append("E")                      # eegg
    if g == "SHP":
        ups.append("Sh")                     # shear
    return ups


def legal_pairs(g, include_sjes=False):
    out = []
    for a, b in itertools.combinations_with_replacement(available(g), 2):
        if a == b and a not in ("F", "Sp", "B"):   # soil: one per gen; others don't stack
            continue
        if "J" in (a, b) and not include_sjes:
            continue
        out.append((a, b))
    return out


def multiplier(g, ups, fuel5_unsure, crystal):
    m = BASE_SPEED + FLY * ups.count("F") + BERB * ups.count("B")
    if g in FUEL5_SURE or (g in FUEL5_UNSURE and fuel5_unsure):
        m += FUEL5
    if g in ANIMALS:
        m += crystal
    return m


def cycle_value(g, ups, dia_per_item=SPREAD_P):
    """Expected value per cycle (before speed) and number of generator items."""
    X = "X" in ups
    d = GENS[g]
    val = sum(c * v * (1 if (X and ex) else PENALTY) for _, c, v, ex in d["items"])
    n_items = sum(c for _, c, _, _ in d["items"])
    if "E" in ups:                          # eegg: +1 item worth 3
        val += 3 * PENALTY
        n_items += 1
    if "Sh" in ups:                         # shear: single 2-worth item -> 1..3 (mean 2)
        val += 2 * PENALTY
        n_items += 1
    if "So" in ups:
        val += soil_pairs(g) * ((SULPH if X else SULPH * PENALTY) + FRAG * PENALTY)
    k = ups.count("Sp")
    if k:
        val += k * dia_per_item * n_items * (DIA_VALUE if X else DIA_VALUE * PENALTY)
    return val, n_items


def output(g, ups, fuel5_unsure=False, crystal=CRYSTAL_BEST, dia_per_item=SPREAD_P,
           sjes_scales=False):
    ups = list(ups)
    val, _ = cycle_value(g, ups, dia_per_item)
    mult = multiplier(g, ups, fuel5_unsure, crystal)
    out = val * mult / GENS[g]["t"]
    out += ups.count("B") * 3 * PENALTY / 300        # berb: 1 item / 5 min, worth 3
    if "J" in ups:                                    # sjes: 10,000 per 3 h on ONE gen
        out += 10000 * PENALTY / 10800 * (mult if sjes_scales else 1)
    return out


def ranked_pairs(g, **kw):
    res = [(output(g, p, **kw), p) for p in legal_pairs(g)]
    return sorted(res, reverse=True)


# ----------------------------------------------------------------------------
# Reports
# ----------------------------------------------------------------------------
def soil_table():
    print("=" * 78)
    print("1. EXPECTED SOIL PAIRS PER CYCLE (rule R1: ceil(main item count / 2))")
    print("=" * 78)
    for g in GENS:
        m = GENS[g]["main"]
        print(f"  {g}: {soil_pairs(g):.3f}   (main count mean {mean(m):.2f})")
    print()


def ranking(fuel5_unsure, crystal=CRYSTAL_BEST):
    label = "extra fuel 5% APPLIES to REV/TAR/VOI/SVE" if fuel5_unsure \
        else "extra fuel 5% does NOT apply to REV/TAR/VOI/SVE"
    print(f"--- best pair per generator ({label}; animal crystal +{crystal:.2f}) ---")
    rows = []
    for g in GENS:
        r = ranked_pairs(g, fuel5_unsure=fuel5_unsure, crystal=crystal)
        rows.append((r[0][0], g, r[0][1], r[1][0], r[1][1]))
    rows.sort(reverse=True)
    print("  rank gen   best pair      output/s   2nd best pair  output/s")
    for i, (v, g, p, v2, p2) in enumerate(rows, 1):
        print(f"  {i:>4} {g:<5} {'+'.join(p):<13} {v:9.3f}   {'+'.join(p2):<13} {v2:9.3f}")
    lead = rows[0][0] / rows[1][0] - 1
    print(f"  Winner: {rows[0][1]} ({'+'.join(rows[0][2])}), leads {rows[1][1]} "
          f"by {lead * 100:.1f}%\n")
    return rows


def tar_detail(fuel5_unsure):
    print(f"--- TAR, all upgrade pairs (fuel5 {'on' if fuel5_unsure else 'off'}) ---")
    for v, p in ranked_pairs("TAR", fuel5_unsure=fuel5_unsure):
        val, _ = cycle_value("TAR", list(p))
        print(f"  {'+'.join(p):<8} value/cycle {val:7.3f}   output {v:6.3f}/s")
    print()


def totals(rows_off, rows_on):
    print("=" * 78)
    print(f"3. TOTAL FOR {N_GENS} GENERATORS (output is linear: all of the best type)")
    print("=" * 78)
    for label, rows in (("fuel5 off", rows_off), ("fuel5 on", rows_on)):
        v, g, p = rows[0][0], rows[0][1], rows[0][2]
        tot = v * N_GENS
        print(f"  {label}: {N_GENS} x {g} ({'+'.join(p)}) = {tot:7.2f}/s = "
              f"{tot * 60:9.0f}/min = {tot * 3600:11.0f}/hr")
    print()


def spread_vs_x_breakeven():
    print("=" * 78)
    print("4. SPREAD vs X: break-even dia rate (TAR, soil in the other slot)")
    print("=" * 78)
    n_items = sum(c for _, c, _, _ in GENS["TAR"]["items"])
    v_x, _ = cycle_value("TAR", ["So", "X"])
    v_so, _ = cycle_value("TAR", ["So"])         # soil only, penalized, no spread
    d = (v_x - v_so) / (DIA_VALUE * PENALTY)
    print(f"  soil+X value/cycle      : {v_x:.3f}")
    print(f"  soil alone (no spread)  : {v_so:.3f}")
    print(f"  spread must yield >= {d:.2f} dias/cycle "
          f"(= {d / n_items * 100:.0f}% per generator item) to beat X")
    print(f"  at the stated 10%: {SPREAD_P * n_items:.2f} dias/cycle "
          f"-> soil+X wins by "
          f"{output('TAR', ['So', 'X']) / output('TAR', ['So', 'Sp']) - 1:.1%}")
    print(f"  with soil items also rolling (upper bound): "
          f"{output('TAR', ['So', 'Sp'], dia_per_item=SPREAD_P * (1 + 2 * soil_pairs('TAR') / n_items)):.3f}/s "
          f"vs soil+X {output('TAR', ['So', 'X']):.3f}/s\n")


def sjes_check():
    print("=" * 78)
    print("5. SJES CHECK (only one generator can carry it; animals only)")
    print("=" * 78)
    best_tar = ranked_pairs("TAR")[0][0]
    print(f"  TAR best: {best_tar:.3f}/s per generator")
    for g in sorted(ANIMALS):
        for scales in (False, True):
            cand = [(output(g, p, crystal=CRYSTAL_SINGLE, sjes_scales=scales), p)
                    for p in legal_pairs(g, include_sjes=True) if "J" in p]
            v, p = max(cand)
            print(f"  {g} with sjes ({'scaled' if scales else 'flat  '}): "
                  f"{v:.3f}/s via {'+'.join(p)}"
                  f"{'   <-- beats TAR' if v > best_tar else ''}")
    print()


def main():
    soil_table()
    print("=" * 78)
    print("2. BEST UPGRADE PAIRS")
    print("=" * 78)
    rows_off = ranking(False)
    rows_on = ranking(True)
    tar_detail(False)
    totals(rows_off, rows_on)
    spread_vs_x_breakeven()
    sjes_check()


if __name__ == "__main__":
    main()