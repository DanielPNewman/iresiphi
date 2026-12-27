"""Exercise audit failures without relying on today's registry contents."""
import unittest
from unittest.mock import patch

import advisories


class Audit(unittest.TestCase):
    def setUp(self):
        self.report = {
            "vulnerabilities": {"count": 1, "list": [
                {"package": {"name": "example", "version": "1"}, "advisory": {"id": "id"}}
            ]},
            "warnings": {},
        }

    def test_advisory_needs_exact_acceptance(self):
        advisories.check(self.report, {("example", "1", "id")})
        for accepted in (set(), {("example", "2", "id")}):
            with self.assertRaises(SystemExit):
                advisories.check(self.report, accepted)

    def test_yanked(self):
        self.report["warnings"]["yanked"] = [{"package": {"name": "example", "version": "1"}}]
        with self.assertRaises(SystemExit):
            advisories.check(self.report, {("example", "1", "id")})

    def test_registry_unreachable(self):
        with patch.object(advisories, "urlopen", side_effect=OSError):
            with self.assertRaises(OSError):
                advisories.registry("example")


if __name__ == "__main__":
    unittest.main()
