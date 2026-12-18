#!/usr/bin/env python3
"""Turn articles/*.md into MP3s (release assets) and two podcast feeds (site/)."""
import datetime as dt
import html
import json
import os
import pathlib
import shutil
import subprocess
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
REPO = os.environ["GITHUB_REPOSITORY"]  # owner/name
OWNER, NAME = REPO.split("/")
SITE_URL = f"https://{OWNER.lower()}.github.io/{NAME}"
RELEASE = "audio"
KEEP_DAYS = 90
VOICES = {
    "us": ("en-US-AvaMultilingualNeural", "美音", "en-us"),
    "gb": ("en-GB-SoniaNeural", "英音", "en-gb"),
}
JST = dt.timezone(dt.timedelta(hours=9))


def sh(*args, check=True):
    return subprocess.run(args, check=check, text=True, capture_output=True)


def release_assets():
    r = sh("gh", "release", "view", RELEASE, "--repo", REPO, "--json", "assets", check=False)
    if r.returncode != 0:
        sh("gh", "release", "create", RELEASE, "--repo", REPO, "--title", "Audio",
           "--notes", "MP3 files for the podcast feeds.")
        return {}
    return {a["name"]: a for a in json.loads(r.stdout)["assets"]}


def parse(path):
    lines = path.read_text(encoding="utf-8").splitlines()
    title = lines[0].lstrip("# ").strip()
    category = lines[1].strip() if len(lines) > 1 else ""
    body = "\n".join(lines[2:]).strip()
    return title, category, body


def spoken_date(d):
    return d.strftime("%B ") + str(d.day) + d.strftime(", %Y")


def main():
    today = dt.datetime.now(JST).date()
    articles = []
    for p in sorted((ROOT / "articles").glob("*.md")):
        try:
            d = dt.date.fromisoformat(p.stem)
        except ValueError:
            continue
        if (today - d).days <= KEEP_DAYS:
            articles.append((d, *parse(p)))

    assets = release_assets()
    tmp = pathlib.Path(tempfile.mkdtemp())
    for d, title, category, body in articles:
        for key, (voice, _, _) in VOICES.items():
            name = f"{d.isoformat()}-{key}.mp3"
            if name in assets:
                continue
            txt = tmp / f"{name}.txt"
            txt.write_text(f"TOEFL reading for {spoken_date(d)}.\n\n{body}\n", encoding="utf-8")
            out = tmp / name
            sh("edge-tts", "--voice", voice, "--file", str(txt), "--write-media", str(out))
            sh("gh", "release", "upload", RELEASE, str(out), "--repo", REPO, "--clobber")
            print("made", name, out.stat().st_size)
    assets = release_assets()

    site = ROOT / "site"
    shutil.rmtree(site, ignore_errors=True)
    site.mkdir()
    shutil.copy(ROOT / "cover.png", site / "cover.png")
    for key, (voice, label, lang) in VOICES.items():
        items = []
        for d, title, category, body in sorted(articles, reverse=True):
            name = f"{d.isoformat()}-{key}.mp3"
            a = assets.get(name)
            if not a:
                continue
            url = f"https://github.com/{REPO}/releases/download/{RELEASE}/{name}"
            pub = dt.datetime.combine(d, dt.time(8, 0), JST).strftime("%a, %d %b %Y %H:%M:%S %z")
            first = body.split("\n\n")[0]
            items.append(f"""    <item>
      <title>{html.escape(d.strftime('%m/%d') + ' · ' + title)}</title>
      <description>{html.escape(category + chr(10) + chr(10) + first)}</description>
      <pubDate>{pub}</pubDate>
      <guid isPermaLink="false">{name}</guid>
      <enclosure url="{url}" length="{a['size']}" type="audio/mpeg"/>
      <itunes:episodeType>full</itunes:episodeType>
    </item>""")
        feed = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd">
  <channel>
    <title>每日托福阅读 · {label}</title>
    <link>{SITE_URL}/</link>
    <language>{lang}</language>
    <description>每天一篇托福难度的英文文章朗读（{label}）。</description>
    <itunes:author>每日托福阅读</itunes:author>
    <itunes:image href="{SITE_URL}/cover.png"/>
    <itunes:explicit>false</itunes:explicit>
    <itunes:block>Yes</itunes:block>
    <itunes:category text="Education"><itunes:category text="Language Learning"/></itunes:category>
{chr(10).join(items)}
  </channel>
</rss>
"""
        (site / f"feed-{key}.xml").write_text(feed, encoding="utf-8")

    (site / "index.html").write_text(f"""<!doctype html><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>每日托福阅读</title>
<body style="font-family:-apple-system,sans-serif;max-width:560px;margin:40px auto;padding:0 20px;line-height:1.6">
<h1>每日托福阅读</h1><p>在 iPhone「播客」App 里：资料库 → 右上角 ⋯ → 「通过 URL 关注节目」，粘贴下面的地址。</p>
<p><b>美音：</b><br><code>{SITE_URL}/feed-us.xml</code></p>
<p><b>英音：</b><br><code>{SITE_URL}/feed-gb.xml</code></p>
<p>共 {len(articles)} 天的文章。</p></body>
""", encoding="utf-8")
    (site / ".nojekyll").write_text("")


if __name__ == "__main__":
    main()
