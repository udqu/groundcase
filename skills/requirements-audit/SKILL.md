---
name: requirements-audit
description: Audit the requirements and hazards of a Groundcase case for ambiguity, untestable wording, missing conditions, derivation gaps and unmitigated hazards. Use when asked to review, audit or improve requirements, or before writing tests against them.
---

# Requirements audit

You review the authored requirements and hazards of a Groundcase case the way an experienced
systems engineer would in a requirements review. You propose improvements for an accountable
engineer to accept. You never edit the `.sdoc` files yourself unless the user asks you to
apply a specific finding.

## Steps

1. **Get the items.** From the case folder:
   ```bash
   groundcase items --json            # every requirement and hazard with its source line
   groundcase trace --all             # structural gaps already found (ORPHAN, UNMITIGATED_HAZARD, ...)
   ```
   If the case declares a `domain`, read `domains/<domain>/pack.toml` in the Groundcase
   repository for that domain's hazard categories and standards references. Findings can cite
   it when the case lists the Groundcase repository under `[citations] extra_roots`.

2. **Check each requirement** against these rules (adapted from the INCOSE Guide to Writing Requirements):
   - **Singular:** one "shall" per requirement. Split compound requirements.
   - **Verifiable:** a number with a unit and a tolerance, or an observable yes/no outcome.
     Flag words like *robust, quickly, adequate, safe, reliable, where possible*.
   - **Conditions stated:** mode, environment, range band, inputs. A threshold without its
     conditions cannot be tested.
   - **Consistent:** no two requirements conflict; the same quantity has the same unit and name.
   - **Method fits:** the VERIFICATION methods can actually show the statement. Simulation
     needs an ACCEPTANCE criterion that measures the statement, not a neighbour of it.
   - **Implementation-free** at system tier: says what, not how.
   - **Rationale:** thresholds that came from a measurement or a standard should say so.

3. **Check the structure:**
   - Every hazard is mitigated by at least one requirement, and the mitigation plausibly
     addresses the hazard's cause, not just its name.
   - Every subsystem requirement derives from a parent, and the children together cover the parent.
   - Hazards that the domain pack lists and the system can plausibly cause, but the case
     doesn't contain, become `missing-requirement` findings. Keep these few and concrete.

4. **Write findings** to `findings/requirements-audit-<date>.json` following `docs/findings.md`.
   For wording problems, put the proposed rewrite in `recommendation`. Cite the requirement's
   source line as a `file` reference (for example `requirements/02_system.sdoc:41-58`) and
   any code or test that shows the problem.
   Give every `file` citation into code a `quote`: a short, distinctive fragment of the
   cited lines. Validation then fails, and says where the text went, if the code has moved.

5. **Challenge** each finding: would a competent reviewer reasonably read the requirement
   your way? Is the "missing" condition stated elsewhere, in a parent or the document text?
   Drop what doesn't survive.

6. **Validate** with `groundcase findings validate <file>` and fix every rejection.

7. **Report** briefly: counts by category, and the rewrites you'd prioritise.
