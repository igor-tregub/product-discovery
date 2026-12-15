#!/usr/bin/env python3
"""Validate a discovery run. Exit 0 = usable, 1 = invariant violated, 2 = run unreadable."""
from __future__ import annotations
import argparse
import json
import sys
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.discovery_lib.requires import require_python  # noqa: E402

require_python()

from scripts.discovery_lib import (  # noqa: E402
    citations, cli, manifest, mode, model, outcome, paths, prose, render, validate,
)
from scripts.discovery_lib.guard import RUN_FILES  # noqa: E402

cli.escape_unencodable_output()


def _marker_incomplete(slug: str) -> "str | None":
    """The RUN_MARKER_INCOMPLETE line when the run folder has state.json but has lost another
    of the files the write guard reads as a run, else None (the caller keeps its own message).

    The guard treats a folder as a run only when it holds every file in RUN_FILES, so a run
    that lost ost.json or evidence.json is silently unguarded. Say so, and how to restore it.
    """
    run = paths.run_dir(slug)
    if paths.look(run / "state.json")[0] is None:
        return None
    missing = [n for n in RUN_FILES if n != "state.json" and paths.look(run / n)[0] is None]
    if not missing:
        return None
    names = " and ".join(missing)
    restore = "; ".join(f"git -C {run} checkout -- {n}" for n in missing)
    return (f"RUN_MARKER_INCOMPLETE: {run} is missing {names}, so the write guard no longer "
            f"treats this folder as a run. Restore it with: {restore}")


def _grandfathered_rules(slug: str) -> "tuple[list, validate.Problem | None]":
    """The rule codes this run declares it predates, and a warning if the declaration could
    not be read.

    An absent state.json is normal and stays silent. One that exists but will not parse, or
    whose `grandfathered_rules` is the wrong shape, grants nothing **and says so** — an
    exemption that silently failed to apply is as invisible as one that silently succeeded,
    and invisibility is the defect this feature exists to remove.

    Not an error and not exit 2: the run itself is readable, only its declaration is not.
    audit_sample.py returns 2 for the same file because it cannot work without the shortlist
    inside it; this CLI can, so reporting the run unreadable would misreport it.
    """
    path = paths.state_path(slug)

    def unreadable(detail):
        return [], validate.Problem(
            "STATE_UNREADABLE", f"{path.name}: {detail}; no exemption applied")

    # paths.look rather than exists(), which follows symlinks and swallows every OSError, so a
    # dangling link and an ELOOP chain both answered "not there" — the one answer that is
    # silent. The `why` branch below is paths.look's contract rather than a state this CLI can
    # reach on its own: an unreadable run directory fails at model.load(ost.json) and exits 2
    # long before here. It is live in manifest_skeleton.py, which looks at inbox/local without
    # having read anything else first, and it is kept here because look is shared and a caller
    # that drops the third state is how the second one swallowed it in the first place.
    node, why = paths.look(path)
    if why:
        return unreadable(why)
    if node is None:
        return [], None

    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError) as exc:
        return unreadable(f"will not parse ({exc})")
    if not isinstance(state, dict):
        return unreadable("is not a JSON object")
    rules = state.get("grandfathered_rules")
    if rules is None:
        return [], None
    if not isinstance(rules, list) or not all(isinstance(r, str) for r in rules):
        return unreadable("grandfathered_rules must be a list of rule codes")
    return rules, None


def _citation_rereads(slug: str) -> dict:
    """The passages recorded as re-read against the records they cite, or `{}`.

    Silent on every failure, and `{}` is the safe answer to all of them: an unreadable
    declaration grants no suppression, so the warnings fire. Compare `_grandfathered_rules`,
    which must announce that an exemption failed to apply — the asymmetry is deliberate. An
    exemption that silently failed leaves a run louder than the operator expects, which is
    survivable; a suppression that silently succeeded leaves it quieter, which is not. Failing
    towards the warning needs no announcement, and `_grandfathered_rules` already reports the
    unreadable file.
    """
    node, why = paths.look(paths.state_path(slug))
    if why or node is None:
        return {}
    try:
        state = json.loads(paths.state_path(slug).read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return {}
    rereads = state.get("citation_rereads") if isinstance(state, dict) else None
    return rereads if isinstance(rereads, dict) else {}


def _outcome_confirmation(slug: str, tree: dict) -> "validate.Problem | None":
    """Whether the PM's confirmation of the outcome still holds. See `outcome.stale_confirmation`.

    AN ERROR, not a warning, and the distinction is which kind of thing was skipped. A disclosure
    the PM is allowed to accept would warn. This is a gate: the tree hangs off a sentence framed before any evidence existed, and the flow's own
    first rule is that it never advances past a gate without an explicit answer. Grandfathering
    remains available by code for a run that predates the rule, which is the escape hatch a run
    like that should have to use deliberately.

    Silent on an unreadable or absent state.json: `_grandfathered_rules` already reports it, and
    one file's fault reported twice reads as two faults.
    """
    path = paths.state_path(slug)

    node, why = paths.look(path)
    if why or node is None:
        return None
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return None

    reason = outcome.stale_confirmation(tree, state)
    return validate.Problem("OUTCOME_NOT_CONFIRMED", reason) if reason else None


def _dispatched_files(slug: str) -> "dict | None":
    """`state.json.input_files_dispatched`, or None when it cannot be read as a mapping.

    None means "do not check", not "nothing was dispatched" — the two are different facts and
    only one of them is this rule's business. An absent or unparseable state.json is already
    reported by `_grandfathered_rules`, and it is the cause of a missing dispatch record rather
    than a second finding; a run scaffolded before the field existed likewise has no record to
    disagree with. An empty dict, by contrast, is a real answer: it says the run collected
    nothing, and `check_dispatch_record` is right to contradict it when records prove otherwise.

    Silent on the unreadable cases for the same reason `_outcome_confirmation` is: reporting one
    broken file twice from one CLI reads as two faults.
    """
    path = paths.state_path(slug)

    node, why = paths.look(path)
    if why or node is None:
        return None
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return None
    if not isinstance(state, dict):
        return None

    dispatched = state.get("input_files_dispatched")
    return dispatched if isinstance(dispatched, dict) else None


def _market_gaps(slug: str) -> "tuple[dict | None, validate.Problem | None]":
    """The run's structured research gaps, and a warning if the file exists but will not read.

    Absent is normal and silent: not every run does market research, and `check_gaps` treats a
    missing file as nothing to check. A file that exists but cannot be parsed must not be
    silently equivalent to that — an unreadable gap list and no gap list would otherwise both
    validate clean, which is how a research finding vanished in the first place.
    """
    path = paths.run_dir(slug) / "market-gaps.json"

    # paths.look rather than exists(), and the `why` branch for the same reason — see
    # _grandfathered_rules above.
    node, why = paths.look(path)
    if why:
        return None, validate.Problem(
            "GAPS_UNREADABLE",
            f"{path.name}: {why}; no gap was checked for disposition")
    if node is None:
        return None, None
    try:
        gaps = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError) as exc:
        return None, validate.Problem(
            "GAPS_UNREADABLE",
            f"{path.name}: will not parse ({exc}); no gap was checked for disposition")
    if not isinstance(gaps, dict):
        return None, validate.Problem(
            "GAPS_UNREADABLE",
            f"{path.name}: is not a JSON object; no gap was checked for disposition")
    return gaps, None


def _input_manifest(slug: str) -> "tuple[dict | None, validate.Problem | None]":
    """The run's declared input files, and a warning if the file exists but will not read.

    Absent is normal and silent: most runs drop no files, and `check_local_refs` treats a
    missing manifest as nothing to check. Unreadable must not be silently equivalent to
    absent — a manifest that failed to load would otherwise let every local_ref through
    unchecked while the run reported clean.

    The two states are told apart by the returned problem, not by the document: both leave it
    None, and only the problem says which of the two happened. The caller passes that on, so
    the citation errors say the manifest could not be read rather than that it never existed.
    """
    path = paths.run_dir(slug) / "input-manifest.json"

    def unreadable(detail):
        return None, validate.Problem(
            "MANIFEST_UNREADABLE",
            f"{path.name}: {detail}; no local_ref was checked against it")

    # paths.look rather than exists(), and the `why` branch for the same reason — see
    # _grandfathered_rules above. manifest_skeleton.py exits 2 on the same dangling link that
    # this CLI called clean.
    node, why = paths.look(path)
    if why:
        return unreadable(why)
    if node is None:
        return None, None

    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError) as exc:
        return unreadable(f"will not parse ({exc})")
    if not isinstance(document, dict):
        return unreadable("is not a JSON object")
    return document, None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("slug")
    parser.add_argument("--today", default=None, help="YYYY-MM-DD, for deterministic staleness checks")
    parser.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args()

    today = datetime.strptime(args.today, "%Y-%m-%d").date() if args.today else date.today()

    try:
        tree = model.load(paths.ost_path(args.slug))
        ledger = model.load(paths.evidence_path(args.slug))
    except (FileNotFoundError, ValueError) as exc:
        print(_marker_incomplete(args.slug) or str(exc), file=sys.stderr)
        return 2

    gaps, gaps_problem = _market_gaps(args.slug)

    document, manifest_problem = _input_manifest(args.slug)
    # None, not set(), when there is no document: a run with no manifest at all and a run whose
    # manifest declares nothing are different facts and get different sentences out of
    # check_local_refs. manifest.filenames(None) returns set(), so collapsing the two here
    # would compile and pass while flipping every message the PM reads.
    declared_files = manifest.filenames(document) if document is not None else None

    errors, warnings = validate.check_run(
        tree, ledger, today=today, gaps=gaps, declared_files=declared_files,
        manifest_unreadable=manifest_problem is not None,
        dispatched=_dispatched_files(args.slug))
    # The manifest's own problems come first: an entry with no usable filename declares nothing,
    # so it is the cause of every UNKNOWN_LOCAL_REF that follows, and check_run keeps those last.
    if document is not None:
        errors = manifest.check(document) + errors
    if manifest_problem:
        warnings.insert(0, manifest_problem)
    if gaps_problem:
        warnings.append(gaps_problem)
    outcome_problem = _outcome_confirmation(args.slug, tree)
    if outcome_problem:
        errors.append(outcome_problem)
    state = mode.read_state(paths.run_dir(args.slug))
    demo_problem = mode.demo_problem(paths.run_dir(args.slug), state, ledger)
    if demo_problem:
        errors.append(demo_problem)
    shortlist_problem = mode.shortlist_problem(tree, state)
    if shortlist_problem:
        errors.append(shortlist_problem)

    # After the tree's own checks and before grandfathering, so a run that predates this pass
    # can exempt itself by code like any other rule. The synthesis documents are the ones here
    # that are hand-typed end to end — ost.md and critique.md are generated and each has its own
    # drift check against the data it came from.
    # The summary's argument is among them under its own label, `prose.SUMMARY_ARGUMENT`. The
    # reading lives in the library because `record_reread.py` must accept exactly the labels this
    # pass warns under: when the two kept their own lists, a re-read of the summary's argument was
    # refused while its warnings went on firing.
    documents, citation_problems = prose.documents(args.slug)
    # Held here, before the tree's prose joins `documents` below, because only these entries are
    # documents. `tree_prose` keys are field labels — `ost.json SOL-1.rationale` — and a rationale
    # is one paragraph by construction, so counting paragraphs across them would report a field as
    # a document whose argument runs on assertion. Taking the set at the point where it holds only
    # documents says that, where filtering the merged dict on a trailing `)` would only look like
    # it by accident.
    prose_documents = dict(documents)
    # The tree's prose joins them. ost.md is generated from ost.json and drift-checked against
    # it, which verifies the rendering and nothing about the citations inside the text being
    # rendered — so a rationale could cite an amended or absent record indefinitely and every
    # check in this file would pass. Merged into the same dict rather than checked separately:
    # one pass, one pair of codes, and a reader who need not learn that a citation means
    # something different depending on which file it sits in.
    documents.update(citations.tree_prose(tree))
    citation_errors, citation_warnings = citations.check_citations(
        documents, ledger, rereads=_citation_rereads(args.slug))
    errors += citation_errors
    warnings += citation_warnings + citation_problems

    # The rendered view is checked here rather than inside validate.py, which render.py imports.
    # A run that has not rendered yet is normal; a run whose render has gone stale is not, because
    # the gate presents ost.md while every agent reads ost.json.
    #
    # The fourth sidecar to move off exists(), and the last one it was silent for: a dangling
    # link answered False and degraded the run to a bare OST_MD_MISSING while a stale render sat
    # at that path, which disables the one check that keeps the gate from presenting it. A
    # render that is there but will not read is a warning at exit 0, like every other unreadable
    # sidecar here — exit 1 means an invariant was violated, which is the one thing a file
    # nobody can open does not tell us.
    md_path = paths.run_dir(args.slug) / "ost.md"
    node, why = paths.look(md_path)
    if node is not None:
        try:
            rendered = md_path.read_text(encoding="utf-8")
        except OSError as exc:
            # Lands in the same branch as an unclassifiable look. lstat succeeds on a chmod
            # 000 file, on a directory and on a dangling link, so the read is where all three
            # failed — with a traceback, an empty stdout and exit 1.
            #
            # "is there but" is load-bearing, and strerror rather than the exception, whose
            # text repeats the run path the message already implies: a dangling link fails the
            # read with ENOENT, and "No such file or directory" on its own would read as
            # exactly the absent case this branch exists to keep separate.
            why, rendered = f"is there but will not read ({exc.strerror})", None
        if rendered is not None:
            problem = render.drift(tree, rendered)
            if problem:
                errors.append(problem)
    if why:
        # Its own code rather than OST_MD_MISSING. The two are different facts — nothing
        # rendered yet, versus a render nobody can read — and grandfathering is per code, so
        # sharing one would let a run that legitimately predates the render exempt itself from
        # ever being told its render is unreadable.
        warnings.append(validate.Problem(
            "OST_MD_UNREADABLE",
            f"{md_path.name}: {why}; the render was not checked against the tree, so the gate "
            f"may be presenting one that no longer matches ost.json"))
    elif node is None and tree.get("opportunities"):
        warnings.append(validate.Problem(
            "OST_MD_MISSING",
            "no ost.md for a tree that has opportunities; the gate has nothing to present",
        ))

    exempt_rules, state_problem = _grandfathered_rules(args.slug)
    if state_problem:
        warnings.append(state_problem)
    errors, warnings, suppressed, refused = validate.grandfather(errors, warnings, exempt_rules)
    for code in sorted(set(exempt_rules) - set(suppressed) - set(refused)):
        warnings.append(validate.Problem(
            "UNUSED_EXEMPTION",
            f"{code} is listed in state.json but matched nothing in this run",
        ))

    # Stated on every run, at every gate, including when it is zero: an absent line and a zero
    # count look identical and only one of them is a disclosure. Printed rather than raised —
    # a warning that always fires is one readers learn to skip, and this is a measurement, not
    # a defect. `artifact` and `metric` are exempt from MISSING_PROVENANCE because an artefact
    # genuinely has no speaker; what nobody could see until now was how much of a ledger sits
    # behind that exemption. In run A it is 66 of 443.
    unattributed, exempt, total = validate.attribution_surface(ledger)
    # Where each record is cited: under a node, in prose, both, or nowhere. Reported without a
    # verdict — none of the three gaps is a defect, and the wording must not imply one. The two
    # runs in this repo are mirror images: run A discusses 197 records no node rests on,
    # Run B rests 45 nodes on evidence no prose explains, and nobody knew either.
    # `documents` here already carries the synthesis files and the tree's prose.
    reach = citations.reach(tree, documents, ledger)

    # Whose voice the evidence carries, overall and at its most concentrated node. Printed
    # rather than raised, like ATTRIBUTION SURFACE above: there is no share at which a voice mix
    # becomes a defect, and a warning that fires on every run is one nobody reads. Per-node
    # counts go to --json rather than stdout — 21 nodes is a table, not a line.
    voices = validate.voice_mix(tree, ledger)

    # How independently each node was sourced, and which nodes rest on the least of it. Paired
    # with VOICE CONCENTRATION above and printed next to it because they measure the same idea on
    # two axes — that one asks whose words a node rests on, this one asks how many separate places
    # they came from — and a reader comparing them should not have to hunt. Printed rather than
    # raised for the reason all five above are: there is no number of independent sources a claim
    # requires, and a rule would teach the collectors to pad nodes with corroborating junk to
    # clear it. Measured: 0 of 21 nodes in run A, 8 of 42 in run B, where SOL-28
    # rests on six records that are six excerpts of one Jira ticket.
    concentration = validate.source_concentration(tree, ledger)

    # How many records each tag carries, most-cited first. Printed rather than raised, like the
    # three disclosures above: the review that motivated this found three comparison tables the
    # PM asked for that had already been collected — 42 records tagged for one product alone —
    # and never rendered into anything. That 42 is a floor and not the whole of what was
    # collected: it counts the tag, not the topic, and 56 records in that run mention the
    # product somewhere in their text. Detecting "this should have been a table" would need to
    # match tag names against prose and would fire on the wrong things; a count cannot be wrong.
    tags = validate.tag_counts(ledger)

    # How much of each document's argument runs on assertion: paragraphs long enough to be making
    # a claim that name no record at all. Printed rather than raised, like the four disclosures
    # above — there is no share of uncited paragraphs that is a defect, and a review's complaint
    # that "These are not four bets. They are one programme" cites nothing precisely because it is
    # a conclusion. The rejected design was an unsupported-claim detector: it would have to guess
    # which sentences are load-bearing, would fire on the wrong ones, and would train the author
    # to ignore it. This counts without judging which paragraph needed a citation.
    #
    # NOT NAMED FOR CITATIONS, deliberately, like EVIDENCE REACH above and for the same reason:
    # the citation pass has no success path and a clean run's stdout says nothing about citations
    # at all, so a line carrying the word would read as the report that they were checked. It is
    # named for what it counts, which is paragraphs — and named concretely, because "density" left
    # a reader to work out density of what and in which direction.
    density = {name: citations.uncited_paragraphs(text)
               for name, text in sorted(prose_documents.items())}

    if args.as_json:
        print(json.dumps({
            "errors": [{"code": p.code, "message": p.message} for p in errors],
            "warnings": [{"code": p.code, "message": p.message} for p in warnings],
            "grandfathered": suppressed,
            "refused_exemptions": refused,
            "attribution_surface": {
                "unattributed": unattributed, "exempt": exempt, "records": total},
            "evidence_reach": reach,
            "voice_mix": voices,
            "source_concentration": concentration,
            "tag_counts": [{"tag": t, "records": n} for t, n in tags],
            "uncited_paragraphs": {k: {"uncited": u, "counted": c}
                                   for k, (u, c) in density.items()},
        }, indent=2))
    else:
        for p in errors:
            print(f"ERROR   {p.code}: {p.message}")
        for p in warnings:
            print(f"WARNING {p.code}: {p.message}")
        for code, count in sorted(suppressed.items()):
            print(f"GRANDFATHERED {code}: {count} problem(s) downgraded by state.json")
        for code in refused:
            why = ("a run cannot vouch for its own demo mark" if code == "DEMO_MARK_INVALID"
                   else "a run cannot waive this on a customer's behalf")
            print(f"REFUSED EXEMPTION {code}: may not be grandfathered; {why}")
        volunteered = exempt - unattributed
        print(f"ATTRIBUTION SURFACE: {unattributed} of {total} record(s) name no speaker_role "
              f"and carry a kind this validator does not ask for one. Nothing checks whose "
              f"words those are."
              + (f" {volunteered} further record(s) share those kinds and name a role anyway, "
                 f"so the kind does not decide it." if volunteered else ""))
        print(f"EVIDENCE REACH: of {reach['records']} record(s), {len(reach['prose_only'])} "
              f"appear in prose no node rests on, {len(reach['node_only'])} support a node and "
              f"are explained in no prose, {len(reach['neither'])} are cited by neither. None of "
              f"the three is a defect; --json lists them.")
        parts = ", ".join(f"{v} {n}" for v, n in sorted(voices["overall"].items()))
        worst = voices["most_concentrated"]
        if worst:
            tail = (f" Most concentrated node: {worst[0]}, {worst[2]} of {worst[3]} record(s) "
                    f"{worst[1]}.")
        elif voices["by_node"]:
            # by_node is non-empty but nothing in it reached the two-record floor voice_mix
            # requires to call a node concentrated — "no node cites a record" would be false
            # here, so it gets its own sentence rather than reusing that one.
            tail = (" Every node citing evidence names only one record each; concentration "
                     "needs at least two to compare.")
        else:
            tail = " No node cites a record."
        print(f"VOICE CONCENTRATION: of {voices['records']} record(s), "
              f"{parts or 'none classified'}.{tail} Not a defect; --json lists every node.")

        # Only the first five are named. Eight node descriptions is a paragraph, and the ones a
        # reader most needs are at the front — `source_concentration` sorts by fewest systems and
        # then by how dominated the node is, so the least independently sourced node is first.
        # Says "first 5 of 8" rather than trailing off, like TAG COVERAGE: "5 of 8" and "5 of 40"
        # read very differently.
        shown = concentration["flagged"][:5]
        # Every entry carries both breakdowns because three different tests can name a node and
        # the line has to show a reader which one did. The document count is what separates the
        # two shapes that must not be conflated — SOL-28's six records are one document six times,
        # SOL-25's six are six different Productboard items in one channel — and without the
        # system share, SOL-6 would appear on the line with nothing on it explaining why.
        listed = "; ".join(
            f"{e['id']} {e['records']} record(s): {e['systems']} system(s), "
            f"{e['top_system_records']} from {e['top_system']}; "
            f"{e['documents']} document(s), {e['top_records']} from {e['top_document']}"
            for e in shown)
        if not concentration["nodes"]:
            detail = "; no node cites a record."
        elif not concentration["flagged"]:
            detail = "."
        elif len(concentration["flagged"]) > len(shown):
            detail = f"; first {len(shown)} of {len(concentration['flagged'])}: {listed}."
        else:
            detail = f"; {listed}."
        print(f"SOURCE CONCENTRATION: {len(concentration['flagged'])} of "
              f"{concentration['nodes']} evidenced node(s) rest on "
              f"{validate.SINGLE_SYSTEM_MAX} source system(s) or fewer, or draw "
              f"{int(validate.DOMINANT_SYSTEM_SHARE * 100)}% or more of "
              f"{validate.DOMINANCE_FLOOR}+ records from one system or "
              f"{int(validate.DOMINANT_DOCUMENT_SHARE * 100)}% from one document"
              + detail
              + " Not a defect: one document, or one system, can be the whole honest support for "
                "a claim, and this counts how independently a node was sourced, not whether that "
                "is enough. --json lists every node.")

        # The weakest of the four disclosures on purpose: a tag with many records and no table
        # anywhere is not something this validator can tell apart from a tag with many records
        # and a perfectly good table — that distinction lives in the synthesis prose, not the
        # ledger. So it states the count and stops. Only the top 10 are named here; a run with
        # more than that says so explicitly rather than trailing off, since "10 of 200" reads
        # very differently from "10 of 11".
        top_n = tags[:10]
        listed = ", ".join(f"{t} {n}" for t, n in top_n)
        if not tags:
            detail = "."
        elif len(tags) > 10:
            detail = f"; top 10 of {len(tags)} by record count: {listed}."
        else:
            detail = f"; most-cited: {listed}."
        print(f"TAG COVERAGE: {len(tags)} distinct tag(s)" + detail
              + " A tag with many records and no table in the synthesis is not a defect and is "
                "not checked; --json lists them all.")

        # A document with nothing to count is not named. Naming it would say "feedback.md 0 of 0"
        # on every run before synthesis, which reads as a document with a clean argument rather
        # than as a document that is a stub — and would put a filename in a clean run's stdout,
        # which is the thing the citation pass is careful never to do. A document that HAS prose
        # is named even when its count is zero: "0 of 12" is the run this disclosure is happiest
        # to report, and omitting it would leave a reader unable to tell it from a stub.
        stated = "; ".join(f"{name} {u} of {c}" for name, (u, c) in density.items() if c)
        print(f"UNCITED PARAGRAPHS: of {citations.PARAGRAPH_MIN_WORDS}+ words, naming no "
              f"record — "
              + (stated or "no prose counted")
              + ". Not a defect: it says where the argument rests on assertion, not that it is "
                "wrong to.")
        if not errors:
            # The run skill confirms a gate by itself only on seeing this line, so it is printed
            # for the verified demo and for nothing else. Absent means stop and ask.
            if mode.is_demo(state):
                print("demo run verified: it may confirm its own gates")
            print(f"OK — {len(warnings)} warning(s)")

    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
