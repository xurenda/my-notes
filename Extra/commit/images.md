---
date: 2026-12-31 15:47
modified: 2026-12-31 15:54
---

# 图片压缩和引用更新

这个文件给 AI 处理笔记库图片时读取。压缩参数由脚本执行，不要自己另定一套。不要把文件名改成有意义的名称，文件名主体保持原样，只改后缀。

相关文件：

- `compress_images.py`：把图片转成 WebP，必要时缩小尺寸。转成 WebP 反而更大时，改为压缩原格式。默认只预览，不改文件。
- `list_images.py`：列出图片以及被哪些笔记引用。只读。
- `rewrite_image_refs.py`：按映射更新笔记里的图片引用。默认只预览。
- `image_common.py`：上面几个脚本共用的路径和依赖检查。

## 依赖

这些脚本需要：

- `python3`
- Pillow，并且 Pillow 能读写 WebP

在笔记库根目录检查：

```bash
python3 -c "from PIL import Image; Image.new('RGB', (1, 1)).save('/tmp/quartz-webp-check.webp', 'WEBP')"
```

缺少 `python3`、缺少 Pillow、或 Pillow 不能写 WebP 时，提醒用户安装或修复，然后停止。不要改用其他压缩工具，也不要跳过检查继续做。

用户可全局安装 Pillow。当前这台电脑上的 Homebrew Python 可能不允许直接 `pip install`。安装后必须保证笔记库里运行的 `python3` 能 `import PIL`，并且能写 WebP。

可以按 pip 的提示选择一种方式，例如：

```bash
python3 -m pip install --user --break-system-packages Pillow
```

或者使用虚拟环境，但之后运行脚本的也必须是那个环境里的 `python3`。

## 压缩规则

- 处理 `.png`、`.jpg`、`.jpeg`、`.bmp`、`.webp`。
- `.gif` 先跳过，避免损坏动画。
- 动画 WebP、APNG 等多帧图片也跳过，避免压成单帧。
- 空文件或无法识别的图片跳过并报错，不要让整次任务中断后假装成功。
- 如果目标 `.webp` 已经存在，跳过并报错，避免覆盖。
- 输出一律为 `.webp`。
- 画质优先保真，WebP 质量为 90。
- 宽或高超过 2160 时，按比例缩小，使宽和高都不超过 2160。
- 已经是 `.webp`、尺寸未超限、并且再压也不会更小，就保持原文件。
- 转成 WebP 后如果文件更大，并且尺寸没有缩小，就不要转成 WebP，改为在原格式上压缩。PNG 和 BMP 用无损压缩，JPEG 按质量 90 重编码。原格式压缩后如果更小，就替换原文件，后缀不变，笔记引用也不用改。原格式压缩后如果没有更小，就保留原文件。
- 跳过 `.git/`、`.obsidian/`、`.trash/`、`node_modules/`、`Extra/fonts/`、`Extra/commit/`、`Extra/Excalidraw/`、`Extra/Template/`。
- 不处理网络图片，也不处理笔记正文里的示例代码。
- 调色板 PNG 如果带透明信息，转成 WebP 时要保留透明通道，不能把透明背景压成不透明。
- 更新引用时跳过代码块和行内代码里的示例链接，只改真正的图片引用。

脚本默认是预览。只有加上 `--apply` 才会改原文件。

## 文件名规则

不要把文件名改成有意义的名称。`Pasted image 20240201222213.png`、`image-20220125211715019.png`、`1.png` 这类名称都保留原来的文件名主体。

压缩成 WebP 时只改后缀，形式是 `a.webp`，不是 `a.png.webp`。例如：

- `a.png` 变成 `a.webp`
- `Pasted image 20240201222213.png` 变成 `Pasted image 20240201222213.webp`

如果按压缩规则保留了原文件，后缀也不要改。`.gif` 和动画图片跳过压缩时，保持原文件名。

后缀变化后必须同步改笔记引用。引用替换用 `rewrite_image_refs.py`，不要手工逐条改几百上千处链接。改完后抽查几篇笔记，确认链接、尺寸后缀和路径都还在。

映射文件用 JSON，路径相对于笔记库根目录：

```json
{
  "003.后端/001.Java/004.SSM/assets/Pasted image 20240201222213.png": "003.后端/001.Java/004.SSM/assets/Pasted image 20240201222213.webp"
}
```

## 用户发送 commit 时

在处理 frontmatter 之前做图片任务。只处理这次新增、修改、重命名和未跟踪的图片，以及这些图片所在的笔记引用。不要在普通 commit 里做全库压缩。

1. 检查依赖。缺少就提醒用户并停止。
2. 运行 `python3 Extra/commit/compress_images.py --changed`，查看预览。
3. 没有需要处理的图片时，继续后面的 frontmatter 流程。
4. 有需要处理的图片时，运行 `python3 Extra/commit/compress_images.py --changed --apply --map-out /tmp/notes-image-compress.json`。
5. 如果映射文件不是空对象，运行 `python3 Extra/commit/rewrite_image_refs.py --map /tmp/notes-image-compress.json --apply`，把 `.png`、`.jpg` 等旧引用改到新的 `.webp`。映射为空时跳过这一步。压缩脚本因为个别文件失败而返回非 0 时，只要已经写出映射，仍要先按映射更新已转换图片的引用，然后再报告失败的文件并停止，不要提交。
6. 抽查被改动的笔记，确认图片能打开、引用已更新，并且文件名主体没有被改成别的名称。
7. 然后继续 frontmatter 检查、提交和推送。

这次 commit 如果改了笔记正文里的图片引用，这些 md 也算改动过的笔记，后面仍按 frontmatter 规则处理。草稿笔记如果只是图片引用被脚本更新，不要借机补 frontmatter。

## 第一次全库处理

全库处理不要绑在普通 `commit` 上。等用户明确要求，并且指定了范围后再做。

建议顺序：

1. 用户先指定一个小文件夹。
2. 对该文件夹预览压缩：
   `python3 Extra/commit/compress_images.py --path "某个文件夹"`
3. 用户确认后，再对该文件夹真正压缩并更新引用。不要把文件名改成有意义的名称。
4. 小文件夹没问题后，用户再要求全库处理。
5. 全库同样先预览，再 `--apply`，然后更新引用并抽查。不要把文件名改成有意义的名称。

全库第一次工作量比较大，不要在用户只发送 `commit` 时擅自开始。

## 常用命令

在笔记库根目录运行。

预览整个库将如何压缩：

```bash
python3 Extra/commit/compress_images.py
```

预览某个文件夹：

```bash
python3 Extra/commit/compress_images.py --path "011.文科/003.经济/001.老邢微观经济学"
```

真正压缩某个文件夹，并写出映射：

```bash
python3 Extra/commit/compress_images.py --path "011.文科/003.经济/001.老邢微观经济学" --apply --map-out /tmp/notes-image-compress.json
```

按映射更新引用：

```bash
python3 Extra/commit/rewrite_image_refs.py --map /tmp/notes-image-compress.json --apply
```

列出某个文件夹里的图片和引用：

```bash
python3 Extra/commit/list_images.py --path "011.文科/003.经济/001.老邢微观经济学"
```
