#!/usr/bin/env python3
"""Turn articles/*.md into MP3s + sentence timings, a reading page and two podcast feeds (site/)."""
import datetime as dt
import html
import json
import os
import pathlib
import re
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
INTRO = "TOEFL reading for {}."


def sh(*args, check=True):
    return subprocess.run(args, check=check, text=True, capture_output=True)


def release_assets():
    r = sh("gh", "api", f"repos/{REPO}/releases/tags/{RELEASE}", check=False)
    if r.returncode != 0:
        sh("gh", "release", "create", RELEASE, "--repo", REPO, "--title", "Audio",
           "--notes", "MP3 files and timings for the podcast.")
        return {}
    return {a["name"]: a for a in json.loads(r.stdout)["assets"]}


def download(asset, dest):
    with open(dest, "wb") as f:
        subprocess.run(["gh", "api", "-H", "Accept: application/octet-stream",
                        f"repos/{REPO}/releases/assets/{asset['id']}"], stdout=f, check=True)


def parse(path):
    """# title / category / passage / ## 参考译文 / ## 词汇讲解 / ## 语法讲解"""
    text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
    lines = text.split("\n")
    title = lines[0].lstrip("# ").strip()
    category = lines[1].strip() if len(lines) > 1 else ""
    rest = "\n".join(lines[2:])
    parts = re.split(r"^##\s+(.+?)\s*$", rest, flags=re.M)
    body = parts[0].strip()
    sections = {parts[i].strip(): parts[i + 1].strip() for i in range(1, len(parts) - 1, 2)}
    paras = [re.sub(r"\s+", " ", p).strip() for p in re.split(r"\n\s*\n", body) if p.strip()]
    return {"title": title, "category": category, "paras": paras, "sections": sections}


def spoken_date(d):
    return d.strftime("%B ") + str(d.day) + d.strftime(", %Y")


def srt_cues(srt):
    cues = []
    for block in re.split(r"\n\s*\n", srt.strip()):
        ls = block.strip().split("\n")
        if len(ls) < 3:
            continue
        m = re.match(r"(\S+)\s*-->\s*(\S+)", ls[1])
        if not m:
            continue

        def sec(t):
            h, mi, s = t.replace(",", ".").split(":")
            return int(h) * 3600 + int(mi) * 60 + float(s)

        cues.append({"s": round(sec(m[1]), 2), "e": round(sec(m[2]), 2), "t": " ".join(ls[2:]).strip()})
    return cues


norm = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())


def to_paras(cues, paras):
    """Assign each sentence cue to a paragraph, in order. Skips the spoken intro."""
    rem = [norm(p) for p in paras]
    out = [[] for _ in paras]
    p = 0
    for c in cues:
        n = norm(c["t"])
        if not n:
            continue
        if n.startswith("toeflreadingfor") and not any(out):
            continue
        while p < len(rem) - 1 and len(rem[p]) < 3:
            p += 1
        if not rem[p].startswith(n[:12]) and p < len(rem) - 1 and rem[p + 1].startswith(n[:12]):
            p += 1
        i = rem[p].find(n)
        if i >= 0:
            rem[p] = rem[p][i + len(n):]
        out[p].append(c)
    return out


def main():
    today = dt.datetime.now(JST).date()
    articles = []
    for p in sorted((ROOT / "articles").glob("*.md")):
        try:
            d = dt.date.fromisoformat(p.stem)
        except ValueError:
            continue
        if (today - d).days <= KEEP_DAYS:
            articles.append((d, parse(p)))

    assets = release_assets()
    tmp = pathlib.Path(tempfile.mkdtemp())
    for d, a in articles:
        for key, (voice, _, _) in VOICES.items():
            base = f"{d.isoformat()}-{key}"
            if f"{base}.mp3" in assets and f"{base}.srt" in assets:
                continue
            txt = tmp / f"{base}.txt"
            txt.write_text(INTRO.format(spoken_date(d)) + "\n\n" + "\n\n".join(a["paras"]) + "\n", encoding="utf-8")
            sh("edge-tts", "--voice", voice, "--file", str(txt),
               "--write-media", str(tmp / f"{base}.mp3"), "--write-subtitles", str(tmp / f"{base}.srt"))
            for ext in ("mp3", "srt"):
                sh("gh", "release", "upload", RELEASE, str(tmp / f"{base}.{ext}"), "--repo", REPO, "--clobber")
            print("made", base)
    assets = release_assets()

    site = ROOT / "site"
    shutil.rmtree(site, ignore_errors=True)
    (site / "audio").mkdir(parents=True)
    (site / "data").mkdir()
    shutil.copy(ROOT / "cover.png", site / "cover.png")
    shutil.copy(ROOT / "web" / "index.html", site / "index.html")
    (site / ".nojekyll").write_text("")

    index = []
    for d, a in sorted(articles, key=lambda x: x[0], reverse=True):
        day = {"date": d.isoformat(), "title": a["title"], "category": a["category"],
               "trans": a["sections"].get("参考译文", ""), "vocab": a["sections"].get("词汇讲解", ""),
               "grammar": a["sections"].get("语法讲解", ""), "audio": {}}
        for key in VOICES:
            base = f"{d.isoformat()}-{key}"
            if f"{base}.mp3" not in assets or f"{base}.srt" not in assets:
                continue
            download(assets[f"{base}.mp3"], site / "audio" / f"{base}.mp3")
            download(assets[f"{base}.srt"], tmp / f"{base}.srt")
            cues = srt_cues((tmp / f"{base}.srt").read_text(encoding="utf-8"))
            day["audio"][key] = {"src": f"audio/{base}.mp3", "size": assets[f"{base}.mp3"]["size"],
                                 "paras": to_paras(cues, a["paras"])}
        if not day["audio"]:
            continue
        (site / "data" / f"{d.isoformat()}.json").write_text(json.dumps(day, ensure_ascii=False), encoding="utf-8")
        index.append({"date": day["date"], "title": day["title"], "category": day["category"]})
    (site / "data" / "index.json").write_text(json.dumps(index, ensure_ascii=False), encoding="utf-8")

    for key, (voice, label, lang) in VOICES.items():
        items = []
        for e in index:
            day = json.loads((site / "data" / f"{e['date']}.json").read_text(encoding="utf-8"))
            au = day["audio"].get(key)
            if not au:
                continue
            d = dt.date.fromisoformat(e["date"])
            pub = dt.datetime.combine(d, dt.time(8, 0), JST).strftime("%a, %d %b %Y %H:%M:%S %z")
            first = " ".join(c["t"] for c in (au["paras"][0] if au["paras"] else []))
            items.append(f"""    <item>
      <title>{html.escape(d.strftime('%m/%d') + ' · ' + e['title'])}</title>
      <description>{html.escape(e['category'] + chr(10) + chr(10) + first + chr(10) + chr(10) + '原文和译文：' + SITE_URL + '/#' + e['date'])}</description>
      <link>{SITE_URL}/#{e['date']}</link>
      <pubDate>{pub}</pubDate>
      <guid isPermaLink="false">{e['date']}-{key}.mp3</guid>
      <enclosure url="{SITE_URL}/{au['src']}" length="{au['size']}" type="audio/mpeg"/>
      <itunes:episodeType>full</itunes:episodeType>
    </item>""")
        feed = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd">
  <channel>
    <title>每日托福阅读 · {label}</title>
    <link>{SITE_URL}/</link>
    <language>{lang}</language>
    <description>每天一篇托福难度的英文文章朗读（{label}）。原文和译文：{SITE_URL}/</description>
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


if __name__ == "__main__":
    main()
