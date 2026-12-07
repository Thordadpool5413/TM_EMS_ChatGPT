import unittest
from import_baseline import (DEST, DEST_ID, CANDIDATE, parse_refs,
                             plan_updates, validate_destination)

SHA = "a" * 40
META = {"id": DEST_ID, "full_name": DEST, "private": True, "visibility": "private"}
ORIGIN = "https://github.com/" + DEST + ".git"


class TestImport(unittest.TestCase):
    def test_exact_private_destination(self):
        validate_destination(DEST, "refs/heads/main", "workflow_dispatch", META, ORIGIN)

    def test_public_destination_rejected(self):
        with self.assertRaisesRegex(RuntimeError, "Privacy gate"):
            validate_destination(DEST, "refs/heads/main", "workflow_dispatch",
                                 dict(META, private=False, visibility="public"), ORIGIN)

    def test_wrong_repo_branch_event_or_origin_rejected(self):
        for args in [
            ("other/repo", "refs/heads/main", "workflow_dispatch", META, ORIGIN),
            (DEST, "refs/heads/test", "workflow_dispatch", META, ORIGIN),
            (DEST, "refs/heads/main", "pull_request", META, ORIGIN),
            (DEST, "refs/heads/main", "workflow_dispatch", dict(META, id=1), ORIGIN),
            (DEST, "refs/heads/main", "workflow_dispatch", META, "https://github.com/other/repo"),
        ]:
            with self.assertRaises(RuntimeError):
                validate_destination(*args)

    def test_ref_plan_is_create_only(self):
        expected = {CANDIDATE: SHA, "refs/heads/legacy/main": SHA,
                    "refs/tags/legacy/v1": SHA}
        self.assertEqual(plan_updates(expected, {CANDIDATE: SHA}),
                         {k: v for k, v in expected.items() if k != CANDIDATE})
        with self.assertRaises(RuntimeError):
            plan_updates(expected, {CANDIDATE: "b" * 40})
        with self.assertRaises(RuntimeError):
            plan_updates({"refs/heads/main": SHA}, {})

    def test_ref_parser(self):
        self.assertEqual(parse_refs(SHA + "\trefs/heads/main"), {"refs/heads/main": SHA})
        with self.assertRaises(RuntimeError):
            parse_refs("bad refs/heads/main")
        with self.assertRaises(RuntimeError):
            parse_refs((SHA + " refs/heads/main\n") * 2)


if __name__ == "__main__":
    unittest.main()
