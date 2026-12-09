#!/usr/bin/env python3
"""Builds the static site in ./site from the extracted archive content.

Run:  python3 build.py
Only uses the Python standard library (+ macOS `sips` to shrink images).
"""
import html, os, re, shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONTENT = ROOT / "archive" / "content"
ORIG = ROOT / "assets" / "originals"
UPLOADS = Path.home() / "Downloads" / "uploads"   # resized copies + elementor thumbs (fallback only)
SITE = ROOT / "site"
IMG = SITE / "img"
MAX_W = 1800

EMAIL = "hello@gabriellelussier.com"
INSTAGRAM = "https://www.instagram.com/gbrielle.creative/"
SOCIETY6 = "https://society6.com/gabriellelussierart/collection"
BB_AMAZON = "https://www.amazon.ca/gp/product/B07TZ6GYRD/ref=dbs_a_def_rwt_bibl_vppi_i0"
BB_CHAPTERS = "https://www.chapters.indigo.ca/en-ca/books/beautifully-broken-a-rhythmic-inner/9781090163325-item.html"
YEAR = 2026

misses = []
used_imgs = {}


# ---------------------------------------------------------------- images
def safe(name):
    return re.sub(r"[^A-Za-z0-9._-]+", "-", name).strip("-")


def width_of(p):
    out = subprocess.run(["sips", "-g", "pixelWidth", str(p)], capture_output=True, text=True).stdout
    m = re.search(r"pixelWidth: (\d+)", out)
    return int(m.group(1)) if m else 0


def place(src, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        return
    if src.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp") and width_of(src) > MAX_W:
        subprocess.run(["sips", "-Z", str(MAX_W), str(src), "--out", str(dest)], capture_output=True)
        if dest.exists():
            return
    shutil.copy2(src, dest)


def resolve(rel):
    """'uploads/2023/06/foo-1024x705.png' -> web path '/img/2023-06/foo.png' (or None)."""
    if rel in used_imgs:
        return used_imgs[rel]
    rel = rel.split("?")[0]
    sub = rel[len("uploads/"):] if rel.startswith("uploads/") else rel
    d, name = os.path.split(sub)
    stem, ext = os.path.splitext(name)
    found = None
    if d.startswith("elementor/thumbs"):
        p = UPLOADS / sub
        if p.exists():
            dest = IMG / "thumbs" / safe(name)
            place(p, dest)
            used_imgs[rel] = "/img/thumbs/" + safe(name)
            return used_imgs[rel]
    else:
        base = re.sub(r"-\d+x\d+$", "", stem)
        for cand in (stem, base, base + "-scaled"):
            for e in (ext, ext.lower()):
                p = ORIG / d / (cand + e)
                if p.exists():
                    found = p
                    break
            if found:
                break
        if not found:                      # fall back to the resized copy WordPress made
            p = UPLOADS / sub
            if p.exists():
                found = p
    if not found:
        misses.append(rel)
        used_imgs[rel] = None
        return None
    out_name = safe(d.replace("/", "-") + "/" + found.name).replace("-", "-", 1)
    out_rel = Path(safe(d.replace("/", "-"))) / safe(found.name)
    place(found, IMG / out_rel)
    used_imgs[rel] = "/img/" + str(out_rel)
    return used_imgs[rel]


# ---------------------------------------------------------------- content parsing
JUNK = {"Menu", "Skip to content", "Read More", "Load More", "End of Content.", "View my resume"}


def parse(slug):
    items = []
    for line in (CONTENT / f"{slug}.txt").read_text(encoding="utf8").splitlines():
        m = re.match(r"\[(\w+)\] (.*)", line)
        if not m:
            continue
        kind, val = m.groups()
        if kind == "img":
            path, _, alt = val.partition(" | alt=")
            if path.endswith("gab.svg"):
                continue
            items.append(("img", path, alt))
        elif kind in ("link",):
            continue
        elif val in JUNK:
            continue
        else:
            items.append((kind, val, ""))
    return items


def esc(t):
    t = html.escape(t, quote=False)
    return re.sub(r"(https?://[^\s<)]+[^\s<).,;:])",
                  lambda m: f'<a href="{m.group(1)}" rel="noopener">{m.group(1)}</a>', t)


def render_items(items):
    out, i = [], 0
    n = len(items)
    while i < n:
        kind, val, alt = items[i]
        if kind == "li":
            lis = []
            while i < n and items[i][0] == "li":
                lis.append(f"<li>{esc(items[i][1])}</li>")
                i += 1
            out.append("<ul>" + "".join(lis) + "</ul>")
            continue
        if kind == "img":
            figs = []
            while i < n and items[i][0] == "img":
                src = resolve(items[i][1])
                if src:
                    figs.append(f'<img src="{src}" alt="{html.escape(items[i][2], quote=True)}" loading="lazy">')
                i += 1
            if figs:
                cls = "gallery" if len(figs) > 1 else "figure"
                out.append(f'<div class="{cls}">' + "".join(figs) + "</div>")
            continue
        if kind == "embed":
            if "vimeo.com" in val:
                vid = re.search(r"video/(\d+)", val)
                if vid:
                    out.append(f'<div class="video"><iframe src="https://player.vimeo.com/video/{vid.group(1)}" '
                               f'title="Video" loading="lazy" allowfullscreen></iframe></div>')
            elif val.endswith(".mp4"):
                out.append(f'<div class="video"><video src="{val}" controls preload="metadata"></video></div>')
            i += 1
            continue
        if kind == "h1":
            i += 1
            continue
        if kind in ("h2", "h3", "h5", "h6"):
            out.append(f"<h2>{esc(val)}</h2>")
        elif kind == "h4":
            out.append(f"<h3>{esc(val)}</h3>")
        elif kind == "blockquote":
            out.append(f"<blockquote>{esc(val)}</blockquote>")
        else:
            out.append(f"<p>{esc(val)}</p>")
        i += 1
    return "\n".join(out)


# ---------------------------------------------------------------- page shell
NAV = [("home", "/"), ("about", "/about/"), ("design", "/design/"),
       ("fine art", "/fine-art/"), ("contact", "/contact/"), ("shop", "/shop/")]


def shell(title, body, path, desc="", body_class=""):
    def link(label, href):
        here = href == path or (href != "/" and path.startswith(href))
        cur = ' aria-current="page"' if here else ""
        return f'<a href="{href}"{cur}>{label}</a>'
    nav = "".join(link(label, href) for label, href in NAV)
    full_title = "gbrielle.design" if path == "/" else f"{title} | gbrielle.design"
    desc = desc or "Gabrielle Lussier is an artist and designer practicing in Edmonton, AB."
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(full_title)}</title>
<meta name="description" content="{html.escape(desc, quote=True)}">
<meta property="og:title" content="{html.escape(full_title, quote=True)}">
<meta property="og:description" content="{html.escape(desc, quote=True)}">
<link rel="icon" href="/img/favicon.png">
<link rel="stylesheet" href="/css/style.css">
</head>
<body class="{body_class}">
<a class="skip" href="#main">Skip to content</a>
<header class="site-header">
  <a class="logo" href="/" aria-label="Gabrielle Lussier, home"><img src="/img/gab.svg" alt="" width="150" height="150"></a>
  <button class="menu-toggle" aria-expanded="false" aria-controls="nav">menu</button>
  <nav id="nav" aria-label="Main">{nav}</nav>
</header>
<main id="main">
{body}
</main>
<footer class="site-footer">
  <div class="cols">
    <div><a href="/">home</a><a href="/about/">about</a><a href="/files/Resume_Updated_2023.pdf">résumé</a></div>
    <div><a href="/fine-art/">fine art</a><a href="/design/">design</a><a href="/contact/">contact</a></div>
    <div><a href="mailto:{EMAIL}">email</a><a href="{INSTAGRAM}" rel="noopener">instagram</a></div>
    <div><a href="/shop/">shop</a><a href="{SOCIETY6}" rel="noopener">society6</a>
      <a href="{BB_CHAPTERS}" rel="noopener">beautifully broken: chapters</a>
      <a href="{BB_AMAZON}" rel="noopener">beautifully broken: amazon</a></div>
  </div>
  <p class="copy">copyright © {YEAR} gabrielle lussier</p>
</footer>
<script src="/js/site.js"></script>
</body>
</html>
"""


def write(path, content):
    p = SITE / path.strip("/") / "index.html" if path != "/" else SITE / "index.html"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf8")


# ---------------------------------------------------------------- projects
PROJECTS = [  # slug, kind, newest first
    ("firefoxonboarding", "design"), ("blue-cross-employee-choice", "design"),
    ("cpsa-web-illustrations", "design"), ("pill-popper-concept-app", "design"),
    ("airbnb-usability-audit", "design"), ("esosort-conference", "design"),
    ("epcor-case-study", "design"), ("critical-interactions", "design"),
    ("marathon-challenge", "design"), ("stamp-collection", "design"),
    ("navigating-unsteadiness", "fine-art"), ("glimpse", "fine-art"),
]
SLUG_BY_TITLE = {
    "cpsa web & print illustrations": "cpsa-web-illustrations", "pill popper: concept app": "pill-popper-concept-app",
    "airbnb usability audit": "airbnb-usability-audit", "esosort conference": "esosort-conference",
    "epcor case study": "epcor-case-study", "critical interactions": "critical-interactions",
    "marathon challenge": "marathon-challenge", "stamp collection": "stamp-collection",
    "navigating unsteadiness": "navigating-unsteadiness", "glimpse": "glimpse",
}
EXTRA_CARDS = {  # projects added after the 2022 listing snapshot
    "firefoxonboarding": dict(title="Firefox 106 onboarding", cats="Design, UI/UX, professional project",
        text="Lead designer on the redesign of Firefox's major-release onboarding flow, including a new illustration set.",
        img="uploads/2023/06/Screenshot-2023-06-14-at-7.40.47-PM-1024x512.png"),
    "blue-cross-employee-choice": dict(title="Blue Cross Employee Choice", cats="Design, UI/UX, professional project",
        text="Designing an online flow that lets business owners get a quote and buy health benefits without calling customer service.",
        img="uploads/2023/06/Screenshot-2023-06-14-at-12.42.04-PM-1024x634.png"),
}


def project_page(slug):
    items = parse(slug)
    title = next(v for k, v, _ in items if k == "h1")
    tags = ""
    rest = []
    seen_h1 = False
    for k, v, a in items:
        if k == "h1" and not seen_h1:
            seen_h1 = True
            continue
        if seen_h1 and not tags and k == "li":
            tags = v
            continue
        rest.append((k, v, a))
    # drop a repeated subtitle that is the same as the title
    if rest and rest[0][0] == "h4" and rest[0][1].lower().replace("’", "'") == title.lower():
        rest = rest[1:]
    body = f"""<article class="project">
<p class="back"><a href="/{'fine-art' if dict(PROJECTS)[slug] == 'fine-art' else 'design'}/">&larr; all {'fine art' if dict(PROJECTS)[slug] == 'fine-art' else 'design'}</a></p>
<h1>{esc(title)}</h1>
<p class="tags">{esc(tags)}</p>
{render_items(rest)}
</article>"""
    first_p = next((v for k, v, _ in rest if k == "p"), "")
    write(f"/{slug}/", shell(title, body, f"/{slug}/", desc=first_p[:155]))


def listing(kind):
    items = parse(kind)
    heading = "Design" if kind == "design" else "Fine art"
    cats, cards, i = [], [], 0
    n = len(items)
    while i < n:
        k, v, a = items[i]
        if k == "li":
            cats.append(v)
        if k == "img" and i + 3 < n and items[i + 2][0] == "h2":
            cards.append(dict(img=v, cats=items[i + 1][1], title=items[i + 2][1], text=items[i + 3][1]))
            i += 4
            continue
        i += 1
    by_slug = {}
    for c in cards:
        s = SLUG_BY_TITLE.get(c["title"].lower())
        if s:
            by_slug[s] = c
    if kind == "design":
        for s, c in EXTRA_CARDS.items():
            by_slug[s] = c
    order = [s for s, k in PROJECTS if k == kind and s in by_slug]
    cat_names = [c for c in cats if c.lower() != f"all {kind}".replace("-", " ")]
    buttons = '<button class="on" data-filter="all">all</button>' + "".join(
        f'<button data-filter="{html.escape(c.lower(), quote=True)}">{html.escape(c.lower())}</button>' for c in cat_names)
    out = []
    for s in order:
        c = by_slug[s]
        src = resolve(c["img"])
        tags = " ".join(t.strip().lower() for t in c["cats"].split(","))
        tag_attr = "|".join(t.strip().lower() for t in c["cats"].split(","))
        out.append(f"""<a class="card" href="/{s}/" data-tags="{html.escape(tag_attr, quote=True)}">
  {'<img src="%s" alt="" loading="lazy">' % src if src else ''}
  <span class="meta">{html.escape(c['cats'].lower())}</span>
  <h2>{html.escape(c['title'].lower() if c['title'].lower() == c['title'] else c['title'])}</h2>
  <p>{html.escape(c['text'])}</p>
</a>""")
    body = f"""<section class="listing">
<h1>{heading}</h1>
<div class="filters" role="group" aria-label="Filter projects">{buttons}</div>
<div class="grid">
{''.join(out)}
</div>
</section>"""
    write(f"/{kind}/", shell(heading, body, f"/{kind}/",
          desc=f"{heading} work by Gabrielle Lussier."))


# ---------------------------------------------------------------- hand-built pages
def home():
    body = """<section class="hero">
  <div class="hero-text">
    <h1>Pleased to meet you! My name is <span class="name">Gabrielle Lussier</span> and I’m an
    <mark>artist</mark> and <mark>designer</mark> practicing in Edmonton, AB.</h1>
    <p class="welcome">Welcome to my home on the internet.<br>Make yourself comfortable,<br>and I hope you enjoy your stay.</p>
  </div>
  <img class="ring" src="/img/gcircle.png" alt="" width="360" height="360">
</section>"""
    write("/", shell("Home", body, "/"))


def about():
    place(ORIG / "2021/12/Lussier_headshot_2.png", IMG / "headshot.png")
    L = lambda url, t: f'<a href="{url}" rel="noopener">{t}</a>'
    body = f"""<section class="about">
<h1>Hi! I’m Gabrielle.</h1>
<div class="about-grid">
<img class="headshot" src="/img/headshot.png" alt="Portrait of Gabrielle Lussier" width="400">
<div class="prose">
<p>Pleased to meet you! My name is Gabrielle Lussier and I go by she/her pronouns.</p>
<p>A little about me: I grew up in Northern Alberta in {L('http://www.treaty8.ca/', 'Treaty 8 Territory')}, and am of French Canadian and Indigenous heritage. I’m a proud member of the {L('https://albertametis.com/', 'Métis Nation of Alberta')}, and I’ve lived in {L('https://www.ealt.ca/indigenous-connections-blog-list/amiskwaciy-wskahikan-edmonton-history', 'amiskwaciy-wâskahikan (Edmonton)')} for the past 5 years, and consider it my home.</p>
<p>I received my {L('https://www.ualberta.ca/art-design/undergraduate-programs/bfa-art-and-design.html', 'Bachelor of Fine Arts')} and my {L('https://www.ualberta.ca/art-design/undergraduate-programs/bachelor-of-design/index.html', 'Bachelor of Design')} from the {L('https://www.ualberta.ca/index.html', 'University of Alberta')} in 2017 and 2019, respectively. I currently work as a UX designer, but I also have a strong fine art practice (with a show currently touring Alberta—check out my <a href="/fine-art/">art page</a> to learn more).</p>
<p>My design practice is rooted in human-centred design principals, accessible and inclusive design, as well as design informed by advocacy and activism. My most meaningful work comes from amplifying the voices of marginalized populations and BIPOC communities.</p>
<p>My fine art practice revolves around themes such as the juxtaposition of private emotion and public space, creating tangible remnants of fleeting moments, and the personal experiences of mental health ramifications. These concepts are expressed through poetry, abstract painting, photography, and mixed media.</p>
<p>Besides art and design, in my spare time I enjoy playing soccer (although an ACL reconstruction has put that on hold), dystopian fiction, New York Times crossword puzzles, turtlenecks, and Oxford commas. Oh, and if you couldn’t already tell, I love the colour yellow (and even have a yellow car to prove it.)</p>
<p>Thanks for stopping by.</p>
<p><a class="button" href="/files/Resume_Updated_2023.pdf">View my résumé</a></p>
</div>
</div>
</section>"""
    write("/about/", shell("About", body, "/about/", desc="About Gabrielle Lussier: UX designer and fine artist in Edmonton, AB."))


def contact():
    body = f"""<section class="contact">
<h1>Think we’d be great together?</h1>
<p class="lede">Don’t be a stranger, say hello.</p>
<p><a class="button" href="mailto:{EMAIL}">{EMAIL}</a></p>
<p><a href="{INSTAGRAM}" rel="noopener">instagram: @gbrielle.creative</a></p>
</section>"""
    write("/contact/", shell("Contact", body, "/contact/"))


def shop():
    src = resolve("uploads/2021/11/words-so-soft-framed-prints-1-300x300.jpg")
    src2 = resolve("uploads/2021/11/41sRiviqZTL-198x300.jpg")
    body = f"""<section class="shop">
<h1>Shop</h1>
<div class="shop-block">
{'<img src="%s" alt="Framed art print">' % src if src else ''}
<div>
<h2>Looking for prints?</h2>
<p>Check out my Society6 page to purchase art prints, framed prints, and more.</p>
<p><a class="button" href="{SOCIETY6}" rel="noopener">Shop at Society6</a></p>
<p>Can’t find what you’re looking for, or are interested in purchasing an original? Contact me at <a href="mailto:{EMAIL}">{EMAIL}</a>.</p>
</div>
</div>
<div class="shop-block">
{'<img src="%s" alt="Cover of Beautifully Broken">' % src2 if src2 else ''}
<div>
<h2>Looking for my book of poetry?</h2>
<p>Interested in purchasing <em>Beautifully Broken</em>? Check out the links below to find out where you can purchase a copy of your own.</p>
<p><a class="button" href="{BB_AMAZON}" rel="noopener">Shop on Amazon</a>
<a class="button" href="{BB_CHAPTERS}" rel="noopener">Shop at Chapters</a></p>
<p>If you are local to Edmonton, you can purchase a copy at
<a href="https://maps.google.com/maps?q=audrey%27s%20books" rel="noopener">Audrey’s Books</a> or
<a href="https://maps.google.com/maps?q=tix%20on%20the%20square" rel="noopener">Tix on the Square</a>.</p>
</div>
</div>
</section>"""
    write("/shop/", shell("Shop", body, "/shop/"))


def not_found():
    body = '<section class="contact"><h1>Page not found</h1><p class="lede">That page doesn’t live here (anymore).</p><p><a class="button" href="/">Back home</a></p></section>'
    (SITE / "404.html").write_text(shell("Page not found", body, "/404"), encoding="utf8")


def main():
    SITE.mkdir(exist_ok=True)
    (SITE / "files").mkdir(exist_ok=True)
    shutil.copy2(ORIG / "2023/10/Resume_Updated_2023.pdf", SITE / "files/Resume_Updated_2023.pdf")
    for src, dst in (("2021/01/gab.svg", "gab.svg"), ("2021/01/gcircle.png", "gcircle.png"), ("2021/01/favicon.png", "favicon.png")):
        (IMG).mkdir(parents=True, exist_ok=True)
        shutil.copy2(ORIG / src, IMG / dst)
    place(ORIG / "2021/01/Web-1920-–-3@2x.png", IMG / "bg.png")
    home(); about(); contact(); shop(); not_found()
    for slug, _ in PROJECTS:
        project_page(slug)
    listing("design"); listing("fine-art")
    print("images missing:", len(misses))
    for m in misses:
        print("  ", m)
    print("images used:", len([v for v in used_imgs.values() if v]))


if __name__ == "__main__":
    main()
