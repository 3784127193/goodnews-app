"""Unit tests for Good Only's curation & clickbait/negative filters (stdlib unittest)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import refresh as r  # noqa: E402


class FilterTests(unittest.TestCase):
    def test_clickbait_caught(self):
        self.assertIsNotNone(r.clickbait_reason("You Won't Believe What Scientists Just Discovered!!"))
        self.assertIsNotNone(r.clickbait_reason("A MIND-BLOWING Miracle Cure for Everything"))
        self.assertIsNotNone(r.clickbait_reason("BREAKING NEWS SHOCKING DISCOVERY SCIENTISTS STUNNED TODAY"))
        self.assertIsNotNone(r.clickbait_reason("Why scientists are baffled by this 😱"))

    def test_clean_headlines_pass_clickbait(self):
        self.assertIsNone(r.clickbait_reason("Buddhist Kingdom Becomes 48th Nation to Eradicate Malaria"))
        self.assertIsNone(r.clickbait_reason("NASA Launches New Lunar Drone Mission — A First for Space Exploration"))
        self.assertIsNone(r.clickbait_reason("Community Garden Brings Fresh Produce to 500 Families"))

    def test_non_news_exclusions(self):
        self.assertTrue(r.NON_NEWS_RE.search("Your 2027 Weekly Horoscope: Free Will Astrology"))
        self.assertTrue(r.NON_NEWS_RE.search("Easy Weeknight Dinner Recipe With Three Ingredients"))
        self.assertTrue(r.NON_NEWS_RE.search("Holiday Gift Guide: 10 Gifts for Your Boss"))
        self.assertFalse(r.NON_NEWS_RE.search("Solar Panels Power Ohio Water Treatment Plant"))

    def test_negative_and_mitigation(self):
        raw_war, eff_war = r.negative_score("Missile strike kills 12 in overnight attack on city")
        self.assertGreaterEqual(eff_war, 4)
        raw_vax, eff_vax = r.negative_score("New vaccine helps prevent outbreak and protect communities")
        self.assertLess(eff_vax, raw_vax)

    def test_category_classification(self):
        self.assertEqual(
            r.classify("Thailand rooftop solar subsidy brings clean energy to homes", "Solar panels cut emissions", [], "environment"),
            "environment",
        )
        self.assertEqual(
            r.classify("New treatment vaccine approved for rare cancer patients", "Clinical trial shows recovery", [], "health"),
            "health",
        )
        self.assertEqual(
            r.classify("Wisconsin students can attend university tuition-free", "Families save on tuition", [], "community"),
            "community",
        )

    def test_url_normalization(self):
        u = r.normalize_url("http://Example.org/story/?utm_source=rss&utm_medium=x&id=2#frag")
        self.assertEqual(u, "https://example.org/story/?id=2")

    def test_parse_rss_fixture(self):
        xml = b"""<?xml version="1.0" encoding="UTF-8"?>
        <rss version="2.0"><channel><title>Test</title>
        <item><title>Clean Energy Milestone &amp;amp; More Good News</title><link>https://example.com/a</link>
        <description><![CDATA[<p>A town switched 100% to solar power &mdash; cutting emissions.</p>]]></description>
        <pubDate>Fri, 26 Dec 2026 10:00:00 GMT</pubDate></item>
        </channel></rss>"""
        items = r.parse_items(xml, {"name": "Test"})
        self.assertEqual(len(items), 1)
        self.assertIn("Good News", items[0]["title"])
        self.assertIn("solar power", items[0]["summary"])
        self.assertEqual(items[0]["publishedAt"], "2026-12-26T10:00:00Z")


if __name__ == "__main__":
    unittest.main()
