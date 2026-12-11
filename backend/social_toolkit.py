"""Public Sharing Assets & Social Media Brand Toolkit Generator (Instagram + LinkedIn).

Generates razor-sharp Swiss White & Red minimalist SVG templates at native platform
aspect ratios (downloadable as SVG, full-resolution PNG via browser canvas, or bundled ZIP),
plus ready-to-publish LinkedIn & Instagram copywriting templates parameterized with the live URL.
"""

from __future__ import annotations

import html
import io
import zipfile
from dataclasses import dataclass
from typing import Any

from backend.config import FRONTEND_DIR


@dataclass(frozen=True)
class SocialAssetSpec:
    id: str
    platform: str  # Instagram | LinkedIn
    category: str
    title: str
    dimensions: str
    width: int
    height: int
    filename: str
    description: str


SOCIAL_ASSETS: list[SocialAssetSpec] = [
    SocialAssetSpec(
        id="ig_launch_square",
        platform="Instagram",
        category="Feed Post (1:1)",
        title="AIIN Launch Hero Post",
        dimensions="1080 × 1080 px",
        width=1080,
        height=1080,
        filename="aiin_instagram_launch_1080x1080.svg",
        description="High-contrast Swiss announcement post for AIIN Local Intelligence.",
    ),
    SocialAssetSpec(
        id="ig_carousel_1",
        platform="Instagram",
        category="Carousel Slide 1/4 (4:5)",
        title="Carousel 01 — Cover: Meet AIIN",
        dimensions="1080 × 1350 px",
        width=1080,
        height=1350,
        filename="aiin_instagram_carousel_01_cover_1080x1350.svg",
        description="Portrait swipe deck cover introducing zero-cloud office intelligence.",
    ),
    SocialAssetSpec(
        id="ig_carousel_2",
        platform="Instagram",
        category="Carousel Slide 2/4 (4:5)",
        title="Carousel 02 — 4 Instant Modules",
        dimensions="1080 × 1350 px",
        width=1080,
        height=1350,
        filename="aiin_instagram_carousel_02_modules_1080x1350.svg",
        description="Visual breakdown of Chat, Drafting, SQLite Diffs & Visual Bot Studio.",
    ),
    SocialAssetSpec(
        id="ig_carousel_3",
        platform="Instagram",
        category="Carousel Slide 3/4 (4:5)",
        title="Carousel 03 — AIIN Clinical (MedGemma)",
        dimensions="1080 × 1350 px",
        width=1080,
        height=1350,
        filename="aiin_instagram_carousel_03_clinical_1080x1350.svg",
        description="Spotlight on the isolated AIIN Clinical edition deploying open-source MedGemma.",
    ),
    SocialAssetSpec(
        id="ig_carousel_4",
        platform="Instagram",
        category="Carousel Slide 4/4 (4:5)",
        title="Carousel 04 — Share Live & Export .brain",
        dimensions="1080 × 1350 px",
        width=1080,
        height=1350,
        filename="aiin_instagram_carousel_04_cta_1080x1350.svg",
        description="Closing CTA slide highlighting /portal, 1-line /embed widget & USB .brain export.",
    ),
    SocialAssetSpec(
        id="ig_story_cover",
        platform="Instagram",
        category="Story / Reel Cover (9:16)",
        title="Vertical Launch Story & Reel Cover",
        dimensions="1080 × 1920 px",
        width=1080,
        height=1920,
        filename="aiin_instagram_story_1080x1920.svg",
        description="Full-bleed Swiss vertical poster for Instagram Stories & Reels.",
    ),
    SocialAssetSpec(
        id="li_og_core",
        platform="LinkedIn",
        category="Link Share / OG Card (1.91:1)",
        title="LinkedIn Share & OpenGraph Card — AIIN",
        dimensions="1200 × 627 px",
        width=1200,
        height=627,
        filename="aiin_linkedin_og_card_1200x627.svg",
        description="Used both for LinkedIn posts and automatic og:image social link previews.",
    ),
    SocialAssetSpec(
        id="li_og_clinical",
        platform="LinkedIn",
        category="Link Share / OG Card (1.91:1)",
        title="LinkedIn Share Card — AIIN Clinical (MedGemma)",
        dimensions="1200 × 627 px",
        width=1200,
        height=627,
        filename="aiin_clinical_linkedin_card_1200x627.svg",
        description="Dedicated healthcare announcement card for AIIN Clinical over MedGemma open-source.",
    ),
    SocialAssetSpec(
        id="li_banner",
        platform="LinkedIn",
        category="Company Cover Banner (4:1)",
        title="LinkedIn Company Page Banner",
        dimensions="1584 × 396 px",
        width=1584,
        height=396,
        filename="aiin_linkedin_company_banner_1584x396.svg",
        description="Crisp architectural header banner for LinkedIn Company & Founder profiles.",
    ),
    SocialAssetSpec(
        id="li_infographic",
        platform="LinkedIn",
        category="Square Feed Infographic (1:1)",
        title="LinkedIn Architecture Infographic",
        dimensions="1200 × 1200 px",
        width=1200,
        height=1200,
        filename="aiin_linkedin_infographic_1200x1200.svg",
        description="Executive visual comparing AIIN Corporate vs. AIIN Clinical (MedGemma) privacy pipeline.",
    ),
]


def _esc(text: str) -> str:
    return html.escape(str(text or ""), quote=True)


def _portal_mark(x: int, y: int, scale: float = 1.0, clinical: bool = False) -> str:
    inner_left = "#054A3D" if clinical else "#0A2463"
    inner_right = "#0D9473" if clinical else "#125B9A"
    return (
        f'<g transform="translate({x},{y}) scale({scale})">'
        '<polygon points="24,2 7,12 24,22" fill="#0A2463"/>'
        '<polygon points="24,2 41,12 24,22" fill="#125B9A"/>'
        '<polygon points="7,12 2,31 14,42 24,48 16,24" fill="#054A3D"/>'
        '<polygon points="41,12 46,31 34,42 24,48 32,24" fill="#0D9473"/>'
        '<polygon points="46,31 34,42 40,38" fill="#84C4A4"/>'
        '<polygon points="7,12 24,18 41,12 24,48" fill="#FFFFFF"/>'
        f'<polygon points="14,17 24,24 34,17 24,37" fill="{inner_left}"/>'
        f'<polygon points="24,24 34,17 24,37" fill="{inner_right}"/>'
        "</g>"
    )


def _clean_url_label(public_url: str) -> str:
    u = (public_url or "https://aiin.local").strip()
    return u.replace("https://", "").replace("http://", "").rstrip("/") or "aiin.local"


def render_social_svg(asset_id: str, public_url: str = "http://127.0.0.1:8080") -> str:
    url_label = _esc(_clean_url_label(public_url))
    font = "'Plus Jakarta Sans', 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"

    if asset_id == "ig_launch_square":
        return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 1080" width="1080" height="1080">
  <rect width="1080" height="1080" fill="#FFFFFF"/>
  <rect x="0" y="0" width="1080" height="14" fill="#0D9473"/>
  <rect x="64" y="64" width="952" height="952" fill="none" stroke="#E5E7EB" stroke-width="2"/>
  {_portal_mark(104, 108, 1.5)}
  <text x="196" y="150" font-family="{font}" font-size="38" font-weight="800" letter-spacing="6" fill="#0A2463">AIIN</text>
  <text x="198" y="176" font-family="{font}" font-size="14" font-weight="700" letter-spacing="4" fill="#4B5563">LOCAL INTELLIGENCE</text>
  <rect x="756" y="116" width="212" height="44" rx="4" fill="#E8F8F3" stroke="#A7E3D1" stroke-width="1.5"/>
  <text x="862" y="144" text-anchor="middle" font-family="{font}" font-size="16" font-weight="800" letter-spacing="2" fill="#0D9473">100% GROUNDED</text>

  <text x="104" y="340" font-family="{font}" font-size="22" font-weight="800" letter-spacing="4" fill="#0D9473">INTRODUCING AIIN + AIIN CLINICAL</text>
  <text x="104" y="438" font-family="{font}" font-size="78" font-weight="800" fill="#0A2463">Your Documents.</text>
  <text x="104" y="528" font-family="{font}" font-size="78" font-weight="800" fill="#0A2463">Zero Hallucinations.</text>
  <text x="104" y="618" font-family="{font}" font-size="78" font-weight="800" fill="#0D9473">Strictly Cited.</text>

  <text x="104" y="692" font-family="{font}" font-size="27" font-weight="500" fill="#4B5563">Turn office handbooks, SOPs &amp; clinical guidelines into a cited</text>
  <text x="104" y="730" font-family="{font}" font-size="27" font-weight="500" fill="#4B5563">workspace powered by LiteRT, Ollama &amp; Open-Source MedGemma.</text>

  <rect x="104" y="794" width="276" height="96" rx="6" fill="#F9FAFB" stroke="#E5E7EB" stroke-width="1.5"/>
  <text x="128" y="832" font-family="{font}" font-size="15" font-weight="800" letter-spacing="2" fill="#0D9473">CORPORATE</text>
  <text x="128" y="866" font-family="{font}" font-size="22" font-weight="700" fill="#0A2463">4 Instant Modules</text>

  <rect x="402" y="794" width="276" height="96" rx="6" fill="#F9FAFB" stroke="#E5E7EB" stroke-width="1.5"/>
  <text x="426" y="832" font-family="{font}" font-size="15" font-weight="800" letter-spacing="2" fill="#0D9473">CLINICAL</text>
  <text x="426" y="866" font-family="{font}" font-size="22" font-weight="700" fill="#0A2463">MedGemma Open AI</text>

  <rect x="700" y="794" width="276" height="96" rx="6" fill="#0A2463"/>
  <text x="724" y="832" font-family="{font}" font-size="15" font-weight="800" letter-spacing="2" fill="#A7E3D1">PORTABLE</text>
  <text x="724" y="866" font-family="{font}" font-size="22" font-weight="700" fill="#FFFFFF">.brain + /portal</text>

  <line x1="104" y1="934" x2="976" y2="934" stroke="#E5E7EB" stroke-width="1.5"/>
  <text x="104" y="976" font-family="{font}" font-size="20" font-weight="700" fill="#0A2463">TRY LIVE: {url_label}</text>
  <text x="976" y="976" text-anchor="end" font-family="{font}" font-size="18" font-weight="700" fill="#0D9473">AIIN · LOCAL INTELLIGENCE</text>
</svg>"""

    if asset_id == "ig_carousel_1":
        return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 1350" width="1080" height="1350">
  <rect width="1080" height="1350" fill="#FFFFFF"/>
  <rect x="0" y="0" width="1080" height="16" fill="#0D9473"/>
  <rect x="64" y="64" width="952" height="1222" fill="none" stroke="#E5E7EB" stroke-width="2"/>
  {_portal_mark(110, 118, 1.8)}
  <text x="220" y="168" font-family="{font}" font-size="44" font-weight="800" letter-spacing="7" fill="#0A2463">AIIN</text>
  <text x="222" y="198" font-family="{font}" font-size="16" font-weight="700" letter-spacing="5" fill="#4B5563">LOCAL INTELLIGENCE</text>
  <text x="966" y="162" text-anchor="end" font-family="{font}" font-size="22" font-weight="800" fill="#0D9473">01 / 04</text>

  <rect x="110" y="290" width="330" height="46" rx="4" fill="#E8F8F3" stroke="#A7E3D1" stroke-width="1.5"/>
  <text x="275" y="320" text-anchor="middle" font-family="{font}" font-size="18" font-weight="800" letter-spacing="3" fill="#0D9473">MOLAB PAKISTAN · LOCAL-FIRST AI</text>

  <text x="110" y="458" font-family="{font}" font-size="88" font-weight="800" fill="#0A2463">Drop Your Files.</text>
  <text x="110" y="562" font-family="{font}" font-size="88" font-weight="800" fill="#0A2463">Train Locally.</text>
  <text x="110" y="666" font-family="{font}" font-size="88" font-weight="800" fill="#0D9473">Cite Every Page.</text>

  <text x="110" y="764" font-family="{font}" font-size="30" fill="#4B5563">Feed PDFs, DOCX handbooks, CSV ledgers &amp; SOPs into AIIN.</text>
  <text x="110" y="810" font-family="{font}" font-size="30" fill="#4B5563">Zero external LLM leaks. Instant 4-module workspace.</text>

  <rect x="110" y="900" width="860" height="190" rx="8" fill="#F9FAFB" stroke="#E5E7EB" stroke-width="2"/>
  <rect x="110" y="900" width="10" height="190" fill="#0D9473"/>
  <text x="150" y="960" font-family="{font}" font-size="22" font-weight="800" letter-spacing="2" fill="#0D9473">BUILT-IN EVIDENCE DISCIPLINE</text>
  <text x="150" y="1014" font-family="{font}" font-size="30" font-weight="700" fill="#0A2463">Every claim carries [Source: filename, Page X]</text>
  <text x="150" y="1056" font-family="{font}" font-size="24" fill="#4B5563">Backed by local ChromaDB vectors + SQLite SHA-256 versioning.</text>

  <line x1="110" y1="1172" x2="970" y2="1172" stroke="#E5E7EB" stroke-width="1.5"/>
  <text x="110" y="1226" font-family="{font}" font-size="24" font-weight="700" fill="#0A2463">{url_label}</text>
  <text x="970" y="1226" text-anchor="end" font-family="{font}" font-size="24" font-weight="800" fill="#0D9473">SWIPE FOR FEATURES →</text>
</svg>"""

    if asset_id == "ig_carousel_2":
        return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 1350" width="1080" height="1350">
  <rect width="1080" height="1350" fill="#FFFFFF"/>
  <rect x="0" y="0" width="1080" height="16" fill="#0D9473"/>
  <rect x="64" y="64" width="952" height="1222" fill="none" stroke="#E5E7EB" stroke-width="2"/>
  <text x="110" y="148" font-family="{font}" font-size="20" font-weight="800" letter-spacing="4" fill="#0D9473">ZERO-PROMPT WORKSPACE</text>
  <text x="966" y="148" text-anchor="end" font-family="{font}" font-size="22" font-weight="800" fill="#0D9473">02 / 04</text>
  <text x="110" y="232" font-family="{font}" font-size="64" font-weight="800" fill="#0A2463">4 Modules. One Local Server.</text>

  <rect x="110" y="294" width="860" height="185" rx="8" fill="#F9FAFB" stroke="#E5E7EB" stroke-width="2"/>
  <text x="148" y="346" font-family="{font}" font-size="18" font-weight="800" letter-spacing="3" fill="#0D9473">MODULE 01 · FREE</text>
  <text x="148" y="394" font-family="{font}" font-size="34" font-weight="800" fill="#0A2463">Onboarding &amp; Cited Staff Chat</text>
  <text x="148" y="440" font-family="{font}" font-size="23" fill="#4B5563">6 auto-generated starter chips + 1-click Local LAN /onboard link.</text>

  <rect x="110" y="506" width="860" height="185" rx="8" fill="#F9FAFB" stroke="#E5E7EB" stroke-width="2"/>
  <text x="148" y="558" font-family="{font}" font-size="18" font-weight="800" letter-spacing="3" fill="#0A2463">MODULE 02 · STANDARD</text>
  <text x="148" y="606" font-family="{font}" font-size="34" font-weight="800" fill="#0A2463">Writing &amp; Documentation Assistant</text>
  <text x="148" y="652" font-family="{font}" font-size="23" fill="#4B5563">Split-screen Letters, Memos, Policy Summaries &amp; SOPs in house tone.</text>

  <rect x="110" y="718" width="860" height="185" rx="8" fill="#F9FAFB" stroke="#E5E7EB" stroke-width="2"/>
  <text x="148" y="770" font-family="{font}" font-size="18" font-weight="800" letter-spacing="3" fill="#0A2463">MODULE 03 · STANDARD</text>
  <text x="148" y="818" font-family="{font}" font-size="34" font-weight="800" fill="#0A2463">History &amp; Document Diff Tracker</text>
  <text x="148" y="864" font-family="{font}" font-size="23" fill="#4B5563">SQLite chronological audit trail + line-by-line policy update diffs.</text>

  <rect x="110" y="930" width="860" height="185" rx="8" fill="#E8F8F3" stroke="#A7E3D1" stroke-width="2"/>
  <text x="148" y="982" font-family="{font}" font-size="18" font-weight="800" letter-spacing="3" fill="#0D9473">MODULE 04 · PREMIUM</text>
  <text x="148" y="1030" font-family="{font}" font-size="34" font-weight="800" fill="#0A2463">Visual &amp; Video Bot Studio</text>
  <text x="148" y="1076" font-family="{font}" font-size="23" fill="#4B5563">Convert SOPs into visual slide decks, voiceover scripts &amp; avatar bots.</text>

  <line x1="110" y1="1172" x2="970" y2="1172" stroke="#E5E7EB" stroke-width="1.5"/>
  <text x="110" y="1226" font-family="{font}" font-size="24" font-weight="700" fill="#0A2463">Ed25519 Offline Licensing</text>
  <text x="970" y="1226" text-anchor="end" font-family="{font}" font-size="24" font-weight="800" fill="#0D9473">NEXT: AIIN CLINICAL →</text>
</svg>"""

    if asset_id == "ig_carousel_3":
        return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 1350" width="1080" height="1350">
  <rect width="1080" height="1350" fill="#FFFFFF"/>
  <rect x="0" y="0" width="1080" height="16" fill="#0D9473"/>
  <rect x="64" y="64" width="952" height="1222" fill="none" stroke="#E5E7EB" stroke-width="2"/>
  {_portal_mark(110, 118, 1.7, clinical=True)}
  <text x="212" y="164" font-family="{font}" font-size="38" font-weight="800" letter-spacing="4" fill="#0A2463">AIIN <tspan fill="#0D9473">CLINICAL</tspan></text>
  <text x="214" y="192" font-family="{font}" font-size="14" font-weight="700" letter-spacing="3.5" fill="#4B5563">MOLAB PAKISTAN · MEDGEMMA OPEN-SOURCE</text>
  <text x="966" y="162" text-anchor="end" font-family="{font}" font-size="22" font-weight="800" fill="#0D9473">03 / 04</text>

  <text x="110" y="346" font-family="{font}" font-size="74" font-weight="800" fill="#0A2463">Separate Clinical AI.</text>
  <text x="110" y="434" font-family="{font}" font-size="74" font-weight="800" fill="#0D9473">Powered by MedGemma.</text>

  <text x="110" y="514" font-family="{font}" font-size="28" fill="#4B5563">Deploy open-source Google MedGemma (4B &amp; 27B) directly</text>
  <text x="110" y="556" font-family="{font}" font-size="28" fill="#4B5563">over uploaded hospital protocols, SOPs &amp; lab references.</text>

  <rect x="110" y="624" width="860" height="145" rx="8" fill="#F9FAFB" stroke="#E5E7EB" stroke-width="2"/>
  <text x="148" y="680" font-family="{font}" font-size="28" font-weight="800" fill="#0A2463">100% Isolated Clinical Vault</text>
  <text x="148" y="724" font-family="{font}" font-size="22" fill="#4B5563">Dedicated SQLite + ChromaDB namespace — zero corporate crossover.</text>

  <rect x="110" y="794" width="860" height="145" rx="8" fill="#F9FAFB" stroke="#E5E7EB" stroke-width="2"/>
  <text x="148" y="850" font-family="{font}" font-size="28" font-weight="800" fill="#0A2463">SOAP Notes, Triage &amp; Discharge Guides</text>
  <text x="148" y="894" font-family="{font}" font-size="22" fill="#4B5563">Every dosage &amp; threshold verified with [Clinical Source: file, Page X].</text>

  <rect x="110" y="964" width="860" height="145" rx="8" fill="#0A2463"/>
  <text x="148" y="1020" font-family="{font}" font-size="28" font-weight="800" fill="#FFFFFF">vLLM · Ollama · LiteRT Ready</text>
  <text x="148" y="1064" font-family="{font}" font-size="22" fill="#D1D5DB">Plug in google/medgemma-4b-it or 27b-text-it with zero vendor lock-in.</text>

  <line x1="110" y1="1172" x2="970" y2="1172" stroke="#E5E7EB" stroke-width="1.5"/>
  <text x="110" y="1226" font-family="{font}" font-size="24" font-weight="700" fill="#0A2463">{url_label}/clinical</text>
  <text x="970" y="1226" text-anchor="end" font-family="{font}" font-size="24" font-weight="800" fill="#0D9473">SWIPE TO LAUNCH →</text>
</svg>"""

    if asset_id == "ig_carousel_4":
        return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 1350" width="1080" height="1350">
  <rect width="1080" height="1350" fill="#0A2463"/>
  <rect x="0" y="0" width="1080" height="16" fill="#0D9473"/>
  <rect x="64" y="64" width="952" height="1222" fill="none" stroke="#374151" stroke-width="2"/>
  <text x="110" y="150" font-family="{font}" font-size="20" font-weight="800" letter-spacing="4" fill="#84C4A4">GO LIVE TODAY</text>
  <text x="966" y="150" text-anchor="end" font-family="{font}" font-size="22" font-weight="800" fill="#84C4A4">04 / 04</text>

  <text x="110" y="330" font-family="{font}" font-size="82" font-weight="800" fill="#FFFFFF">Share Across</text>
  <text x="110" y="426" font-family="{font}" font-size="82" font-weight="800" fill="#FFFFFF">Your Team, Site</text>
  <text x="110" y="522" font-family="{font}" font-size="82" font-weight="800" fill="#0D9473">or USB Drive.</text>

  <rect x="110" y="610" width="860" height="124" rx="8" fill="#1F2937" stroke="#374151" stroke-width="1.5"/>
  <text x="148" y="660" font-family="{font}" font-size="24" font-weight="800" fill="#FFFFFF">1. Standalone Portal (/portal) &amp; Clinical (/clinical)</text>
  <text x="148" y="702" font-family="{font}" font-size="21" fill="#9CA3AF">Share visual guides, approved PDFs &amp; cited chat with one link.</text>

  <rect x="110" y="758" width="860" height="124" rx="8" fill="#1F2937" stroke="#374151" stroke-width="1.5"/>
  <text x="148" y="808" font-family="{font}" font-size="24" font-weight="800" fill="#FFFFFF">2. 1-Line Website Embed Bubble (/embed.js)</text>
  <text x="148" y="850" font-family="{font}" font-size="21" fill="#9CA3AF">Drop the floating AIIN Crimson Assistant into any company website.</text>

  <rect x="110" y="906" width="860" height="124" rx="8" fill="#1F2937" stroke="#374151" stroke-width="1.5"/>
  <text x="148" y="956" font-family="{font}" font-size="24" font-weight="800" fill="#FFFFFF">3. Portable .brain Archives</text>
  <text x="148" y="998" font-family="{font}" font-size="21" fill="#9CA3AF">Export SQLite + ChromaDB + SKILL.md to move brains across PCs.</text>

  <rect x="110" y="1090" width="860" height="106" rx="8" fill="#0D9473"/>
  <text x="540" y="1154" text-anchor="middle" font-family="{font}" font-size="30" font-weight="800" letter-spacing="1" fill="#FFFFFF">EXPLORE LIVE: {url_label}</text>
</svg>"""

    if asset_id == "ig_story_cover":
        return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 1920" width="1080" height="1920">
  <rect width="1080" height="1920" fill="#FFFFFF"/>
  <rect x="0" y="0" width="1080" height="20" fill="#0D9473"/>
  <rect x="64" y="84" width="952" height="1752" fill="none" stroke="#E5E7EB" stroke-width="2"/>
  {_portal_mark(116, 152, 2.0)}
  <text x="236" y="210" font-family="{font}" font-size="50" font-weight="800" letter-spacing="8" fill="#0A2463">AIIN</text>
  <text x="238" y="244" font-family="{font}" font-size="18" font-weight="700" letter-spacing="5" fill="#4B5563">LOCAL INTELLIGENCE</text>

  <text x="116" y="450" font-family="{font}" font-size="26" font-weight="800" letter-spacing="5" fill="#0D9473">NOW LIVE · TWO EDITIONS</text>
  <text x="116" y="572" font-family="{font}" font-size="96" font-weight="800" fill="#0A2463">Private AI</text>
  <text x="116" y="684" font-family="{font}" font-size="96" font-weight="800" fill="#0A2463">Inside Your</text>
  <text x="116" y="796" font-family="{font}" font-size="96" font-weight="800" fill="#0D9473">Documents.</text>

  <rect x="116" y="910" width="848" height="230" rx="10" fill="#F9FAFB" stroke="#E5E7EB" stroke-width="2"/>
  <text x="160" y="976" font-family="{font}" font-size="22" font-weight="800" letter-spacing="3" fill="#0A2463">01 · AIIN CORPORATE</text>
  <text x="160" y="1034" font-family="{font}" font-size="34" font-weight="700" fill="#0A2463">Chat · Writing Studio · Diffs · Video Bot</text>
  <text x="160" y="1090" font-family="{font}" font-size="26" fill="#4B5563">Strict [Source: file, Page X] citations on every reply.</text>

  <rect x="116" y="1174" width="848" height="230" rx="10" fill="#E8F8F3" stroke="#A7E3D1" stroke-width="2"/>
  <text x="160" y="1240" font-family="{font}" font-size="22" font-weight="800" letter-spacing="3" fill="#0D9473">02 · AIIN CLINICAL (MEDGEMMA)</text>
  <text x="160" y="1298" font-family="{font}" font-size="34" font-weight="700" fill="#0A2463">Open-Source MedGemma Over SOPs</text>
  <text x="160" y="1354" font-family="{font}" font-size="26" fill="#4B5563">Isolated clinical vault for guidelines, labs &amp; SOAP drafts.</text>

  <rect x="116" y="1540" width="848" height="126" rx="10" fill="#0D9473"/>
  <text x="540" y="1615" text-anchor="middle" font-family="{font}" font-size="34" font-weight="800" fill="#FFFFFF">TAP LINK · {url_label}</text>
  <text x="540" y="1750" text-anchor="middle" font-family="{font}" font-size="22" font-weight="600" letter-spacing="3" fill="#6B7280">ZERO CLOUD LEAKS · SWISS MINIMALISM</text>
</svg>"""

    if asset_id == "li_og_core":
        return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 627" width="1200" height="627">
  <rect width="1200" height="627" fill="#FFFFFF"/>
  <rect x="0" y="0" width="1200" height="10" fill="#0D9473"/>
  <rect x="36" y="36" width="1128" height="555" fill="none" stroke="#E5E7EB" stroke-width="1.5"/>
  {_portal_mark(76, 76, 1.45)}
  <text x="162" y="114" font-family="{font}" font-size="34" font-weight="800" letter-spacing="5" fill="#0A2463">AIIN</text>
  <text x="164" y="138" font-family="{font}" font-size="12" font-weight="700" letter-spacing="3.5" fill="#4B5563">LOCAL INTELLIGENCE</text>

  <text x="76" y="256" font-family="{font}" font-size="56" font-weight="800" fill="#0A2463">Local-First Corporate AI.</text>
  <text x="76" y="324" font-family="{font}" font-size="56" font-weight="800" fill="#0D9473">Strictly Cited. Zero Cloud.</text>
  <text x="76" y="384" font-family="{font}" font-size="23" fill="#4B5563">Feed office PDFs, DOCX, TXT &amp; CSVs into SQLite + ChromaDB for instant</text>
  <text x="76" y="418" font-family="{font}" font-size="23" fill="#4B5563">onboarding chat, corporate drafting, policy diffs &amp; embeddable web portals.</text>

  <!-- Right Architectural Feature Stack -->
  <rect x="812" y="84" width="314" height="456" rx="8" fill="#F9FAFB" stroke="#E5E7EB" stroke-width="1.5"/>
  <text x="840" y="130" font-family="{font}" font-size="14" font-weight="800" letter-spacing="2.5" fill="#0D9473">PLATFORM SUITE</text>
  <line x1="840" y1="148" x2="1098" y2="148" stroke="#E5E7EB" stroke-width="1.5"/>
  <text x="840" y="192" font-family="{font}" font-size="20" font-weight="800" fill="#0A2463">01 · Onboarding Chat</text>
  <text x="840" y="218" font-family="{font}" font-size="15" fill="#4B5563">Page-cited answers &amp; LAN link</text>
  <text x="840" y="268" font-family="{font}" font-size="20" font-weight="800" fill="#0A2463">02 · Writing Studio</text>
  <text x="840" y="294" font-family="{font}" font-size="15" fill="#4B5563">Letters, Memos, SOPs &amp; Policies</text>
  <text x="840" y="344" font-family="{font}" font-size="20" font-weight="800" fill="#0A2463">03 · SQLite Diff Tracker</text>
  <text x="840" y="370" font-family="{font}" font-size="15" fill="#4B5563">SHA-256 versions &amp; audit trail</text>
  <text x="840" y="420" font-family="{font}" font-size="20" font-weight="800" fill="#0A2463">04 · AIIN Clinical</text>
  <text x="840" y="446" font-family="{font}" font-size="15" fill="#0D9473">Open-Source MedGemma Edition</text>
  <rect x="840" y="476" width="258" height="42" rx="4" fill="#0A2463"/>
  <text x="969" y="502" text-anchor="middle" font-family="{font}" font-size="15" font-weight="700" fill="#FFFFFF">PORTABLE .brain EXPORT</text>

  <rect x="76" y="474" width="380" height="54" rx="5" fill="#0D9473"/>
  <text x="266" y="508" text-anchor="middle" font-family="{font}" font-size="19" font-weight="800" fill="#FFFFFF">LIVE AT: {url_label}</text>
</svg>"""

    if asset_id == "li_og_clinical":
        return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 627" width="1200" height="627">
  <rect width="1200" height="627" fill="#FFFFFF"/>
  <rect x="0" y="0" width="1200" height="10" fill="#0D9473"/>
  <rect x="36" y="36" width="1128" height="555" fill="none" stroke="#E5E7EB" stroke-width="1.5"/>
  {_portal_mark(76, 76, 1.45, clinical=True)}
  <text x="162" y="114" font-family="{font}" font-size="32" font-weight="800" letter-spacing="4" fill="#0A2463">AIIN <tspan fill="#0D9473">CLINICAL</tspan></text>
  <text x="164" y="138" font-family="{font}" font-size="12" font-weight="700" letter-spacing="3" fill="#4B5563">MEDGEMMA · OPEN-SOURCE CLINICAL AI</text>

  <rect x="860" y="82" width="266" height="42" rx="4" fill="#E8F8F3" stroke="#A7E3D1" stroke-width="1.5"/>
  <text x="993" y="109" text-anchor="middle" font-family="{font}" font-size="14" font-weight="800" letter-spacing="2" fill="#0D9473">ISOLATED CLINICAL VAULT</text>

  <text x="76" y="256" font-family="{font}" font-size="54" font-weight="800" fill="#0A2463">Deploy Open-Source MedGemma</text>
  <text x="76" y="324" font-family="{font}" font-size="54" font-weight="800" fill="#0D9473">Over Your Clinical Guidelines.</text>
  <text x="76" y="384" font-family="{font}" font-size="22" fill="#4B5563">Isolated ChromaDB &amp; SQLite medical knowledge engine supporting google/medgemma-4b-it</text>
  <text x="76" y="418" font-family="{font}" font-size="22" fill="#4B5563">&amp; 27b-text-it via vLLM, Ollama, or LiteRT — with strict [Clinical Source: file, Page X] tags.</text>

  <rect x="76" y="468" width="246" height="72" rx="6" fill="#F9FAFB" stroke="#E5E7EB" stroke-width="1.5"/>
  <text x="98" y="498" font-family="{font}" font-size="13" font-weight="800" letter-spacing="2" fill="#0D9473">PROTOCOLS</text>
  <text x="98" y="524" font-family="{font}" font-size="18" font-weight="700" fill="#0A2463">Sepsis &amp; Triage Q&amp;A</text>

  <rect x="342" y="468" width="246" height="72" rx="6" fill="#F9FAFB" stroke="#E5E7EB" stroke-width="1.5"/>
  <text x="364" y="498" font-family="{font}" font-size="13" font-weight="800" letter-spacing="2" fill="#0D9473">DOCUMENTATION</text>
  <text x="364" y="524" font-family="{font}" font-size="18" font-weight="700" fill="#0A2463">SOAP &amp; Discharge</text>

  <rect x="608" y="468" width="246" height="72" rx="6" fill="#F9FAFB" stroke="#E5E7EB" stroke-width="1.5"/>
  <text x="630" y="498" font-family="{font}" font-size="13" font-weight="800" letter-spacing="2" fill="#0D9473">PHARMACY / LABS</text>
  <text x="630" y="524" font-family="{font}" font-size="18" font-weight="700" fill="#0A2463">Renal &amp; Critical Labs</text>

  <rect x="874" y="468" width="252" height="72" rx="6" fill="#0D9473"/>
  <text x="1000" y="512" text-anchor="middle" font-family="{font}" font-size="18" font-weight="800" fill="#FFFFFF">/clinical · LIVE NOW</text>
</svg>"""

    if asset_id == "li_banner":
        return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1584 396" width="1584" height="396">
  <rect width="1584" height="396" fill="#FFFFFF"/>
  <rect x="0" y="0" width="1584" height="10" fill="#0D9473"/>
  <rect x="0" y="386" width="1584" height="10" fill="#0A2463"/>
  <!-- Subtle Swiss Architectural Grid Lines -->
  <line x1="560" y1="36" x2="560" y2="360" stroke="#E5E7EB" stroke-width="1.5"/>
  <line x1="1140" y1="36" x2="1140" y2="360" stroke="#E5E7EB" stroke-width="1.5"/>

  {_portal_mark(86, 134, 2.3)}
  <text x="220" y="206" font-family="{font}" font-size="64" font-weight="800" letter-spacing="10" fill="#0A2463">AIIN</text>
  <text x="224" y="244" font-family="{font}" font-size="18" font-weight="700" letter-spacing="6" fill="#4B5563">LOCAL INTELLIGENCE</text>

  <text x="610" y="138" font-family="{font}" font-size="18" font-weight="800" letter-spacing="4" fill="#0D9473">ARTIFICAL INTELLIGENCEI IN</text>
  <text x="610" y="204" font-family="{font}" font-size="44" font-weight="800" fill="#0A2463">Sovereign Document AI.</text>
  <text x="610" y="256" font-family="{font}" font-size="25" fill="#4B5563">Corporate Workspace · AIIN Clinical (MedGemma)</text>
  <text x="610" y="302" font-family="{font}" font-size="20" font-weight="700" fill="#0A2463">Zero Cloud Leaks · Page-Cited RAG · Portable .brain</text>

  <rect x="1186" y="114" width="326" height="72" rx="6" fill="#0D9473"/>
  <text x="1349" y="158" text-anchor="middle" font-family="{font}" font-size="21" font-weight="800" fill="#FFFFFF">{url_label}</text>
  <rect x="1186" y="206" width="326" height="68" rx="6" fill="#F9FAFB" stroke="#E5E7EB" stroke-width="1.5"/>
  <text x="1349" y="248" text-anchor="middle" font-family="{font}" font-size="19" font-weight="700" fill="#0A2463">LiteRT · Ollama · MedGemma</text>
</svg>"""

    # Default: li_infographic (1200x1200)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 1200" width="1200" height="1200">
  <rect width="1200" height="1200" fill="#FFFFFF"/>
  <rect x="0" y="0" width="1200" height="14" fill="#0D9473"/>
  <rect x="52" y="52" width="1096" height="1096" fill="none" stroke="#E5E7EB" stroke-width="2"/>
  {_portal_mark(96, 94, 1.4)}
  <text x="180" y="132" font-family="{font}" font-size="32" font-weight="800" letter-spacing="5" fill="#0A2463">AIIN ARCHITECTURE</text>
  <text x="182" y="156" font-family="{font}" font-size="13" font-weight="700" letter-spacing="3.5" fill="#0D9473">TWO ISOLATED LOCAL-FIRST EDITIONS</text>

  <text x="96" y="244" font-family="{font}" font-size="52" font-weight="800" fill="#0A2463">How AIIN Keeps Office &amp; Clinical AI</text>
  <text x="96" y="308" font-family="{font}" font-size="52" font-weight="800" fill="#0D9473">100% Grounded &amp; Strictly Separated</text>

  <!-- Left Column: AIIN Corporate -->
  <rect x="96" y="366" width="486" height="620" rx="8" fill="#F9FAFB" stroke="#E5E7EB" stroke-width="2"/>
  <rect x="96" y="366" width="486" height="10" fill="#0A2463"/>
  <text x="130" y="424" font-family="{font}" font-size="17" font-weight="800" letter-spacing="3" fill="#4B5563">EDITION 01 · ROUTE /</text>
  <text x="130" y="472" font-family="{font}" font-size="34" font-weight="800" fill="#0A2463">AIIN Corporate</text>
  <line x1="130" y1="498" x2="548" y2="498" stroke="#E5E7EB" stroke-width="1.5"/>
  <text x="130" y="546" font-family="{font}" font-size="22" font-weight="700" fill="#0A2463">• Engine: LiteRTAgentConfig / Ollama</text>
  <text x="130" y="596" font-family="{font}" font-size="22" font-weight="700" fill="#0A2463">• Vault: aiin_history.db + chroma_db</text>
  <text x="130" y="646" font-family="{font}" font-size="22" font-weight="700" fill="#0A2463">• Onboarding Chat + LAN /onboard</text>
  <text x="130" y="696" font-family="{font}" font-size="22" font-weight="700" fill="#0A2463">• Split-Screen Letter/Memo/SOP Writer</text>
  <text x="130" y="746" font-family="{font}" font-size="22" font-weight="700" fill="#0A2463">• Policy Update Unified Diff Tracker</text>
  <text x="130" y="796" font-family="{font}" font-size="22" font-weight="700" fill="#0A2463">• Visual &amp; Video Bot Studio</text>
  <text x="130" y="846" font-family="{font}" font-size="22" font-weight="700" fill="#0A2463">• /portal + 1-Line /embed.js Bubble</text>
  <rect x="130" y="896" width="418" height="54" rx="5" fill="#0A2463"/>
  <text x="339" y="930" text-anchor="middle" font-family="{font}" font-size="18" font-weight="800" fill="#FFFFFF">Ed25519 Tiered + Portable .brain</text>

  <!-- Right Column: AIIN Clinical -->
  <rect x="618" y="366" width="486" height="620" rx="8" fill="#E8F8F3" stroke="#A7E3D1" stroke-width="2"/>
  <rect x="618" y="366" width="486" height="10" fill="#0D9473"/>
  <text x="652" y="424" font-family="{font}" font-size="17" font-weight="800" letter-spacing="3" fill="#0D9473">EDITION 02 · ROUTE /clinical</text>
  <text x="652" y="472" font-family="{font}" font-size="34" font-weight="800" fill="#0A2463">AIIN Clinical</text>
  <line x1="652" y1="498" x2="1070" y2="498" stroke="#A7E3D1" stroke-width="1.5"/>
  <text x="652" y="546" font-family="{font}" font-size="22" font-weight="700" fill="#0A2463">• Engine: Google MedGemma Open-Source</text>
  <text x="652" y="596" font-family="{font}" font-size="22" font-weight="700" fill="#0A2463">• Models: medgemma-4b-it / 27b-text-it</text>
  <text x="652" y="646" font-family="{font}" font-size="22" font-weight="700" fill="#0A2463">• Isolated Vault: aiin_clinical.db</text>
  <text x="652" y="696" font-family="{font}" font-size="22" font-weight="700" fill="#0A2463">• Strict [Clinical Source: file, Page X]</text>
  <text x="652" y="746" font-family="{font}" font-size="22" font-weight="700" fill="#0A2463">• Sepsis, Triage &amp; Guideline Q&amp;A</text>
  <text x="652" y="796" font-family="{font}" font-size="22" font-weight="700" fill="#0A2463">• SOAP Notes &amp; Patient Discharge Guides</text>
  <text x="652" y="846" font-family="{font}" font-size="22" font-weight="700" fill="#0A2463">• Critical Labs &amp; Renal Dosing Lookup</text>
  <rect x="652" y="896" width="418" height="54" rx="5" fill="#0D9473"/>
  <text x="861" y="930" text-anchor="middle" font-family="{font}" font-size="18" font-weight="800" fill="#FFFFFF">vLLM · Ollama · LiteRT Compatible</text>

  <line x1="96" y1="1044" x2="1104" y2="1044" stroke="#E5E7EB" stroke-width="1.5"/>
  <text x="96" y="1098" font-family="{font}" font-size="23" font-weight="800" fill="#0A2463">TRY LIVE: {url_label}</text>
  <text x="1104" y="1098" text-anchor="end" font-family="{font}" font-size="20" font-weight="700" fill="#0D9473">DOCKER · RENDER · CLOUDFLARE READY</text>
</svg>"""


def build_social_copy_decks(public_url: str) -> dict[str, Any]:
    clean = (public_url or "http://127.0.0.1:8080").rstrip("/")
    clinical_url = f"{clean}/clinical"
    portal_url = f"{clean}/portal"
    toolkit_url = f"{clean}/social-toolkit"

    linkedin_corporate = f"""Most teams want AI over their internal SOPs, HR handbooks, and financial spreadsheets—but cannot risk pasting confidential documents into public cloud tools.

Today we're opening up AIIN ("ARTIFICAL INTELLIGENCEI In") — a local-first, Swiss-minimalist AI workspace that runs directly over your uploaded documents with strict [Source: filename, Page X] citations on every single response.

What happens seconds after you drop your office PDFs, DOCX manuals, TXT policies, or CSV sheets into AIIN:
1. Onboarding & Basic Chat: Auto-generates 6 role-specific starter prompts and a 1-click Local LAN /onboard link.
2. Writing & Documentation Assistant: Split-screen drafting for Official Letters, Internal Memos, Policy Summaries & SOPs in your organization's archive tone.
3. SQLite History & Diff Tracker: SHA-256 versioning and automatic unified diffs whenever a policy is updated.
4. Visual & Video Bot Studio: Turns dense SOPs into step-by-step slide decks, timecoded voiceover scripts & local avatar trainers.
5. Portable .brain Export + 1-Line Website Embed Bubble (/embed.js) & Standalone Knowledge Portal (/portal).

Try AIIN live: {clean}
Explore the Public Knowledge Portal: {portal_url}

#LocalAI #EnterpriseAI #RAG #PrivacyFirst #OpenSourceAI #KnowledgeManagement #AIIN"""

    linkedin_clinical = f"""Healthcare teams shouldn't have to choose between open-source medical intelligence and strict document grounding.

Introducing AIIN Clinical — a completely isolated clinical edition of AIIN designed to deploy Google's open-source MedGemma models (google/medgemma-4b-it & google/medgemma-27b-text-it) directly over your uploaded hospital protocols, clinical guidelines, and lab reference tables.

Key architecture choices in AIIN Clinical:
• Dedicated, Isolated Clinical Vault: Separate SQLite + ChromaDB storage completely segregated from general corporate files.
• Strict Clinical Evidence Discipline: Every threshold, dosing rule, and red-flag alert cites [Clinical Source: filename, Page X].
• Built for Real Clinical Workflows: Clinical Guideline Q&A, SOAP Note Drafting, Plain-Language Patient Discharge Sheets, and Critical Lab / Renal Dosing lookups.
• Zero Vendor Lock-In: Connects to open-source MedGemma via vLLM, Local Ollama, or LiteRT-LM — with an offline grounded synthesis fallback built in.

Launch AIIN Clinical: {clinical_url}
Download our press & social assets: {toolkit_url}

(Informational clinical decision-support synthesis only — always verify with licensed clinical judgment.)

#MedGemma #ClinicalAI #HealthcareAI #OpenSourceAI #DigitalHealth #HealthTech #AIINClinical"""

    instagram_caption = f"""Meet AIIN + AIIN Clinical — private, strictly cited intelligence built directly over your documents.

Slide 01 → Drop PDFs, DOCX, TXT & CSVs. Every answer cites [Source: filename, Page X].
Slide 02 → 4 instant modules: Cited Chat, Split-Screen Drafting, SQLite Policy Diffs & Visual SOP Video Bot Studio.
Slide 03 → Separate AIIN Clinical edition deploying open-source Google MedGemma over clinical protocols & lab references.
Slide 04 → Share live via /portal, embed our 1-line Crimson Bubble on any website, or carry your trained .brain on a USB drive.

Explore live: {clean}
AIIN Clinical: {clinical_url}

#AIIN #LocalAI #MedGemma #ClinicalAI #PrivacyFirstAI #SwissDesign #MinimalistUI #OpenSourceAI #TechLaunch #AITools"""

    og_snippet = f"""<!-- Paste inside <head> for crisp LinkedIn, X, Slack & WhatsApp social link cards -->
<meta property="og:title" content="AIIN — Local-First Intelligence &amp; AIIN Clinical (MedGemma)" />
<meta property="og:description" content="Strictly cited local AI over corporate archives &amp; isolated open-source MedGemma clinical guidelines." />
<meta property="og:type" content="website" />
<meta property="og:url" content="{clean}" />
<meta property="og:image" content="{clean}/api/social-kit/asset/li_og_core.svg" />
<meta name="twitter:card" content="summary_large_image" />"""

    return {
        "public_url": clean,
        "clinical_url": clinical_url,
        "portal_url": portal_url,
        "toolkit_url": toolkit_url,
        "posts": [
            {
                "id": "linkedin_corporate",
                "platform": "LinkedIn",
                "title": "LinkedIn Founder Launch Post — AIIN Core",
                "recommended_asset": "li_og_core",
                "body": linkedin_corporate,
            },
            {
                "id": "linkedin_clinical",
                "platform": "LinkedIn",
                "title": "LinkedIn Healthcare Announcement — AIIN Clinical (MedGemma)",
                "recommended_asset": "li_og_clinical",
                "body": linkedin_clinical,
            },
            {
                "id": "instagram_carousel",
                "platform": "Instagram",
                "title": "Instagram 4-Slide Carousel Caption & Hashtags",
                "recommended_asset": "ig_carousel_1",
                "body": instagram_caption,
            },
            {
                "id": "og_meta_tags",
                "platform": "Web / Social Preview",
                "title": "OpenGraph & LinkedIn Link-Card Meta Tags",
                "recommended_asset": "li_og_core",
                "body": og_snippet,
            },
        ],
    }


def list_social_assets_metadata(public_url: str) -> dict[str, Any]:
    return {
        "assets": [
            {
                "id": a.id,
                "platform": a.platform,
                "category": a.category,
                "title": a.title,
                "dimensions": a.dimensions,
                "width": a.width,
                "height": a.height,
                "filename": a.filename,
                "description": a.description,
                "svg_url": f"/api/social-kit/asset/{a.id}.svg",
            }
            for a in SOCIAL_ASSETS
        ],
        "copy_decks": build_social_copy_decks(public_url),
    }


def build_social_kit_zip_bytes(public_url: str) -> bytes:
    """Create a complete downloadable Social Media & Press Kit ZIP archive."""
    buf = io.BytesIO()
    copy_decks = build_social_copy_decks(public_url)

    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        # 1. All Instagram & LinkedIn SVG creatives
        for spec in SOCIAL_ASSETS:
            folder = "instagram" if spec.platform == "Instagram" else "linkedin"
            svg_text = render_social_svg(spec.id, public_url=public_url)
            zf.writestr(f"{folder}/{spec.filename}", svg_text.encode("utf-8"))

        # 2. Brand Vector Logos
        for logo_name in ("logo.svg", "logo-mark.svg", "logo-clinical.svg"):
            logo_path = FRONTEND_DIR / "assets" / logo_name
            if logo_path.exists():
                zf.write(logo_path, arcname=f"brand_logos/{logo_name}")

        # 3. Copywriting Decks
        li_posts = "\n\n" + ("=" * 72) + "\n\n"
        zf.writestr(
            "copy/LINKEDIN_POSTS.md",
            (
                "# AIIN & AIIN Clinical — LinkedIn Launch Copy\n\n"
                + li_posts.join(
                    f"## {p['title']}\n\n{p['body']}"
                    for p in copy_decks["posts"]
                    if p["platform"] == "LinkedIn"
                )
                + "\n"
            ).encode("utf-8"),
        )
        zf.writestr(
            "copy/INSTAGRAM_CAPTIONS.md",
            (
                "# AIIN & AIIN Clinical — Instagram Captions & Carousel Script\n\n"
                + "\n\n".join(
                    f"## {p['title']}\n\n{p['body']}"
                    for p in copy_decks["posts"]
                    if p["platform"] == "Instagram"
                )
                + "\n"
            ).encode("utf-8"),
        )
        zf.writestr(
            "BRAND_KIT_README.md",
            f"""# AIIN & AIIN Clinical — Public Sharing & Social Media Toolkit

## Palette (Swiss White & Red Minimalism)
- Primary Canvas: `#FFFFFF` (Pure White)
- Secondary Surface: `#F9FAFB` (Soft Alabaster)
- Hairline Borders: `#E5E7EB`
- Brand Crimson Accent: `#0D9473` (Hover `#B91C1C`)
- Headings: `#0A2463` (Obsidian Charcoal)
- Body Text: `#4B5563` (Slate Gray)

## Included Directories
- `instagram/`: Square Launch Post (1080×1080), 4-Slide Portrait Carousel (1080×1350), Story/Reel Cover (1080×1920)
- `linkedin/`: OG Link Share Cards (1200×627 for AIIN & AIIN Clinical), Company Page Banner (1584×396), Architecture Infographic (1200×1200)
- `brand_logos/`: Official SVG logos for AIIN & AIIN Clinical (MedGemma)
- `copy/`: Ready-to-post LinkedIn & Instagram launch copy parameterized for `{public_url}`

Tip: Open `{public_url.rstrip('/')}/social-toolkit` in any browser to export any creative as a full-resolution PNG with one click.
""".encode("utf-8"),
        )

    return buf.getvalue()
