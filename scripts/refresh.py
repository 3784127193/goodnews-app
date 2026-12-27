#!/usr/bin/env python3
"""
Good Only — Good-news feed aggregator & positive-impact curator.

Zero third-party dependencies (Python 3.10+ standard library only).
Fetches public RSS feeds concurrently, applies:
  1. Non-news & format exclusions (horoscopes, recipes, sponsored posts, obituaries)
  2. Clickbait & sensationalism blocklist (title hype patterns, ALL-CAPS spam, !!!)
  3. Negative / hard-news topic filter with mitigation-awareness
  4. Positive-impact gating (required for general-interest feeds)
  5. Category classification (science, environment, kindness, community, health)
  6. Deduplication (URL normalization + title-token similarity) & per-source caps

Writes data/stories.json with transparent telemetry per source.
Respects standard HTTP_PROXY / HTTPS_PROXY environment variables (used locally;
GitHub-hosted runners connect directly by default).
"""
from __future__ import annotations

import concurrent.futures
import email.utils
import hashlib
import html
import json
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

ROOT_DIR = Path(__file__).resolve().parent.parent
OUT_PATH = ROOT_DIR / "data" / "stories.json"

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36 GoodOnlyCurator/1.0"
)

MAX_PER_SOURCE = {
    "ggg": 48,
    "gnn": 36,
    "tbi": 30,
}
DEFAULT_MAX_PER_SOURCE = 30
MAX_AGE_DAYS = 45
MAX_STORIES = 210

SOURCES = [
    {
        "id": "ggg",
        "name": "Good Good Good",
        "homepage": "https://www.goodgoodgood.co/",
        "feed": "https://www.goodgoodgood.co/rss/",
        "trusted": True,
        "hint": "kindness",
        "blurb": "Positive news, good deeds and hopeful solutions from around the world.",
    },
    {
        "id": "gnn",
        "name": "Good News Network",
        "homepage": "https://www.goodnewsnetwork.org/",
        "feed": "https://www.goodnewsnetwork.org/feed/",
        "trusted": True,
        "hint": "kindness",
        "blurb": "Good news stories of science, health, environment, heroes and community since 1997.",
    },
    {
        "id": "gnn-health",
        "name": "Good News Network — Health",
        "homepage": "https://www.goodnewsnetwork.org/category/health/",
        "feed": "https://www.goodnewsnetwork.org/category/health/feed/",
        "trusted": True,
        "hint": "health",
        "blurb": "Dedicated health, medicine and wellbeing desk of Good News Network.",
        "cap": 24,
    },
    {
        "id": "rtbc",
        "name": "Reasons to be Cheerful",
        "homepage": "https://www.reasonstobecheerful.world/",
        "feed": "https://www.reasonstobecheerful.world/feed/",
        "trusted": True,
        "hint": "community",
        "blurb": "Solutions journalism, bright ideas and progress on society's toughest challenges.",
    },
    {
        "id": "optimist",
        "name": "Optimist Daily",
        "homepage": "https://www.optimistdaily.com/",
        "feed": "https://www.optimistdaily.com/feed",
        "trusted": True,
        "hint": "science",
        "blurb": "Optimistic solutions and constructive news from around the globe.",
    },
    {
        "id": "tbi",
        "name": "The Better India",
        "homepage": "https://www.thebetterindia.com/",
        "feed": "https://www.thebetterindia.com/feed/",
        "trusted": True,
        "hint": "community",
        "blurb": "Stories of positive change, innovation and everyday heroes across India.",
    },
    {
        "id": "heco",
        "name": "Happy Eco News",
        "homepage": "https://happyeconews.com/",
        "feed": "https://happyeconews.com/feed/",
        "trusted": True,
        "hint": "environment",
        "blurb": "Positive environmental news, clean energy and ecological restoration.",
    },
    {
        "id": "nasa",
        "name": "NASA",
        "homepage": "https://www.nasa.gov/",
        "feed": "https://www.nasa.gov/news-release/feed/",
        "trusted": False,
        "hint": "science",
        "blurb": "Space missions, astronomy and space-agency discoveries (keyword-filtered).",
    },
    {
        "id": "sciencedaily",
        "name": "ScienceDaily",
        "homepage": "https://www.sciencedaily.com/",
        "feed": "https://www.sciencedaily.com/rss/top/science.xml",
        "trusted": False,
        "hint": "science",
        "blurb": "Research news and breakthroughs (strict positive-benefit keyword gate applied).",
    },
    {
        "id": "physorg",
        "name": "Phys.org",
        "homepage": "https://phys.org/",
        "feed": "https://phys.org/rss-feed/",
        "trusted": False,
        "hint": "science",
        "blurb": "Science and technology research news (strict positive-benefit keyword gate applied).",
    },
    {
        "id": "un",
        "name": "UN News",
        "homepage": "https://news.un.org/en/",
        "feed": "https://news.un.org/feed/subscribe/en/news/all/rss.xml",
        "trusted": False,
        "hint": "community",
        "blurb": "United Nations humanitarian, development and progress stories (filtered for solutions).",
    },
    {
        "id": "medxp",
        "name": "Medical Xpress",
        "homepage": "https://medicalxpress.com/",
        "feed": "https://medicalxpress.com/rss-feed/breaking/",
        "trusted": False,
        "hint": "health",
        "blurb": "Medical research and clinical breakthroughs (filtered for treatments and benefits).",
        "extraGate": r"(?:\bcures?\b|\bcured\b|\btreatment\b|\btherapy\b|\bvaccine\w*\b|\bbreakthrough\w*\b|\btrials? (?:show|found|suggest)|\bclinical trial\b|\bnew test\b|\bdetects?\b|\bprevents?\b|\breduces?\b.{0,30}\b(risk|symptoms|pain|inflammation)\b|\bimproves?\b.{0,25}\b(survival|recovery|memory|hearing|vision|mobility)\b|\bhelps?\b.{0,25}\b(patients|brain|heart|immune|muscle|bones)\b)",
    },
]

# ---------------------------------------------------------------------------
# Filter rules
# ---------------------------------------------------------------------------

NON_NEWS_RE = re.compile(
    r"\b("
    r"horoscope|astrology|crossword|sudoku|wordle|quordle|"
    r"recipe|recipes|how to cook|dinner tonight|weeknight dinner|baking recipe|"
    r"gift guide|gift ideas|gifts for|holiday gift|shopping guide|prime day|black friday|cyber monday|"
    r"what we're reading|what were reading|what we're watching|host gifts|gifts to bring|"
    r"good news in history|on this day|"
    r"annual report|letter from the editor|correction:|obituary|"
    r"dies at \d+|has died|passes away|passed away|"
    r"sponsored content|advertorial|paid content|presented by|"
    r"podcast transcript|podcast:|gardening routine|tracing the history of|"
    r"who was the carnatic|came from persia|our 2026 report card|"
    r"\bstrippers?\b|sexual misconduct|anti-trans"
    r")\b",
    re.IGNORECASE,
)

CLICKBAIT_PATTERNS = [
    r"you won't believe",
    r"you wont believe",
    r"you'll never believe",
    r"youll never believe",
    r"won't believe what",
    r"what happened next",
    r"blow your mind",
    r"blows your mind",
    r"mind-blowing",
    r"mind blowing",
    r"jaw-dropping",
    r"jaw dropping",
    r"unbelievable",
    r"\bshocking\b",
    r"shockingly",
    r"scientists (are |were )?shocked",
    r"scientists (were |are )?stunned",
    r"scientists (were |are )?baffled",
    r"stunned scientists",
    r"baffled scientists",
    r"miracle cure",
    r"magic bullet",
    r"this one weird",
    r"don't want you to know",
    r"dont want you to know",
    r"bombshell",
    r"unhinged",
    r"epic fail",
    r"\bslams\b",
    r"\bblasts\b",
    r"rips into",
    r"\bdestroyed\b",
    r"\bshreds\b",
    r"\bshocking\b",
    r"😱",
    r"🤯",
]
CLICKBAIT_RE = re.compile("|".join(CLICKBAIT_PATTERNS), re.IGNORECASE)
ALLCAPS_RE = re.compile(r"\b[A-Z]{4,}(?:\s+[A-Z]{4,}){3,}\b")

SEVERE_NEGATIVE = {
    r"\bwar\b": 2, r"\bwarfare\b": 2, r"\bwar crimes?\b": 3,
    r"\bairstrikes?\b": 3, r"\bair strikes?\b": 3, r"\bmissiles?\b": 2, r"\bmissile strikes?\b": 4, r"\bkills\b": 3, r"\battacks?\b": 2,
    r"\bshelling\b": 3, r"\bdrone strike": 3, r"\bmilitary strike": 3,
    r"\bterror(?:ism|ist|ists| attack)?\b": 3, r"\bmassacre": 4, r"\bgenocide\b": 4,
    r"\bhostages?\b": 3, r"\bmass shooting": 4, r"\bshooting\b": 3, r"\bgunman\b": 3,
    r"\bmurder": 4, r"\bhomicide\b": 3, r"\bkilled\b": 3, r"\bkilling\b": 3,
    r"\bdeath toll\b": 4, r"\bfatalities\b": 3, r"\bfatal\b": 2, r"\bdeadly\b": 2,
    r"\bcrash(?:es|ed)?\b": 2, r"\bearthquake\b": 2, r"\btsunami\b": 3,
    r"\bfamine\b": 2, r"\bstarvation\b": 3, r"\bcholera\b": 2, r"\bebola\b": 2,
    r"\bmeasles outbreak\b": 2, r"\boutbreak\b": 2, r"\bpandemic\b": 2,
    r"\bsuicide\b": 3, r"\brape\b": 4, r"\bsexual assault\b": 4, r"\babuse\b": 3,
    r"\bmolest": 4, r"\btrafficking\b": 3, r"\barrested\b": 3, r"\bindicted\b": 3,
    r"\bconvicted\b": 3, r"\bsentenced\b": 3, r"\bprison sentence\b": 2,
    r"\blawsuit\b": 2, r"\bsued\b": 2, r"\bscandal\b": 2, r"\bcorruption\b": 2,
    r"\bbribery\b": 2, r"\blayoffs?\b": 2, r"\bjob cuts\b": 2, r"\bbankruptcy\b": 2,
    r"\brecession\b": 2, r"\btariffs?\b": 2, r"\btrade war\b": 3, r"\bcoup\b": 3,
    r"\briots?\b": 3, r"\brioting\b": 3, r"\bwildfires?\b": 2, r"\bfloods?\b": 2,
    r"\bflooding\b": 2, r"\bhurricane\b": 2, r"\btornado\b": 2, r"\btornadoes\b": 2,
    r"\bevacuated\b": 2, r"\bevacuations\b": 2, r"\bblackout\b": 2,
    r"\bcyberattack\b": 2, r"\bransomware\b": 2, r"\bdata breach\b": 2,
    r"\bhackers\b": 2, r"\bthreatens?\b": 1, r"\bthreat\b": 1,
    r"\bpollution\b": 1, r"\bemissions\b": 1,
    r"\bhidden threat\b": 4, r"\bozone hole\b": 4, r"\bcontagious cancer\b": 4,
    r"\bspreading\b": 2, r"\bcan't heal\b": 3, r"\bcannot heal\b": 3, r"\bworsening\b": 3,
}
SEVERE_COMPILED = [(re.compile(p, re.I), w) for p, w in SEVERE_NEGATIVE.items()]

MITIGATION_RE = re.compile(
    r"\b(prevent\w*|reduc\w*|cut|cuts|dropping|dropped|drops|falling|fell by|falls|"
    r"declin\w*|down from|end of|ending|end to|ends|eradicat\w*|eliminat\w*|halt\w*|"
    r"bans?\b|banning|curb\w*|combat\w*|tackl\w*|fight(?:ing)? (?:against|for)|"
    r"recovery from|recovering from|rebuild\w*|surviv\w*|vaccine|treatment|"
    r"new hope|solution\w*|avert\w*|avoid\w*|no longer|sav\w*|protect\w*|shield\w*|"
    r"safe from|resilien\w*|aid\b|funding for|funds for|restor\w*|tackles|beat|beating)\b",
    re.IGNORECASE,
)
ULTRA_SEVERE_RE = re.compile(
    r"\b(war crimes?|massacre|genocide|murder\w*|homicide|shooting|gunman|mass shooting|"
    r"death toll|rape|sexual assault|molest\w*|human trafficking|killed)\b",
    re.IGNORECASE,
)

# Required positive-benefit / breakthrough gate for non-dedicated feeds.
GENERAL_GATE_RE = re.compile(
    r"("
    r"\bcures?\b|\bcured\b|\btreatment\b|\bvaccine\w*\b|\bbreakthrough\w*\b|"
    r"\bdiscover(?:y|ies|ed|s)?\b|\bfirst-ever\b|\bfirst ever\b|\bfor the first time\b|"
    r"\bresearchers (?:develop|create|find|unveil|build)\w*\b|"
    r"\bscientists (?:develop|create|find|unveil|build)\w*\b|"
    r"\binnovation\w*\b|\bnew method\b|\bnew way to\b|"
    r"\bclean energy\b|\bsolar\b|\bwind (?:power|turbine|energy)\b|\brenewable\w*\b|"
    r"\bbatter(?:y|ies)\b|\brecycl\w*\b|\bbiodegradable\b|\breusable\b|"
    r"\bconservation\b|\bprotect(?:s|ed|ing)?\b|\brestor\w*\b|\brecovery\b|"
    r"\breforest\w*\b|\breintroduc\w*\b|\beradicat\w*\b|\beliminat\w*\b|"
    r"\b(?:reduc\w*|drop\w*|declin\w*|fall\w*)\b.{0,40}\b(emissions|poverty|disease|cancer|deaths|costs|waste|plastic|carbon)\b|"
    r"\bemissions\b.{0,20}\b(fall|drop|declin)\w*\b|"
    r"\b(?:saves?|saved|lifesaving|life-saving|improves|improved)\b.{0,30}\b(lives|health|patients|lives|vision|hearing|mobility)\b|"
    r"\btelescope\b|\bquantum\b|\bfusion\b|\bspacecraft\b|\bmars\b|\blunar\b|\basteroid\b|"
    r"\bmilestone\b|\blaunch(?:es|ed)?\b.{0,25}\b(satellite|spacecraft|mission|probe|telescope)\b|"
    r"\bstudy finds\b.{0,50}\b(benefit|helps|reduces|boosts|improves|protects|good)\b"
    r")",
    re.IGNORECASE,
)

# Category keyword scoring
CATEGORY_KEYWORDS = {
    "science": [
        (r"\b(science|scientists?|researchers?|research|study|studies)\b", 1.5),
        (r"\b(discover\w*|breakthrough\w*|experiment\w*|innovation\w*|invention\w*)\b", 2.5),
        (r"\b(quantum|physics|fusion|telescope|space|nasa|mars|moon|lunar|asteroid|galaxy|cosmos|astronaut\w*|spacecraft|satellite)\b", 4),
        (r"\b(artificial intelligence|ai |robot\w*|robotics|semiconductor|chip\w*|battery|batteries|material\w*|graphene|superconductor)\b", 2.5),
        (r"\b(gene|genes|genetic|crispr|dna|stem cell|archaeolog\w*|fossil\w*|dinosaur\w*|microscope|physics|mathematic\w*)\b", 2.5),
        (r"\b(climate model\w*|engineering|engineers)\b", 1.5),
    ],
    "environment": [
        (r"\b(environment\w*|climate|sustainab\w*|eco-friendly|nature|natural)\b", 2.5),
        (r"\b(solar(?: panel\w*| farm\w*| power| energy)?|wind (?:power|energy|turbine)|wind farm\w*|renewable\w*|clean energy|emissions|carbon|net zero|green hydrogen|geothermal)\b", 3.5),
        (r"\b(reforest\w*|rewild\w*|trees?|forest\w*|ocean\w*|coral\w*|reef\w*|ocean cleanup|plastic\w*|recycl\w*|waste|landfill|compost\w*)\b", 2.5),
        (r"\b(wildlife|biodiversity|species|conservation|endangered|habitat\w*|ecosystem\w*|wetland\w*|mangrove\w*|peatland\w*)\b", 3),
        (r"\b(whale\w*|dolphin\w*|turtle\w*|shark\w*|panda\w*|tiger\w*|elephant\w*|bee\w*|bees|bird\w*|wombat\w*|koala\w*|raptor\w*|butterfl\w*|otter\w*|beaver\w*|salmon|crocodile\w*|gharial\w*|langur\w*|narwhal\w*|frog\w*)\b", 3),
        (r"\b(reintroduc\w*|reintroduction|nature reserve|nature recovery|nature-based|fur farming|ecological)\b", 3.5),
        (r"\b(water quality|clean water|air quality|air pollution|river cleanup|electric vehicle|electric bus|electric car|zero-emission|pollution-free|reus(?:e|es|ing)|repurpos\w*|upcycl\w*)\b", 2.5),
    ],
    "kindness": [
        (r"\b(kindness|kind-hearted|kindhearted|generous|generosity|compassion\w*|compassionate)\b", 4),
        (r"\b(donat\w*|donation\w*|charity|charities|fundrai\w*|fundrais\w*|raises \$|raised \$|gives away|giving away|gifted|gift for|free gift)\b", 3),
        (r"\b(volunteer\w*|good samaritan|pay it forward|random act|good deed\w*|good deeds|selfless|heartwarming|heart-warming|philanthropy)\b", 4),
        (r"\b(toy drive|toys for|kettles?|finally retire\w*|retire early)\b", 3.5),
        (r"\b(stranger\w*|neighbor\w* helps|helping hand|lends? a hand|helped a stranger)\b", 3.5),
        (r"\b(food bank\w*|soup kitchen\w*|homeless|shelter\w*|adopted|adoption|foster\w*|rescued dog|rescued cat|dog rescue|cat rescue|animal rescue|reunited|reunion)\b", 2.5),
        (r"\b(returns? (?:a )?(?:lost|stolen|found)|wallet returned|returned wallet|found and returned|reunites)\b", 4),
        (r"\b(hero\w*|heroic\w*|lifesaving|life-saving|saves? a (?:life|child|man|woman|boy|girl)|saved (?:a|the|his|her|their) life)\b", 3.5),
        (r"\b(surprise\w*|delight\w*|grateful|gratitude|thank you|thanks to)\b", 1.5),
    ],
    "community": [
        (r"\b(community|communities|neighborhood\w*|neighbourhood\w*|neighbors?|neighbours?|town|village\w*|city|municipal\w*|residents?|local)\b", 2.5),
        (r"\b(school\w*|students?|teachers?|education|educational|literacy|library|libraries|reading program\w*|college|university)\b", 2.5),
        (r"\b(tuition-free|tuition free|scholarship\w*|affordable housing|public housing|public transit|public transport|bike lane\w*|pedestrian\w*|walkable|public space\w*)\b", 4),
        (r"\b(inclusion|inclusive|accessible|accessibility|disabilit\w*|disabled|wheelchair|deaf|blind|autism|neurodivergent|sign language|sign-language|braille|prosthetic\w*)\b", 3.5),
        (r"\b(minimum wage|living wage|paid leave|childcare|child care|workers'? rights|housing|eviction|jobs program|apprenticeship\w*|job training|sanitation workers|livelihoods)\b", 3.5),
        (r"\b(potluck|festival\w*|celebration\w*|brings? \d+|brought \d+|together|solidarity|mutual aid|neighbors helping)\b", 2.5),
        (r"\b(equality|equal rights|equity|discrimination|legalizes|rights for)\b", 2.5),
        (r"\b(ias officer|indian administrative service|impact story|social impact)\b", 3),
    ],
    "health": [
        (r"\b(health\w*|medical|medicine|healthcare|health care|hospital\w*|clinic\w*|patient\w*|doctors?|physician\w*|surgeon\w*)\b", 3),
        (r"\b(vaccine\w*|vaccination\w*|disease|virus|viral infection|bacteria|antibiotic\w*|infection\w*|malaria|dengue|polio|tuberculosis|hiv|cancer|tumor\w*|tumour\w*)\b", 4),
        (r"\b(treatment\w*|therapy|therapies|therapeutic\w*|cure\w*|drug\w*|clinical trial\w*|drug trial\w*|approved drug|fda approv\w*)\b", 4),
        (r"\b(heart\w*|cardiac|brain\w*|neurolog\w*|alzheimer\w*|parkinson\w*|diabetes|diabetic|vision|blindness|hearing|eyesight|lung\w*|kidney\w*|bone\w*|bones|skin)\b", 3),
        (r"\b(mental health|wellbeing|well-being|happiness|happier|anxiety|depression|stress|sleep|insomnia|mindfulness|longevity|lifespan|life expectancy)\b", 3.5),
        (r"\b(nutrition\w*|diet\w*|protein|vitamin\w*|cheese|exercise\w*|workout\w*|walking|fitness|naps|physical activity|cholesterol|walnuts?|dementia|blood pressure|dystrophy|colorectal|colonoscopy|plaques?|stool test|mice|mouse|gene therapy)\b", 2.5),
        (r"\b(surgery|surgical|transplant\w*|organ donor\w*|donor organ|donated organ|screening|early detection|diagnosis|diagnostic\w*|mri|ultrasound|prosthetic\w*|bionic)\b", 3.5),
    ],
}
CATEGORY_COMPILED = {
    k: [(re.compile(p, re.I), w) for p, w in kws] for k, kws in CATEGORY_KEYWORDS.items()
}
HARD_BLOCK_GENERAL_RE = re.compile(
    r"(can't heal|cannot heal|hidden threat|ozone hole|contagious cancer|spreading from fish)", re.I
)

CATEGORY_COMPILED["science"].extend([
    (re.compile(r"\b(black hole\w*|james webb|hubble|supernova\w*|nebula\w*|galaxies|galaxy|exoplanet\w*|astronomer\w*|astronomy)\b", re.I), 3.5),
    (re.compile(r"\b(jawbone|viking|ancient dna|archaeolog\w*|cave walls|fossil\w*|dinosaur\w*)\b", re.I), 3),
])

# Soft priority order when scores tie (specific beats generic)
CATEGORY_ORDER = ["health", "environment", "kindness", "community", "science"]

# Image URL validation
BAD_IMG_RE = re.compile(
    r"(gravatar|avatar|profile_pic|pixel\.|tracking|beacon|spacer|blank\.gif|placeholder|"
    r"feedburner|logo-icon|icon-192|favicon|1x1|transparent\.png)",
    re.IGNORECASE,
)

ATOM_NS = "{http://www.w3.org/2005/Atom}"
CONTENT_NS = "{http://purl.org/rss/1.0/modules/content/}"
MEDIA_NS = "{http://search.yahoo.com/mrss/}"
DC_NS = "{http://purl.org/dc/elements/1.1/}"


def clean_html_text(raw: str) -> str:
    if not raw:
        return ""
    txt = re.sub(r"(?is)<(script|style|noscript|svg)[^>]*>.*?</\1>", " ", raw)
    txt = re.sub(r"(?i)<br\s*/?>|</p\s*>|</div\s*>|</li\s*>", "\n", txt)
    txt = re.sub(r"(?s)<[^>]+>", " ", txt)
    txt = html.unescape(txt)
    txt = html.unescape(txt)
    txt = re.sub(r"[ \t\r\f\v]+", " ", txt)
    txt = re.sub(r"\n\s*\n+", "\n\n", txt)
    return txt.strip()


def shorten(text: str, limit: int = 270) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= limit:
        return text
    cut = text[:limit]
    # Prefer sentence boundary beyond 110 chars
    for m in re.finditer(r"[.!?](?:\s|$)", cut):
        if m.start() >= 110:
            return cut[: m.end()].strip()
    sp = cut.rfind(" ")
    return (cut[:sp] if sp > 60 else cut).rstrip(",;:—- ") + "…"


def parse_date(item) -> str | None:
    candidates = []
    for tag in ("pubDate", "published", "updated", "date", DC_NS + "date"):
        el = item.find(tag) if not tag.startswith("{") else item.find(tag)
        if el is None and tag in ("published", "updated"):
            el = item.find(ATOM_NS + tag)
        if el is not None and el.text:
            candidates.append(el.text.strip())
    for val in candidates:
        try:
            dt = email.utils.parsedate_to_datetime(val)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        except Exception:
            pass
        try:
            iso = val.replace("Z", "+00:00")
            dt = datetime.fromisoformat(iso)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        except Exception:
            continue
    return None


def normalize_url(url: str) -> str:
    if not url:
        return ""
    try:
        u = urlparse(url.strip())
        if u.scheme not in ("http", "https"):
            return ""
        query_pairs = [
            (k, v)
            for k, v in parse_qsl(u.query)
            if not k.lower().startswith("utm_") and k.lower() not in ("fbclid", "gclid", "mc_cid", "mc_eid")
        ]
        path = u.path or "/"
        return urlunparse(("https", u.netloc.lower(), path, "", urlencode(query_pairs), ""))
    except Exception:
        return ""


def extract_image(item, desc_html: str, content_html: str) -> str | None:
    # 1. media:thumbnail or media:content
    for tag in (MEDIA_NS + "thumbnail", MEDIA_NS + "content"):
        for el in item.findall(tag):
            u = el.attrib.get("url") or ""
            medium = el.attrib.get("medium")
            if u and (not medium or medium == "image") and not BAD_IMG_RE.search(u) and not u.lower().endswith(".mp4"):
                return normalize_image_url(u)
    # 2. enclosure type=image/*
    for el in item.findall("enclosure"):
        if "image" in el.attrib.get("type", ""):
            u = el.attrib.get("url") or ""
            if u and not BAD_IMG_RE.search(u):
                return normalize_image_url(u)
    # 3. first <img> in content:encoded or description
    for blob in (content_html, desc_html):
        for m in re.finditer(r'<img[^>]+src=["\']([^"\']+)["\']', blob, re.I):
            u = html.unescape(m.group(1))
            if u and not BAD_IMG_RE.search(u) and not u.startswith("data:"):
                return normalize_image_url(u)
    return None


def normalize_image_url(u: str) -> str:
    u = u.strip()
    if u.startswith("http://"):
        u = "https://" + u[len("http://"):]
    if u.startswith("//"):
        u = "https:" + u
    if not u.startswith("https://"):
        return ""
    return u


def clickbait_reason(title: str) -> str | None:
    m = CLICKBAIT_RE.search(title)
    if m:
        return f"clickbait:{m.group(0).lower()}"
    if title.count("!") >= 2:
        return "clickbait:exclamation-spam"
    if ALLCAPS_RE.search(title):
        return "clickbait:all-caps"
    return None


def negative_score(text: str) -> tuple[int, int]:
    raw = 0
    for rx, w in SEVERE_COMPILED:
        matches = rx.findall(text)
        if matches:
            raw += w * min(len(matches), 2)
    mitigations = len(MITIGATION_RE.findall(text))
    effective = max(0, raw - mitigations * 2)
    return raw, effective


JOURNAL_NAME_RE = re.compile(
    r"\b(?:nature (?:astronomy|communications|physics|climate change|sustainability|medicine|human behaviour|materials|energy|geoscience|photonics)|"
    r"nature journal|science advances|pnas|the lancet\w*|journal of [a-z ]+)\b",
    re.I,
)


def _score_category_text(text: str, cat: str) -> float:
    clean = JOURNAL_NAME_RE.sub(" ", text)
    s = 0.0
    for rx, w in CATEGORY_COMPILED[cat]:
        n = len(rx.findall(clean))
        if n:
            s += w * min(n, 3)
    return s


def classify(title: str, summary: str, categories: list[str], hint: str) -> str:
    scores = {}
    for cat in CATEGORY_COMPILED:
        # Headline drives topic; summary adds supporting context.
        scores[cat] = _score_category_text(title, cat) * 2.0 + _score_category_text(summary, cat) * 0.75
    if hint and hint in scores:
        scores[hint] += 1.5  # publisher focus prior (light nudge on ties)
    best_score = max(scores.values())
    if best_score < 2.0:
        return hint if hint else "community"
    for cat in CATEGORY_ORDER:
        if scores[cat] >= best_score - 0.75:
            return cat
    return max(scores, key=scores.get)


def token_set(text: str) -> set[str]:
    stop = {
        "the", "a", "an", "and", "or", "of", "to", "in", "for", "on", "at", "by",
        "with", "from", "is", "are", "was", "were", "be", "been", "it", "this",
        "that", "how", "why", "what", "as", "its", "after", "over", "new", "more",
    }
    words = re.findall(r"[a-z0-9]{3,}", text.lower())
    return {w for w in words if w not in stop}


def parse_items(raw: bytes, source: dict) -> list[dict]:
    root = ET.fromstring(raw)
    items = root.findall(".//item")
    is_atom = False
    if not items:
        items = root.findall(f".//{ATOM_NS}entry")
        is_atom = True

    results = []
    for it in items:
        if is_atom:
            t_el = it.find(f"{ATOM_NS}title")
            title = clean_html_text(t_el.text if t_el is not None else "")
            link = ""
            for l_el in it.findall(f"{ATOM_NS}link"):
                if l_el.attrib.get("rel", "alternate") == "alternate" and l_el.attrib.get("href"):
                    link = l_el.attrib["href"]
                    break
            if not link:
                l_el = it.find(f"{ATOM_NS}link")
                link = l_el.attrib.get("href", "") if l_el is not None else ""
            desc_el = it.find(f"{ATOM_NS}summary")
            content_el = it.find(f"{ATOM_NS}content")
            desc_html = desc_el.text or "" if desc_el is not None else ""
            content_html = content_el.text or "" if content_el is not None else ""
            cats = [c.attrib.get("term", "") for c in it.findall(f"{ATOM_NS}category")]
        else:
            title = clean_html_text(it.findtext("title") or "")
            link = (it.findtext("link") or "").strip()
            if not link:
                guid = (it.findtext("guid") or "").strip()
                if guid.startswith("http"):
                    link = guid
            desc_html = it.findtext("description") or ""
            content_html = it.findtext(CONTENT_NS + "encoded") or ""
            cats = [clean_html_text(c.text or "") for c in it.findall("category") if c.text]

        link = normalize_url(link)
        if not title or not link:
            continue

        desc_text = clean_html_text(desc_html)
        content_text = clean_html_text(content_html)
        # Clean NASA APOD feed navigation boilerplate in RSS description
        if source.get("id") == "nasa" and "Today's APOD" in desc_text:
            desc_text = re.sub(r"^APOD Science APOD.*?(?:Search APOD\s*|Next\s+|Credit:?)", "", desc_text)
            desc_text = re.sub(r"Today's APOD Archive Submissions Search APOD.*", "", desc_text).strip(" -–:\n")
        # Pick the better summary
        if len(desc_text) >= 80:
            summary = shorten(desc_text, 270)
        elif len(content_text) > len(desc_text):
            summary = shorten(content_text, 270)
        else:
            summary = shorten(desc_text, 270)

        image = extract_image(it, desc_html, content_html)
        published = parse_date(it)
        results.append(
            {
                "title": title.strip(" -—\t\n"),
                "link": link,
                "summary": summary,
                "image": image,
                "publishedAt": published,
                "categoriesRaw": cats[:6],
                "creator": clean_html_text(it.findtext(DC_NS + "creator") or ""),
            }
        )
    return results


def fetch_source(source: dict) -> dict:
    proxy_env = {}
    if os.environ.get("REFRESH_PROXY"):
        proxy_env["http"] = os.environ["REFRESH_PROXY"]
        proxy_env["https"] = os.environ["REFRESH_PROXY"]
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler(proxy_env) if proxy_env else urllib.request.ProxyHandler()
    )
    req = urllib.request.Request(
        source["feed"],
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*;q=0.8",
            "Accept-Encoding": "identity",
        },
    )
    t0 = time.time()
    try:
        with opener.open(req, timeout=22) as resp:
            raw = resp.read(6 * 1024 * 1024)
        elapsed = round(time.time() - t0, 2)
        items = parse_items(raw, source)
        return {"source": source, "ok": True, "rawCount": len(items), "items": items, "msElapsed": elapsed, "error": None}
    except Exception as e:
        elapsed = round(time.time() - t0, 2)
        return {
            "source": source,
            "ok": False,
            "rawCount": 0,
            "items": [],
            "msElapsed": elapsed,
            "error": f"{type(e).__name__}: {str(e)[:140]}",
        }


def curate() -> dict:
    stats = {
        "fetched": 0,
        "nonNewsRemoved": 0,
        "clickbaitRemoved": 0,
        "negativeRemoved": 0,
        "lowSignalRemoved": 0,
        "duplicatesRemoved": 0,
        "tooOldRemoved": 0,
    }

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        fetched = list(ex.map(fetch_source, SOURCES))

    now = datetime.now(timezone.utc)
    now_iso = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    max_age_sec = MAX_AGE_DAYS * 86400

    candidates = []
    source_report = []

    for res in fetched:
        src = res["source"]
        acc = 0
        per_reasons = {"nonNews": 0, "clickbait": 0, "negative": 0, "lowSignal": 0, "tooOld": 0}
        for it in res["items"]:
            stats["fetched"] += 1
            title, summary, link = it["title"], it["summary"], it["link"]
            full_title = title.replace("’", "'").replace("‘", "'")
            body_text = f"{full_title} {summary}"

            # 1. Non-news formats
            if NON_NEWS_RE.search(full_title):
                stats["nonNewsRemoved"] += 1
                per_reasons["nonNews"] += 1
                continue

            # 2. Clickbait
            if clickbait_reason(full_title):
                stats["clickbaitRemoved"] += 1
                per_reasons["clickbait"] += 1
                continue

            # 3. Negative filter
            raw_neg, eff_neg = negative_score(body_text)
            ultra = bool(ULTRA_SEVERE_RE.search(body_text))
            if src["trusted"]:
                if (eff_neg >= 4 and ultra) or eff_neg >= 7:
                    stats["negativeRemoved"] += 1
                    per_reasons["negative"] += 1
                    continue
            else:
                if HARD_BLOCK_GENERAL_RE.search(full_title):
                    stats["negativeRemoved"] += 1
                    per_reasons["negative"] += 1
                    continue
                if ultra and eff_neg >= 1:
                    stats["negativeRemoved"] += 1
                    per_reasons["negative"] += 1
                    continue
                if eff_neg >= 4:
                    stats["negativeRemoved"] += 1
                    per_reasons["negative"] += 1
                    continue
                # 4. Positive-benefit gate for general feeds
                gate_re = GENERAL_GATE_RE
                if src.get("extraGate"):
                    gate_re = re.compile(src["extraGate"], re.I)
                if not gate_re.search(body_text):
                    stats["lowSignalRemoved"] += 1
                    per_reasons["lowSignal"] += 1
                    continue

            # Age filter (keep undated items, drop clearly stale ones)
            pub = it["publishedAt"]
            if pub:
                try:
                    dt = datetime.strptime(pub, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
                    age = (now - dt).total_seconds()
                    if age > max_age_sec:
                        stats["tooOldRemoved"] += 1
                        per_reasons["tooOld"] += 1
                        continue
                    if age < -2 * 86400:  # skip future-dated scheduling anomalies beyond 2 days
                        continue
                except Exception:
                    pass

            cat = classify(title, summary, it["categoriesRaw"], src["hint"])
            # Drop fluff summaries that only repeat the title
            clean_summary = it["summary"]
            if clean_summary and clean_summary.lower().rstrip(".…") == title.lower().rstrip("."):
                clean_summary = ""

            sid = hashlib.sha1(link.encode("utf-8")).hexdigest()[:10]
            candidates.append(
                {
                    "id": sid,
                    "title": title,
                    "summary": clean_summary,
                    "category": cat,
                    "source": src["name"],
                    "sourceId": src["id"],
                    "sourceUrl": src["homepage"],
                    "link": link,
                    "image": it["image"],
                    "publishedAt": pub,
                    "curatedAt": now_iso,
                    "_tokens": token_set(title),
                    "_rawNeg": raw_neg,
                    "_effNeg": eff_neg,
                }
            )
        source_report.append(
            {
                "id": src["id"],
                "name": src["name"],
                "homepage": src["homepage"],
                "feed": src["feed"],
                "blurb": src["blurb"],
                "trustedCurator": src["trusted"],
                "ok": res["ok"],
                "error": res["error"],
                "fetched": res["rawCount"],
                "accepted": 0,
                "filtered": per_reasons,
                "latencyMs": int(res["msElapsed"] * 1000),
            }
        )

    # Sort: dated newest first, then undated; prioritize stronger positive signal slightly within day
    def sort_key(c):
        return c["publishedAt"] or "1970-01-01T00:00:00Z"

    candidates.sort(key=sort_key, reverse=True)

    # Dedup by URL and fuzzy title overlap
    seen_urls = set()
    kept = []
    seen_titles = []
    for c in candidates:
        if c["link"] in seen_urls:
            stats["duplicatesRemoved"] += 1
            continue
        dup = False
        ct = c["_tokens"]
        for prev in seen_titles[-400:]:
            if not ct or not prev:
                continue
            inter = len(ct & prev)
            union = len(ct | prev)
            if union and inter / union >= 0.62:
                dup = True
                break
        if dup:
            stats["duplicatesRemoved"] += 1
            continue
        seen_urls.add(c["link"])
        seen_titles.append(ct)
        kept.append(c)

    # Per-source cap (+ cap NASA APOD photo-of-day posts to keep mix fresh)
    per_src = {}
    apod_count = 0
    final = []
    for c in kept:
        if c["title"].startswith("APOD:"):
            if apod_count >= 4:
                continue
            apod_count += 1
        n = per_src.get(c["sourceId"], 0)
        src_cap = next((s.get("cap") for s in SOURCES if s["id"] == c["sourceId"]), None)
        cap = src_cap or MAX_PER_SOURCE.get(c["sourceId"], DEFAULT_MAX_PER_SOURCE)
        if n >= cap:
            stats["duplicatesRemoved"] += 0  # cap accounted separately
            continue
        per_src[c["sourceId"]] = n + 1
        final.append(c)

    # Fill missing publishedAt with stable fallback, then sort by date desc (undated last but interleaved nicely)
    final.sort(key=lambda c: c["publishedAt"] or "", reverse=True)
    final = final[:MAX_STORIES]

    for c in final:
        del c["_tokens"]
        del c["_rawNeg"]
        del c["_effNeg"]

    # Update source report accepted counts
    acc_by_src = {}
    cat_counts = {k: 0 for k in ("science", "environment", "kindness", "community", "health")}
    for c in final:
        acc_by_src[c["sourceId"]] = acc_by_src.get(c["sourceId"], 0) + 1
        cat_counts[c["category"]] = cat_counts.get(c["category"], 0) + 1
    for rep in source_report:
        rep["accepted"] = acc_by_src.get(rep["id"], 0)

    ok_sources = sum(1 for r in source_report if r["ok"])
    payload = {
        "meta": {
            "siteTitle": "Good Only — Only Good News",
            "siteUrl": "https://3784127193.github.io/goodnews-app/",
            "bountyUrl": "https://poidh.xyz/base/bounty/1627",
            "repoUrl": "https://github.com/3784127193/goodnews-app",
            "generatedAt": now_iso,
            "refreshIntervalHours": 6,
            "count": len(final),
            "sourcesTotal": len(SOURCES),
            "sourcesOk": ok_sources,
            "categoryCounts": cat_counts,
            "filterStats": stats,
            "sources": source_report,
            "policy": {
                "clickbaitExamples": [
                    "you won't believe",
                    "mind-blowing",
                    "scientists baffled",
                    "miracle cure",
                    "shocking",
                    "multiple exclamation marks (!!) or 4+ consecutive ALL-CAPS words",
                ],
                "dedupMethod": "Normalized URL (tracking parameters stripped) + 62% title-token Jaccard similarity threshold",
            },
        },
        "stories": final,
    }
    return payload


def main() -> int:
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    data = curate()
    # Preserve previous snapshot as fallback if all feeds failed and old file exists
    if data["meta"]["sourcesOk"] == 0 and OUT_PATH.exists():
        print("All feeds failed this run; keeping existing data/stories.json unchanged.", file=sys.stderr)
        return 1

    tmp = OUT_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(OUT_PATH)
    m = data["meta"]
    print(
        f"[refresh] {m['count']} stories from {m['sourcesOk']}/{m['sourcesTotal']} sources. "
        f"Categories: {m['categoryCounts']}. Filter stats: {m['filterStats']}"
    )
    for s in m["sources"]:
        status = "OK" if s["ok"] else f"ERR ({s['error']})"
        print(f"  - {s['name']:24s} fetched={s['fetched']:3d} accepted={s['accepted']:3d} {status}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
