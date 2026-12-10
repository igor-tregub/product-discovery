import json
import unittest
from pathlib import Path

from scripts.discovery_lib import manifest, validate


def entry(**over):
    base = {
        "filename": "interviews-q2.pdf",
        "step": "feedback",
        "what_it_is": "call transcript, Acme wholesale ops",
        "date": "2026-05-14",
        "placed": "2026-08-17",
    }
    base.update(over)
    return base


def codes(problems):
    return [p.code for p in problems]


class SkeletonTests(unittest.TestCase):
    def test_a_new_file_gets_a_stub(self):
        out = manifest.skeleton({"files": []}, ["notes.md"])
        self.assertEqual(out["files"][0]["filename"], "notes.md")

    def test_stub_fields_are_invalid_until_filled_in(self):
        # A stub that validated clean would let an undescribed file through, which is the
        # whole thing the manifest exists to prevent. Every stub field must be named in its
        # own problem: what_it_is used to pass, because its sentinel line is non-empty and the
        # rule only asked for non-empty, so a PM told about step and date fixed those two and
        # committed "FILL_ME — what this file IS" as the permanent record of the file.
        stub = manifest.skeleton({"files": []}, ["notes.md"])["files"][0]
        problems = manifest.check({"files": [stub]})
        self.assertIn("MANIFEST_BAD_ENTRY", codes(problems))
        for field in ("step", "what_it_is", "date", "placed"):
            self.assertTrue(
                [p for p in problems if f"{field} is still" in p.message],
                f"{field} was left carrying {manifest.UNFILLED} and nothing said so")

    def test_any_field_left_carrying_the_sentinel_is_an_error(self):
        # The rule is about the sentinel, not about the three fields skeleton() happens to
        # stub today: a list that has to be kept in step with skeleton() is how a check
        # quietly stops covering a field.
        problems = manifest.check({"files": [entry(account=manifest.UNFILLED)]})
        self.assertIn("MANIFEST_BAD_ENTRY", codes(problems))
        self.assertIn("account is still", problems[0].message)

    def test_a_padded_filename_does_not_get_a_second_stub(self):
        # skeleton() derived the known names unstripped while check() stripped, so a stray
        # space made it append a stub for a file already declared — a document check() then
        # rejected as a duplicate.
        out = manifest.skeleton({"files": [entry(filename=" notes.md ")]}, ["notes.md"])
        self.assertEqual(len(out["files"]), 1)

    def test_skeleton_does_not_iterate_a_non_list_files(self):
        # {"files": "nope"} used to walk the string and stub n, o, p and e as filenames.
        out = manifest.skeleton({"files": "nope"}, ["a.md"])
        self.assertEqual([f["filename"] for f in out["files"]], ["a.md"])

    def test_existing_entries_are_preserved_untouched(self):
        existing = {"files": [entry()]}
        out = manifest.skeleton(existing, ["interviews-q2.pdf"])
        self.assertEqual(out["files"], [entry()])

    def test_existing_entries_keep_their_order_and_new_ones_append(self):
        existing = {"files": [entry(filename="b.md"), entry(filename="a.md")]}
        out = manifest.skeleton(existing, ["a.md", "b.md", "c.md"])
        self.assertEqual([f["filename"] for f in out["files"]], ["b.md", "a.md", "c.md"])

    def test_a_listed_file_absent_from_the_folder_is_left_alone(self):
        # Decision 11: the manifest is authoritative. A missing file is not the
        # skeleton's business, and silently dropping the entry would edit the PM's document.
        out = manifest.skeleton({"files": [entry()]}, [])
        self.assertEqual(len(out["files"]), 1)

    def test_an_absent_manifest_is_treated_as_empty(self):
        self.assertEqual(len(manifest.skeleton(None, ["a.md"])["files"]), 1)

    def test_a_generated_stub_is_plain_ascii(self):
        # manifest_skeleton.py prints with json.dumps(indent=2), which escapes non-ASCII, so
        # an em-dash in the stub reached the PM as — in the very document they then hand
        # edit. ensure_ascii=False was rejected: it writes non-ASCII to stdout, which raises
        # UnicodeEncodeError under an ASCII locale — a CLI that dies instead of a cosmetic
        # blemish. Only the generated fields; the filename is the PM's and may be anything.
        stub = manifest.skeleton({"files": []}, ["notes.md"])["files"][0]
        for key, value in stub.items():
            if key == "filename":
                continue
            with self.subTest(key=key):
                self.assertTrue(value.isascii(), f"{key} prints escaped: {value!r}")
        self.assertIn("never what it shows", stub["what_it_is"])


class CheckTests(unittest.TestCase):
    def test_a_good_manifest_is_clean(self):
        self.assertEqual(manifest.check({"files": [entry()]}), [])

    def test_files_must_be_a_list(self):
        self.assertIn("MANIFEST_BAD_ENTRY", codes(manifest.check({"files": "nope"})))

    def test_an_absent_manifest_has_nothing_to_report(self):
        # No manifest is not a manifest problem: the run may legitimately have no input files,
        # and reporting "files must be a list" for a missing key would fail every such run.
        self.assertEqual(manifest.check(None), [])
        self.assertEqual(manifest.check({}), [])

    def test_a_non_dict_entry_is_reported_not_raised(self):
        # The gate CLI has to print this, not traceback on it.
        problems = manifest.check({"files": ["not-a-dict"]})
        self.assertIn("MANIFEST_BAD_ENTRY", codes(problems))
        self.assertIn("entry 0", problems[0].message)

    def test_a_filename_must_be_a_string(self):
        # 123 and ["a.pdf"] used to validate clean and land in filenames() as '123' and
        # "['a.pdf']" — names that can never match a file the PM actually dropped.
        for value in (123, ["a.pdf"], {"n": 1}, True):
            with self.subTest(filename=value):
                problems = manifest.check({"files": [entry(filename=value)]})
                self.assertIn("MANIFEST_BAD_ENTRY", codes(problems))
                self.assertIn("filename", problems[0].message)

    def test_a_filename_may_not_be_a_path(self):
        # `../../.ssh/id_rsa` and `/etc/passwd` used to declare clean, and a record citing the
        # same string passed too. manifest_skeleton.py lists top-level regular files and does
        # not recurse, so a separator in a declared name can never name a file it would stub —
        # the declared vocabulary is the things that can actually sit in inbox/local.
        for value in ("../../.ssh/id_rsa", "/etc/passwd", "sub/notes.md", ".", ".."):
            with self.subTest(filename=value):
                problems = manifest.check({"files": [entry(filename=value)]})
                self.assertIn("MANIFEST_BAD_ENTRY", codes(problems))
                self.assertIn("filename", problems[0].message)

    def test_an_ordinary_filename_with_dots_in_it_is_still_fine(self):
        # The rule is about separators and the two directory names, not about dots: a leading
        # dot and a double extension are both real files a PM may drop.
        for value in (".env.example", "notes.tar.gz", "a..b.pdf"):
            with self.subTest(filename=value):
                self.assertEqual(manifest.check({"files": [entry(filename=value)]}), [])

    def test_an_impossible_date_is_an_error(self):
        # A shape match passes 2026-02-30 and 9999-99-99. Where such a date reaches a record
        # it fails later as BAD_DATE naming a record id, not the manifest entry to edit; where
        # it does not, the tracked record of when the material was made just says 9999-99-99.
        for value in ("2026-02-30", "2026-13-45", "9999-99-99"):
            with self.subTest(date=value):
                self.assertIn("MANIFEST_BAD_ENTRY", codes(manifest.check({"files": [entry(date=value)]})))

    def test_an_unpadded_date_is_an_error(self):
        # datetime.strptime("2026-5-4", "%Y-%m-%d") parses cleanly, so the parse alone would
        # let this through. schema/input-manifest.schema.json requires "^\\d{4}-\\d{2}-\\d{2}$",
        # and the same unknown-key pass rejected a typo'd key for exactly this reason: letting
        # check() diverge from the schema is worse than a strict PM-facing error.
        problems = manifest.check({"files": [entry(date="2026-5-4")]})
        self.assertIn("MANIFEST_BAD_ENTRY", codes(problems))

    def test_an_unpadded_date_and_an_impossible_date_read_differently(self):
        # A PM who typed 2026-5-4 has a different problem than one who typed 2026-02-30, and
        # should be told which one they have rather than a single interchangeable message.
        shape_message = manifest.check({"files": [entry(date="2026-5-4")]})[0].message
        calendar_message = manifest.check({"files": [entry(date="2026-02-30")]})[0].message
        self.assertNotEqual(shape_message, calendar_message)

    def test_a_well_formed_padded_date_is_accepted(self):
        self.assertEqual(manifest.check({"files": [entry(date="2026-05-14")]}), [])

    def test_placed_must_be_a_real_date(self):
        # placed becomes the record's export_date and feeds the staleness arithmetic.
        self.assertIn("MANIFEST_BAD_ENTRY", codes(manifest.check({"files": [entry(placed="soon")]})))
        self.assertIn("MANIFEST_BAD_ENTRY", codes(manifest.check({"files": [entry(placed="2026-02-30")]})))

    def test_placed_must_also_be_zero_padded(self):
        problems = manifest.check({"files": [entry(placed="2026-5-4")]})
        self.assertIn("MANIFEST_BAD_ENTRY", codes(problems))

    def test_placed_unpadded_and_impossible_read_differently(self):
        shape_message = manifest.check({"files": [entry(placed="2026-5-4")]})[0].message
        calendar_message = manifest.check({"files": [entry(placed="2026-02-30")]})[0].message
        self.assertNotEqual(shape_message, calendar_message)

    def test_a_placed_date_may_be_a_real_one(self):
        self.assertEqual(manifest.check({"files": [entry(placed="2026-05-20")]}), [])

    def test_a_key_the_schema_does_not_define_is_an_error(self):
        # `plcaed` for `placed` leaves the field the PM meant to set silently absent, and the
        # record's export_date quietly falls back to whatever the collector chooses.
        problems = manifest.check({"files": [entry(plcaed="2026-05-20")]})
        self.assertIn("MANIFEST_BAD_ENTRY", codes(problems))
        self.assertIn("plcaed", problems[0].message)

    def test_step_must_be_one_of_three(self):
        self.assertIn("MANIFEST_BAD_ENTRY", codes(manifest.check({"files": [entry(step="ignored")]})))

    def test_an_unhashable_step_is_reported_not_raised(self):
        # `step not in STEPS` tested against a set, so a list raised "cannot use 'list' as a
        # set element" — the gate CLI tracebacks and the PM learns nothing. A list where a
        # string belongs is a plausible hand-edit and is what an LLM emits over-structuring
        # the field. check() reports where its siblings would raise, as _files() already does.
        for value in (["feedback"], {"feedback": True}, 3):
            with self.subTest(step=value):
                problems = manifest.check({"files": [entry(step=value)]})
                self.assertIn("MANIFEST_BAD_ENTRY", codes(problems))
                self.assertTrue([p for p in problems if "step" in p.message])

    def test_date_must_be_iso(self):
        self.assertIn("MANIFEST_BAD_ENTRY", codes(manifest.check({"files": [entry(date="May 2026")]})))

    def test_what_it_is_must_be_non_empty(self):
        self.assertIn("MANIFEST_BAD_ENTRY", codes(manifest.check({"files": [entry(what_it_is="  ")]})))

    def test_what_it_is_must_be_a_string(self):
        # str(value or "") let 123 through, so the permanent tracked record of what a file
        # was could read `123`. The same rule already holds for filename. It also closes the
        # sentinel scan's blind spot: that scan only inspects top-level str values, so
        # ["FILL_ME"] carried the placeholder past it into the committed manifest.
        for value in (123, ["FILL_ME"], {"x": "FILL_ME"}, True):
            with self.subTest(what_it_is=value):
                problems = manifest.check({"files": [entry(what_it_is=value)]})
                self.assertIn("MANIFEST_BAD_ENTRY", codes(problems))
                self.assertTrue([p for p in problems if "what_it_is" in p.message])

    def test_an_account_must_be_a_string_or_null(self):
        # The schema says ["string", "null"], and a non-string account hides a nested
        # sentinel from the top-level-str-only scan exactly as what_it_is did.
        for value in (123, ["acme"], {"x": "FILL_ME"}):
            with self.subTest(account=value):
                problems = manifest.check({"files": [entry(account=value)]})
                self.assertIn("MANIFEST_BAD_ENTRY", codes(problems))
                self.assertTrue([p for p in problems if "account" in p.message])

    def test_an_account_may_be_a_string_or_absent_or_null(self):
        # Optional and free-text: emptiness is not this check's business, only the type is.
        self.assertEqual(manifest.check({"files": [entry(account="Acme")]}), [])
        self.assertEqual(manifest.check({"files": [entry(account=None)]}), [])

    def test_a_named_source_must_be_a_known_one(self):
        self.assertIn("MANIFEST_BAD_ENTRY", codes(manifest.check({"files": [entry(source="jria")]})))

    def test_an_unhashable_source_is_reported_not_raised(self):
        # Same crash as step: `source not in SOURCES` raised TypeError on a list or a dict.
        for value in (["jira"], {"jira": True}, 3):
            with self.subTest(source=value):
                problems = manifest.check({"files": [entry(source=value)]})
                self.assertIn("MANIFEST_BAD_ENTRY", codes(problems))
                self.assertTrue([p for p in problems if "source" in p.message])

    def test_a_named_source_may_be_a_known_one(self):
        self.assertEqual(manifest.check({"files": [entry(source="productboard")]}), [])

    def test_a_url_must_be_http(self):
        self.assertIn("MANIFEST_BAD_ENTRY", codes(manifest.check({"files": [entry(url="notes.pdf")]})))

    def test_a_null_url_is_fine_and_is_what_makes_a_file_unverifiable(self):
        self.assertEqual(manifest.check({"files": [entry(url=None)]}), [])

    def test_two_entries_for_one_filename_is_an_error(self):
        # Dispatch is per file. Two entries means one file collected twice under two
        # descriptions, and the dedup key would not catch it because the excerpts differ.
        problems = manifest.check({"files": [entry(), entry(step="solutioning")]})
        self.assertIn("MANIFEST_DUPLICATE_FILE", codes(problems))

    def test_the_message_names_the_file_and_the_field(self):
        # "invalid manifest" is not actionable at twenty files.
        message = manifest.check({"files": [entry(date="soon")]})[0].message
        self.assertIn("interviews-q2.pdf", message)
        self.assertIn("date", message)


class FilenamesTests(unittest.TestCase):
    def test_filenames_lists_every_declared_file(self):
        m = {"files": [entry(), entry(filename="b.md")]}
        self.assertEqual(manifest.filenames(m), {"interviews-q2.pdf", "b.md"})

    def test_filenames_of_an_absent_manifest_is_empty(self):
        self.assertEqual(manifest.filenames(None), set())

    def test_filenames_does_not_crash_on_a_malformed_entry(self):
        # check() tolerates a non-dict entry and reports MANIFEST_BAD_ENTRY. Task 4 calls both
        # functions against the same manifest; if filenames() raised where check() reports, a
        # malformed manifest would crash the gate CLI instead of failing it cleanly.
        self.assertEqual(manifest.filenames({"files": ["not-a-dict", entry()]}), {"interviews-q2.pdf"})

    def test_filenames_does_not_crash_on_a_non_list_files(self):
        # Task 4 calls filenames() before check(), and its caller only guards that the
        # document is a dict, so {"files": 5} raised TypeError where check() reports.
        self.assertEqual(manifest.filenames({"files": 5}), set())
        self.assertEqual(manifest.filenames({"files": "nope"}), set())

    def test_filenames_and_check_agree_on_a_padded_filename(self):
        # check() stripped the name and filenames() did not. One stray space made check()
        # return clean while Task 4 compared a stripped local_ref against " interviews-q2.pdf "
        # and reported UNKNOWN_LOCAL_REF — a hard gate failure naming a file the PM can see
        # declared, with no diagnostic path back to the space.
        document = {"files": [entry(filename=" interviews-q2.pdf ")]}
        self.assertEqual(manifest.check(document), [])
        self.assertEqual(manifest.filenames(document), {"interviews-q2.pdf"})

    def test_a_padding_only_difference_is_still_a_duplicate(self):
        problems = manifest.check({"files": [entry(), entry(filename=" interviews-q2.pdf ")]})
        self.assertIn("MANIFEST_DUPLICATE_FILE", codes(problems))

    def test_a_non_string_filename_is_not_a_declared_name(self):
        # str(123) would put '123' in the set for Task 4 to match a local_ref against.
        self.assertEqual(manifest.filenames({"files": [entry(filename=123)]}), set())


class SchemaParityTests(unittest.TestCase):
    def test_entry_keys_are_the_schema_s_entry_properties(self):
        # ENTRY_KEYS is a hand-kept literal, correct today. Add a property to the schema and
        # forget the literal and check() rejects every manifest using the new field with a
        # message that is actively false — telling the PM a key is "not in the manifest
        # schema" when the schema defines it. Read here and never at runtime: nothing in this
        # repo validates JSON Schema in Python, and reading a file in a test is not that.
        # Located from __file__, not the CWD, so it passes wherever it is run from.
        path = Path(__file__).resolve().parents[1] / "schema" / "input-manifest.schema.json"
        schema = json.loads(path.read_text(encoding="utf-8"))
        properties = schema["properties"]["files"]["items"]["properties"]
        self.assertEqual(set(properties), manifest.ENTRY_KEYS)

    def test_the_schema_requires_what_check_requires(self):
        # Two statements of one rule, in two languages, read by two different consumers: the
        # subagent is held to the schema and the PM's manifest is held to check(). Drift means
        # a manifest the gate rejects and the schema calls complete, or the reverse.
        path = Path(__file__).resolve().parents[1] / "schema" / "input-manifest.schema.json"
        schema = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(set(schema["properties"]["files"]["items"]["required"]),
                         manifest.REQUIRED_KEYS)

    def test_manifest_sources_match_schema(self):
        # SOURCES lives in validate.py, the schema's enum in JSON, and check() accepts
        # SOURCES minus "mcp" (an mcp record is reached live, never placed as a file).
        path = Path(__file__).resolve().parents[1] / "schema" / "input-manifest.schema.json"
        schema = json.loads(path.read_text(encoding="utf-8"))
        enum = schema["properties"]["files"]["items"]["properties"]["source"]["enum"]
        self.assertEqual(len(enum), len(set(enum)))
        self.assertEqual(set(enum), validate.SOURCES - {"mcp"})

    def test_mcp_source_is_refused_in_a_manifest(self):
        problems = manifest.check({"files": [entry(source="mcp")]})
        self.assertTrue([p for p in problems if "source" in p.message],
                        "an mcp source in a manifest was not reported as a source problem")


class PlacedIsRequiredTests(unittest.TestCase):
    """`placed` becomes `export_date`, which validate.py demands on every file-mode record.

    Optional here it produced a manifest that passed its own check and a fragment where every
    record failed MISSING_EXPORT_DATE at the gate — with the error pointing at the records
    rather than at the field nobody filled in.
    """

    def test_an_entry_without_placed_is_reported(self):
        no_placed = {k: v for k, v in entry().items() if k != "placed"}
        problems = manifest.check({"files": [no_placed]})
        self.assertIn("MANIFEST_BAD_ENTRY", codes(problems))
        self.assertTrue([p for p in problems if "placed is required and missing" in p.message],
                        [p.message for p in problems])

    def test_a_null_placed_reads_as_missing_not_as_malformed(self):
        # Explicit null is how a hand-edit removes a value without removing the key, so it is
        # the same problem as an absent key and must read as one. Routed to the date-shape
        # check instead it reports "must look like YYYY-MM-DD, got None", which tells a PM
        # their date is wrong when in fact they never set one.
        problems = manifest.check({"files": [entry(placed=None)]})
        self.assertTrue([p for p in problems if "placed is required and missing" in p.message],
                        [p.message for p in problems])

    def test_the_message_says_why_the_field_matters(self):
        no_placed = {k: v for k, v in entry().items() if k != "placed"}
        message = " ".join(p.message for p in manifest.check({"files": [no_placed]}))
        self.assertIn("export_date", message)

    def test_a_complete_entry_still_passes(self):
        self.assertEqual(manifest.check({"files": [entry()]}), [])

    def test_every_required_key_is_one_check_actually_enforces(self):
        # REQUIRED_KEYS is otherwise read only by the schema parity test, which would let the
        # constant, the schema and check()'s behaviour agree with each other while none of them
        # matched the code — a declaration answerable to nothing.
        for key in manifest.REQUIRED_KEYS:
            with self.subTest(key=key):
                without = {k: v for k, v in entry().items() if k != key}
                problems = manifest.check({"files": [without]})
                self.assertTrue(
                    [p for p in problems if key in p.message],
                    f"check() accepts an entry with no {key!r}, but REQUIRED_KEYS says it is "
                    f"required")

    def test_no_other_key_is_silently_mandatory(self):
        # The mirror: an optional key that check() secretly demands would reject a manifest the
        # schema calls complete, and the PM would have nothing telling them which field to add.
        for key in sorted(manifest.ENTRY_KEYS - manifest.REQUIRED_KEYS):
            with self.subTest(key=key):
                without = {k: v for k, v in entry().items() if k != key}
                self.assertEqual(manifest.check({"files": [without]}), [],
                                 f"{key!r} is optional but check() rejects an entry without it")

    def test_the_skeleton_stubs_it_so_the_pm_is_asked(self):
        # Without the stub the PM is never prompted, and the default path is a clean manifest
        # whose records all fail at the gate.
        stub = manifest.skeleton({"files": []}, ["notes.md"])["files"][0]
        self.assertEqual(stub["placed"], manifest.UNFILLED)


if __name__ == "__main__":
    unittest.main()
