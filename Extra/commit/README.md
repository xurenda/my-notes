---
date: 2026-12-31 13:26
modified: 2026-12-31 15:55
---

# commit 时的检查和处理

这个目录给 AI 在用户发送 `commit` 时读取。先读完本文件，再改笔记、再提交。图片任务还要再读 `images.md`。frontmatter 任务还要再读 `frontmatter.md`。

目录：`Extra/commit/`

- `README.md`：commit 流程，以及本目录怎么用。
- `frontmatter.md`：笔记 frontmatter 的字段、YAML 写法、permalink、tags 和检查脚本。
- `check_frontmatter.py`：只读检查脚本，检查 permalink 和 tags。
- `tags.md`：允许使用的分类标签列表。
- `images.md`：图片压缩和引用更新的规则。文件名主体保持不变，只把后缀改成 `.webp`。
- `compress_images.py`：把图片转成 WebP，必要时缩小尺寸。默认只预览。
- `list_images.py`：列出图片和引用位置。只读。
- `rewrite_image_refs.py`：按映射更新笔记里的图片引用。默认只预览。
- `image_common.py`：图片脚本共用的路径和依赖检查。

## 用户发送 commit 时要做的事

1. 在笔记库里查看当前改动了哪些文件，包括已修改、已暂存、重命名和未跟踪的文件。
2. 先按 `images.md` 处理这次改动里的图片：检查依赖，压缩成 WebP，更新引用。不要把文件名改成有意义的名称，只改后缀。缺少 `python3`、Pillow，或脚本报错时，提醒用户并停止。不要在普通 commit 里做全库压缩。
3. 再按 `frontmatter.md` 处理这次改动的普通笔记。草稿、图纸和 `Extra/` 下的文件按该文件中的例外处理。
4. 写 permalink 和 tags 之前，先运行 `check_frontmatter.py`，并阅读 `tags.md`。检查脚本报告的问题要先处理，再提交。
5. 然后执行 `git add .`，`git commit -m` 加上能说明这次改了哪些笔记的提交说明。没有改动时不要做空提交。
6. push 之前先 `git pull`。如果有冲突，解决后再 push。解决冲突时，如果遇到 `.obsidian/workspace.json`，直接用当前这份覆盖，也就是保留本机现在的 `workspace.json`，不要用远程的版本。其他冲突自行解决；如果拿不准或有问题，停下来问用户，让用户决定。推送失败就停下来告诉用户原因，不要改用强制推送。
7. 完成后告诉用户：改了哪些图片和 md、补了哪些 frontmatter、提交说明和推送结果。

用户发送 `commit` 就是明确要求提交并推送。

当前电脑没有 python 环境时，提醒用户安装，并停止。图片脚本还需要 Pillow，详见 `images.md`。缺少依赖时，提醒用户并停止。图片脚本因为个别文件失败而报错时，如果已经压缩了一部分图片，先按映射更新这些图片的引用，再提醒用户并停止，不要提交。
