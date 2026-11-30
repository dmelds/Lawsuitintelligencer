#!/usr/bin/env python3
"""
Put "Share on LinkedIn" and "Copy link" at the foot of every interview.

LinkedIn already sends about one visit in seven to this site, and nearly all of it lands on the
interviews, from posts by the editor and by the people interviewed. These two controls let a
reader pass a piece on the same way. They sit in the article's own <footer>, under the editor's
line, so nothing in the intro or the Q&A sends a reader off the page.

Which pages: every page that interviews.html links to and that is an Article with an
article-byline-end line. A new interview gets the links on the push that adds its row to
interviews.html; there is no list here to edit.

What each control does:

  Share on LinkedIn   a plain link to LinkedIn's share page, so it works without JavaScript. The
                      address it hands LinkedIn is the page's canonical URL plus
                      ?utm_source=linkedin&utm_medium=social&utm_campaign=reader_share
                      &utm_content=interview_foot
                      so the visit still counts as LinkedIn, and the campaign tells a reader's
                      share from the editor's own posts.
  Copy link           copies the canonical URL plus
                      ?utm_source=share&utm_medium=referral&utm_campaign=reader_share
                      &utm_content=interview_foot
                      and says "Link copied." The button ships hidden and the script shows it,
                      so a reader without JavaScript sees only the LinkedIn link.

A press of either is GA4 event "share" (the recommended event) with method "linkedin" or "copy",
content_type "interview" and item_id the page slug. The GA4 tag is not in this repo, so the
script checks for gtag before it calls it.

The block sits between <!-- LI-SHARE:BEGIN --> and <!-- LI-SHARE:END -->. A later run replaces
it in place. The links are page furniture, so they never move a page's dateModified or its
Updated note; the workflow (.github/workflows/share-links.yml) commits with [skip lastmod]
[skip actions]. A page is written only when its block changed. A page that carries the block
and is no longer an interview loses it.

    python3 scripts/add_share_links.py            # write the pages that changed
    python3 scripts/add_share_links.py --dry-run  # list them, write nothing
    python3 scripts/add_share_links.py --check    # exit 1 when an interview lacks the current block
"""

from __future__ import annotations

import argparse
import glob
import html
import os
import re
import sys
from urllib.parse import quote

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HUB = "interviews.html"
BEGIN, END = "<!-- LI-SHARE:BEGIN -->", "<!-- LI-SHARE:END -->"
BLOCK = re.compile(r"[ \t]*" + re.escape(BEGIN) + r".*?" + re.escape(END) + r"\n?", re.S)
BYLINE_END = re.compile(r'(?m)^([ \t]*)<p class="article-byline-end">.*?</p>[ \t]*\n', re.S)
CANONICAL = re.compile(r'<link rel="canonical" href="([^"]+)"')
ARTICLE = re.compile(r'"@type":\s*"(?:News)?Article"')
SLOT = "interview_foot"
LINKEDIN_TAGS = f"?utm_source=linkedin&utm_medium=social&utm_campaign=reader_share&utm_content={SLOT}"
COPY_TAGS = f"?utm_source=share&utm_medium=referral&utm_campaign=reader_share&utm_content={SLOT}"

esc = lambda s: html.escape(s, quote=True)  # noqa: E731

CSS = """<style id="li-share-css">
.article-share{display:flex;flex-wrap:wrap;align-items:center;gap:4px 24px;margin-top:20px;font-family:var(--mono);font-size:12px;letter-spacing:.06em;text-transform:uppercase;color:var(--ink-soft)}
.article-share a,.article-share button{display:inline-block;padding:10px 0 3px;border:0;border-bottom:1px solid var(--accent);background:none;color:var(--accent);font:inherit;letter-spacing:inherit;text-transform:inherit;text-decoration:none;cursor:pointer}
.article-share button[hidden]{display:none}
.article-share a:hover,.article-share button:hover{color:var(--ink);border-bottom-color:var(--ink)}
.article-share a:focus-visible,.article-share button:focus-visible{outline:2px solid var(--ink);outline-offset:3px}
.article-share .article-share-status{color:var(--ink-soft)}
.article-share .article-share-status:empty{display:none}
</style>"""

JS = """<script>
(function(){
  if (window.__liShare) return; window.__liShare = true;
  function boot(){
    var box = document.querySelector('.article-share');
    if (!box) return;
    var page = box.getAttribute('data-page') || '';
    var url = box.getAttribute('data-copy') || location.href;
    var link = box.querySelector('a');
    var btn = box.querySelector('button');
    var st = box.querySelector('.article-share-status');
    function ga(method){
      if (typeof window.gtag === 'function') window.gtag('event', 'share', {method: method, content_type: 'interview', item_id: page});
    }
    if (link) link.addEventListener('click', function(){ ga('linkedin'); });
    if (!btn || !st) return;
    function say(t){ st.textContent = t; }
    function byHand(){ say('Copy this link: ' + url); }
    function oldCopy(){
      var ok = false, ta = document.createElement('textarea');
      ta.value = url; ta.setAttribute('readonly', ''); ta.setAttribute('aria-hidden', 'true');
      ta.style.position = 'fixed'; ta.style.top = '-1000px';
      document.body.appendChild(ta); ta.select();
      try { ok = document.execCommand('copy'); } catch (e) { ok = false; }
      document.body.removeChild(ta); btn.focus();
      return ok;
    }
    btn.addEventListener('click', function(){
      ga('copy');
      function done(){ say('Link copied.'); }
      function fallback(){ if (oldCopy()) done(); else byHand(); }
      if (navigator.clipboard && navigator.clipboard.writeText) {
        try { navigator.clipboard.writeText(url).then(done, fallback); } catch (e) { fallback(); }
      } else { fallback(); }
    });
    btn.hidden = false;
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot); else boot();
})();
</script>"""


def interviews() -> list:
    """Slugs of the interview pages, in the order interviews.html lists them."""
    with open(os.path.join(ROOT, HUB), encoding="utf-8") as fh:
        hub = fh.read()
    out = []
    for slug in re.findall(r'href="([a-z0-9-]+)"', hub):
        path = os.path.join(ROOT, slug + ".html")
        if slug in out or not os.path.exists(path):
            continue
        with open(path, encoding="utf-8") as fh:
            page = fh.read()
        if ARTICLE.search(page) and 'class="article-byline-end"' in page:
            out.append(slug)
    return out


def block(slug: str, canonical: str, indent: str) -> str:
    linkedin = "https://www.linkedin.com/sharing/share-offsite/?url=" + quote(canonical + LINKEDIN_TAGS, safe="")
    lines = [
        BEGIN,
        *CSS.split("\n"),
        f'<p class="article-share" data-page="{esc(slug)}" data-copy="{esc(canonical + COPY_TAGS)}">',
        f'  <a href="{esc(linkedin)}" target="_blank" rel="noopener">Share on LinkedIn</a>',
        '  <button type="button" hidden>Copy link</button>',
        '  <span class="article-share-status" role="status" aria-live="polite"></span>',
        "</p>",
        *JS.split("\n"),
        END,
    ]
    return "\n".join(indent + ln for ln in lines) + "\n"


def place(text: str, slug: str) -> tuple:
    """(new_text, how). how is "" when the page has no editor's line to sit under."""
    canon = CANONICAL.search(text)
    if not canon:
        return text, ""
    bare = BLOCK.sub("", text, count=1)
    m = BYLINE_END.search(bare)
    if not m:
        return text, ""
    new = bare[:m.end()] + block(slug, canon.group(1), m.group(1)) + bare[m.end():]
    return new, ("replaced" if BEGIN in text else "under the editor's line")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    os.chdir(ROOT)
    write = not (args.dry_run or args.check)

    pages = interviews()
    if not pages:
        print(f"::error::no interview pages found from {HUB}")
        return 1

    changed, problems = [], []
    for slug in pages:
        path = slug + ".html"
        with open(path, encoding="utf-8") as fh:
            old = fh.read()
        new, how = place(old, slug)
        if not how:
            problems.append(f"{path}: no canonical link or no article-byline-end line")
            continue
        if new.count(BEGIN) != 1 or new.count(END) != 1:
            problems.append(f"{path}: the LI-SHARE markers are not a single pair")
            continue
        if new != old:
            changed.append((path, how))
            if write:
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write(new)

    # A page that carries the links and is no longer an interview loses them.
    listed = {slug + ".html" for slug in pages}
    for path in sorted(glob.glob("*.html")):
        if path in listed:
            continue
        with open(path, encoding="utf-8") as fh:
            old = fh.read()
        if BEGIN not in old:
            continue
        changed.append((path, "removed (not an interview)"))
        if write:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(BLOCK.sub("", old, count=1))

    verb = "changed" if write else "would change"
    print(f"{len(pages)} interviews; {verb} {len(changed)} file(s)")
    for path, how in changed:
        print(f"  {path}: {how}")
    for p in problems:
        print(f"::error::{p}")
    if args.check and changed:
        print("::error::these pages do not carry the current share links; run scripts/add_share_links.py")
        return 1
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
