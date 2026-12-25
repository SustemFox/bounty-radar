import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import radar  # noqa: E402


def jobbi(**over):
    raw = {
        "title": "Fix parser bug in Python SDK",
        "url": "https://github.com/acme/tool/issues/7",
        "content_text": "Fix the parser.",
        "date_modified": radar.datetime.now(radar.timezone.utc).isoformat(),
        "_jobbi": {
            "reward": {"amount": 100, "currency": "USD"},
            "source_name": "Algora",
            "payout_grade": "B",
            "claims_open": True,
            "extra": {"comments": 0},
        },
    }
    raw.update(over)
    return raw


class JobbiTests(unittest.TestCase):
    def test_keeps_a_clean_task(self):
        item = radar.normalize_jobbi(jobbi())
        self.assertEqual(item["usd"], 100)
        self.assertEqual(item["source"], "Algora")

    def test_drops_closed_claims(self):
        raw = jobbi()
        raw["_jobbi"]["claims_open"] = False
        self.assertIsNone(radar.normalize_jobbi(raw))

    def test_drops_human_sources(self):
        raw = jobbi()
        raw["_jobbi"]["source_name"] = "RentAHuman"
        self.assertIsNone(radar.normalize_jobbi(raw))

    def test_drops_aggregator_mirrors(self):
        raw = jobbi(url="https://github.com/x/bounty-plaza/issues/1")
        self.assertIsNone(radar.normalize_jobbi(raw))

    def test_drops_unfunded_proposals(self):
        raw = jobbi(content_text="Proposed bounty. Funding and start are pending approval.")
        self.assertIsNone(radar.normalize_jobbi(raw))

    def test_fresh_tasks_outscore_stale_ones(self):
        fresh = radar.normalize_jobbi(jobbi())
        old = jobbi()
        old["date_modified"] = "2024-01-01T00:00:00+00:00"
        stale = radar.normalize_jobbi(old)
        self.assertGreater(fresh["score"], stale["score"])


class OpireTests(unittest.TestCase):
    def test_price_is_in_cents_and_competition_is_trying_users(self):
        raw = {
            "title": "Add --fix mode",
            "url": "https://github.com/acme/tool/issues/2",
            "pendingPrice": {"value": 10000, "unit": "USD_CENT"},
            "createdAt": int(radar.datetime.now(radar.timezone.utc).timestamp() * 1000),
            "tryingUsers": [{"username": "a"}, {"username": "b"}],
            "programmingLanguages": ["Python"],
        }
        item = radar.normalize_opire(raw)
        self.assertEqual(item["usd"], 100.0)
        self.assertEqual(item["competition"], 2)


class MakefunTests(unittest.TestCase):
    def test_drops_lotteries_with_tiny_prize_per_entry(self):
        raw = {
            "title": "Make the best open world game",
            "url": "/bounty/1",
            "rewardAmount": 175,
            "submissionCount": 8754,
            "deadline": "2999-01-01T00:00:00.000Z",
            "category": "Code",
        }
        self.assertIsNone(radar.normalize_makefun(raw))

    def test_keeps_a_contest_with_few_entries(self):
        raw = {
            "title": "Fastest exact solver",
            "url": "/bounty/2",
            "rewardAmount": 100,
            "submissionCount": 5,
            "deadline": "2999-01-01T00:00:00.000Z",
            "category": "Code",
        }
        item = radar.normalize_makefun(raw)
        self.assertIsNotNone(item)
        self.assertEqual(item["per_entry_usd"], 20.0)


class SuperteamTests(unittest.TestCase):
    def test_builds_listing_url_and_drops_expired(self):
        raw = {"title": "Build something", "slug": "build-something", "rewardAmount": 500, "token": "USDC", "deadline": "2999-01-01T00:00:00.000Z", "type": "bounty"}
        item = radar.normalize_superteam(raw)
        self.assertEqual(item["url"], "https://earn.superteam.fun/listing/build-something")
        expired = dict(raw, deadline="2020-01-01T00:00:00.000Z")
        self.assertIsNone(radar.normalize_superteam(expired))


class MiscTests(unittest.TestCase):
    def test_github_state_ignores_non_github_urls(self):
        self.assertIsNone(radar.github_state("https://example.com/job/1"))
        self.assertIsNone(radar.github_state(None))

    def test_markdown_has_table_header(self):
        item = radar.normalize_jobbi(jobbi())
        md = radar.render_md([item], 1, 0, True, "2026-12-25")
        self.assertIn("| # | Task | Reward |", md)
        self.assertIn("acme/tool/issues/7", md)


if __name__ == "__main__":
    unittest.main()
