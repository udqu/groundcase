"""Human-readable renderings of a trace (terminal text and Markdown)."""
from __future__ import annotations

from .trace import Trace

ICON = {"verified": "✅", "weak": "🟡", "partial": "🟠", "failing": "❌",
        "unverified": "⬜", "manual": "📝"}
METHOD_ABBR = {"Test": "T", "Simulation": "S", "Analysis": "A", "Inspection": "I"}


def _short(sha: str | None) -> str:
    return sha[:10] if sha else "n/a"


def markdown(tr: Trace, max_gaps: int | None = None) -> str:
    s = tr.summary()
    out = [f"# Traceability report: {tr.system}", ""]
    out.append(f"- System commit: `{_short(tr.head)}`"
               + (f" with {len(tr.dirty_paths)} uncommitted file(s)" if tr.dirty_paths else ""))
    out.append(f"- Requirements fingerprint: `{tr.requirements_fingerprint[:12]}`")
    out.append(f"- Evidence used: {', '.join(f'`{e}`' for e in tr.evidence_used) or 'none'}")
    out.append(f"- {s['requirements']} requirements, {s['hazards']} hazards, "
               f"{s['tests_linked']}/{s['tests']} tests linked to a requirement")
    st = s["by_status"]
    out.append("- Status: " + ", ".join(f"{ICON[k]} {k} {st[k]}" for k in ICON if st.get(k)))
    g = s["gaps_by_severity"]
    out.append(f"- Gaps: {g['high']} high, {g['medium']} medium, {g['low']} low, {g['info']} info")
    out += ["", "## Requirements", "",
            "| | ID | Tier | Safety | Methods | Tests | Criteria | Title |",
            "|---|---|---|---|---|---|---|---|"]
    for r in tr.statuses:
        meth = " ".join(f"{METHOD_ABBR[m]}:{v}" for m, v in r.methods.items())
        crit = (f"{sum(c['passed'] is True for c in r.criteria)}/{len(r.criteria)}"
                if r.criteria else "")
        out.append(f"| {ICON[r.status]} | {r.uid} | {r.tier or ''} | {'⚠' if r.safety_related else ''} "
                   f"| {meth} | {len(r.tests) or ''} | {crit} | {r.title} |")
    out += ["", "Methods: T test, S simulation, A analysis, I inspection; "
            "⚠ traces to a hazard.", "", "## Gaps", ""]
    gaps = tr.gaps if max_gaps is None else tr.gaps[:max_gaps]
    if not gaps:
        out.append("None.")
    for gp in gaps:
        out.append(f"- **{gp.severity}** `{gp.id}`: {gp.message}")
    if max_gaps is not None and len(tr.gaps) > max_gaps:
        out.append(f"- … {len(tr.gaps) - max_gaps} more (use --all)")
    if tr.unlinked_tests:
        out += ["", f"## Tests not linked to any requirement ({len(tr.unlinked_tests)})", ""]
        out += [f"- `{t}`" for t in tr.unlinked_tests]
    return "\n".join(out) + "\n"
