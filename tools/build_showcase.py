"""Build the no-buy showcase version of the site into /showcase/.

Some retailers don't allow linking to a site with an online shop, so
sawor.ch/showcase/ is a copy of the site with every buy/order element removed:

  * Stripe "Buy now" button, "Secure checkout via Stripe" note and the mobile
    sticky buy bar on the CompactBeam page
  * "Order" buttons and the "email us to order" note on the spare parts page
  * Shop terms (checkout, payment, shipping, returns) on the legal page;
    only the legal notice and the warranty remain
  * No links back to the main site (hreflang/canonical/JSON-LD removed,
    pages are marked noindex so they don't compete with the main site)

Prices are kept. Assets (images, css, js, documents) are shared with the main
site and not copied.

Usage (from the repository root):  python tools/build_showcase.py
Re-run it after every change to the main pages, then commit showcase/.
"""

import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "showcase"

PAGES = [
    "index.html",
    "datasheet.html",
    "datasheet-bsw250.html",
    "datasheet-cob200.html",
    "spareparts.html",
    "legal.html",
    "manual.html",
    "de/index.html",
    "de/datasheet.html",
    "de/datasheet-bsw250.html",
    "de/datasheet-cob200.html",
    "de/spareparts.html",
    "de/legal.html",
]


class BuildError(Exception):
    pass


def sub(pattern, repl, text, page, what, count=None, flags=re.S):
    """re.subn that fails loudly when the expected markup is not found.

    count=None means "at least one match"; an int means "exactly that many".
    """
    new, n = re.subn(pattern, repl, text, flags=flags)
    if n == 0 or (count is not None and n != count):
        expected = "at least 1" if count is None else str(count)
        raise BuildError(f"{page}: {what}: expected {expected} match(es), found {n}")
    return new


def common(html, page):
    # Shared assets live one folder further up now.
    html = sub(r"""(["'(])((?:\.\./)?)(assets|images|documents)/""",
               r"\1../\2\3/", html, page, "asset paths")

    # Keep search engines away and drop every reference to the main site's URLs.
    # The showcase has no sale page; link to the normal product page instead.
    html = html.replace("winter-sale.html", "datasheet.html")
    html = re.sub(r'\s*<meta name="robots"[^>]*>', "", html)
    html = sub(r'(<meta charset="utf-8" />)',
               r'\1\n\t\t<meta name="robots" content="noindex, nofollow" />',
               html, page, "charset meta", count=1)
    html = re.sub(r'\s*<link rel="(?:alternate|canonical)"[^>]*>', "", html)
    html = re.sub(r'\s*<script type="application/ld\+json">.*?</script>', "", html, flags=re.S)
    # Social link previews should point to the showcase, not the shop pages.
    html = html.replace('property="og:url" content="https://sawor.ch/',
                        'property="og:url" content="https://sawor.ch/showcase/')

    # Legal page only contains the legal notice + warranty now.
    html = html.replace("Legal Notice &amp; Terms", "Legal Notice")
    html = html.replace("Impressum &amp; AGB", "Impressum")
    return html


def datasheet_compactbeam(html, page):
    html = sub(r'\s*<a id="buy-link".*?</a>', "", html, page, "buy button", count=1)
    html = sub(r'\s*<span[^>]*><i class="fas fa-lock[^>]*></i>[^<]*Stripe[^<]*</span>', "",
               html, page, "Stripe checkout note", count=1)
    html = sub(r'\s*<!-- Mobile sticky buy bar -->\s*<div id="sticky-buy".*?</a>\s*</div>', "",
               html, page, "sticky buy bar", count=1)
    html = sub(r"\s*\(function\(\) \{\s*var bar = document\.getElementById\('sticky-buy'\);.*?\}\)\(\);",
               "", html, page, "sticky buy bar script", count=1)
    # Footer had extra bottom padding to make room for the sticky bar.
    html = sub(r'pt-6 pb-24 md:pb-6', "py-6", html, page, "footer padding", count=1)
    html = html.replace(">Shop Spare Parts<", ">View Spare Parts<")
    if re.search(r"stripe|buy now|jetzt kaufen", html, re.I):
        raise BuildError(f"{page}: buy/Stripe reference still present")
    return html


def spareparts(html, page):
    # "To order a spare part, email us ..." note
    html = sub(r'\s*<p[^>]*>(?:To order a spare part|Um ein Ersatzteil zu bestellen).*?</p>', "",
               html, page, "order note", count=1)
    # mailto order link builder + the Order button in each card
    html = sub(r'\s*function orderLink\(item\) \{.*?\n\s*\}\n', "\n", html, page,
               "orderLink()", count=1)
    html = sub(r"""\s*'<a href="' \+ orderLink\(item\).*?'</a>' \+""", "", html, page,
               "order button", count=1)
    if "orderLink" in html or "mailto:info@sawor.ch?subject" in html:
        raise BuildError(f"{page}: order link still present")
    return html


def legal(html, page):
    # Pull the warranty clause (section 7) out of the T&C and drop the rest.
    m = re.search(r'<section>\s*<h3[^>]*>[^<]*</h3>(.*?)</section>', html, re.S)
    if not m:
        raise BuildError(f"{page}: terms section not found")
    w = re.search(r'<h4[^>]*>7\.\s*([^<]*)</h4>(.*?)(?=\s*<h4)', m.group(1), re.S)
    if not w:
        raise BuildError(f"{page}: warranty clause not found")
    title, body = w.group(1).strip(), w.group(2)
    h3 = ('<h3 class="text-white text-lg md:text-xl font-bold uppercase tracking-widest '
          'border-b border-zinc-800 pb-2 mb-4">' + title + '</h3>')
    html = html[:m.start()] + "<section>\n\t\t\t\t\t" + h3 + body + "\n\t\t\t\t</section>" + html[m.end():]

    html = html.replace("Legal Notice &amp; Terms and Conditions", "Legal Notice")
    html = re.sub(r"Impressum (?:&amp;|&|und) (?:AGB|Allgemeine Geschäftsbedingungen)", "Impressum", html)
    html = html.replace("Legal notice and terms and conditions of", "Legal notice of")
    return html


def build():
    if OUT.exists():
        shutil.rmtree(OUT)
    for page in PAGES:
        html = (ROOT / page).read_text(encoding="utf-8")
        html = common(html, page)
        name = Path(page).name
        if name == "datasheet.html":
            html = datasheet_compactbeam(html, page)
        elif name == "spareparts.html":
            html = spareparts(html, page)
        elif name == "legal.html":
            html = legal(html, page)
        if "buy.stripe.com" in html or "thank-you" in html:
            raise BuildError(f"{page}: shop link still present")
        target = OUT / page
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(html, encoding="utf-8", newline="")
        print(f"  showcase/{page}")


if __name__ == "__main__":
    try:
        build()
    except BuildError as e:
        print(f"Build failed: {e}", file=sys.stderr)
        print("The main page markup changed; update tools/build_showcase.py.", file=sys.stderr)
        sys.exit(1)
    print("Showcase built.")
