# 每日托福阅读 · 听力

每天把一篇托福阅读文章（`articles/YYYY-MM-DD.md`）转成美音和英音两个 MP3，并发布：

- 阅读播放页（边听边看原文、逐句高亮、译文和讲解）：https://charleszhao0909.github.io/toefl-listening/
- 播客 · 美音：https://charleszhao0909.github.io/toefl-listening/feed-us.xml
- 播客 · 英音：https://charleszhao0909.github.io/toefl-listening/feed-gb.xml

## 文章文件格式

```
# 中文标题
类别 · 地区
（空行）
英文正文，段落之间空一行

## 参考译文
……
## 词汇讲解
……
## 语法讲解
……
```

推送到 `main` 后，GitHub Actions 用 edge-tts 生成音频和逐句时间（存为 Release `audio` 的附件），再更新 GitHub Pages。
