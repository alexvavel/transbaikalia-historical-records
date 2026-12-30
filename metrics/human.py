"""Second-phase review of a probability sample. Only local, adjudicated readings qualify."""

from collections import Counter
from statistics import variance

from metrics import sampling as sample
from metrics import scoring as q
from validation.book import require

DESIGN = 1
SEED = "human-20261230"
PER_SECTION = 2
TOTALS = ("correct", "asserted", "expected")


def eligible(result):
    return result.status == "ready" and result.evidence == "repeat" and not result.remaining


def draw(base):
    """Sample intact first-phase groups using an order independent of their scores."""
    require(eligible(base) and base.revision, "Нужна завершённая машинная сверка исходной выборки")
    selection = {}
    for (_, section), group in q.strata_for(base.units).items():
        order = sorted(group, key=lambda u: sample.digest([SEED, u.slug, section, u.key]))
        for u in order[:PER_SECTION]:
            require(u.key and u.slug == base.slug and u.key not in selection, "Проверьте адреса выборки")
            selection[u.key] = dict(section=section, population=u.population)
    require(selection, "Нет групп для сверки")
    return dict(
        design=DESIGN,
        seed=SEED,
        book=base.slug,
        base=base.revision,
        rules=q.RULES,
        groups=dict(sorted(selection.items())),
    )


def completed(base, reviews):
    """Retain each base result beside its nested audit, even during a partial rollout."""
    return [(r, h) for r, h in zip(base, reviews, strict=True) if h and h.status == "ready"]


def primary(base, reviews):
    """No silent change of scope when only some books have human subsamples."""
    pairs = completed(base, reviews)
    if not pairs or len(pairs) != sum(map(eligible, base)):
        return base
    return [h or r for r, h in zip(base, reviews, strict=True)]


def paired_groups(machine, human):
    """Return matched spread pairs within every original book and section."""
    first, second = q.strata_for(machine), q.strata_for(human)
    require(first and first.keys() == second.keys(), "Нет пар во всех разделах")
    for key, group in first.items():
        index = {u.key: u for u in group}
        checked = second[key]
        addresses = {u.key for u in checked}
        require(
            len(index) == len(group)
            and "" not in index
            and len(checked) == len(addresses)
            and addresses <= index.keys()
            and group[0].population == checked[0].population,
            "Проверьте адреса пар",
        )
        yield group, [(index[u.key].total, u.total) for u in checked]


def adjusted_totals(groups):
    """Expand human minus repeat counts, including changed denominators.

    For a stratum this is N * (mean_n(machine) + mean_m(human - machine)).
    Never use Counter subtraction, which silently drops negative corrections.
    """
    estimates = Counter()
    for group, pairs in groups:
        N = group[0].population
        total = q.totals(group)
        for k in TOTALS:
            delta = sum(y[k] - x[k] for x, y in pairs)
            estimates[k] += N * (total[k] / len(group) + delta / len(pairs))
    return estimates


def variances(groups, p, den):
    """Two-phase simple random sampling without replacement, fixed slope 1.

    Both sample variances come from the same m nested spreads. Keep them in
    one stratum contribution when approximating degrees of freedom.
    """

    def residual(c):
        return c["correct"] - p * c[den]

    for group, pairs in groups:
        N, n, m = group[0].population, len(group), len(pairs)
        if N == m:
            continue
        require(m >= 2, "Недостаточно пар для интервала")
        y = [residual(h) for _, h in pairs]
        d = [z - residual(x) for z, (x, _) in zip(y, pairs)]
        v = N * N * ((1 / n - 1 / N) * variance(y) + (1 / m - 1 / n) * variance(d))
        yield v, m - 1


def adjusted(machine, human, den):
    """Sensitivity estimate. Never pick a headline by looking for the best result."""
    require(den in TOTALS[1:], "Проверьте знаменатель")
    groups = list(paired_groups(machine, human))
    c = adjusted_totals(groups)
    if not (c[den] > 0 and 0 <= c["correct"] <= min(c["asserted"], c["expected"])):
        return q.Estimate(None)
    p = c["correct"] / c[den]
    if (
        p <= 0
        or p >= 1
        or len(human) < 6
        or any(len(pairs) < 2 and g[0].population > 1 for g, pairs in groups)
    ):
        return q.Estimate(p)
    return q.interval_estimate(p, c[den], list(variances(groups, p, den)))
