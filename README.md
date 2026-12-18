# 每日托福阅读 · 播客

每天把一篇托福阅读文章（`articles/YYYY-MM-DD.md`）转成美音和英音两个 MP3，发布成两个播客：

- 美音：`https://charleszhao0909.github.io/toefl-listening/feed-us.xml`
- 英音：`https://charleszhao0909.github.io/toefl-listening/feed-gb.xml`

文章文件格式：第一行 `# 中文标题`，第二行类别，空一行后是英文正文（段落之间空一行）。
推送到 `main` 后，GitHub Actions 用 edge-tts 生成音频（存为 Release `audio` 的附件），再更新 GitHub Pages 上的播客订阅源。
