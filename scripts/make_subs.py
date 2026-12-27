#!/usr/bin/env python3
"""SRT -> 逐条字幕 PNG + _subtimes.json（配合 assemble.py 的 subtitles 字段）。

用法:
    python make_subs.py final.srt 字幕/ [--size 62] [--width 1080] [--height 1920] [--base 0.80]
                                    [--pad-in 0.03] [--pad-out 0.08]

依赖: macOS + swiftc（用 scripts/render_sub.swift 编译渲染器）。首次运行自动编译到 /tmp/render_sub。
srt 为空或不存在时，可用 --texts "句子1|句子2|..." --times "0.02-3.10|3.18-5.18|..." 直接指定。
"""
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SWIFT = os.path.join(HERE, "render_sub.swift")
BIN = "/tmp/render_sub"


def ensure_binary():
    if os.path.exists(BIN) and os.path.getmtime(BIN) > os.path.getmtime(SWIFT):
        return BIN
    if not os.path.exists(SWIFT):
        sys.exit("找不到 render_sub.swift")
    swiftc = "/usr/bin/swiftc"
    if not os.path.exists(swiftc):
        sys.exit("本机没有 swiftc，无法渲染字幕 PNG")
    p = subprocess.run([swiftc, "-O", SWIFT, "-o", BIN], capture_output=True, text=True)
    if p.returncode != 0:
        sys.exit("编译失败:\n" + p.stderr[-2000:])
    return BIN


def parse_srt(path):
    raw = open(path, encoding="utf-8-sig").read().replace("\r\n", "\n")
    cues = []
    for block in re.split(r"\n\s*\n", raw.strip()):
        lines = [l for l in block.split("\n") if l.strip()]
        if len(lines) < 2:
            continue
        m = re.search(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)", block)
        if not m:
            continue
        g = [int(x) for x in m.groups()]
        start = g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000.0
        end = g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000.0
        # 文本 = 时间码行之后的所有行（跳过序号行与时间码行）
        ts_line = next(i for i, l in enumerate(lines) if "-->" in l)
        text = " ".join(lines[ts_line + 1:]).strip()
        text = re.sub(r"<[^>]+>", "", text).strip()
        cues.append((start, end, text))
    return cues


def main():
    args = sys.argv[1:]
    opts = {}
    positional = []
    i = 0
    while i < len(args):
        if args[i].startswith("--"):
            k = args[i][2:]
            v = args[i + 1] if i + 1 < len(args) else ""
            if k in ("texts", "times"):
                opts[k] = v
                i += 2
            elif k in ("size", "width", "height", "base", "pad-in", "pad-out"):
                opts[k] = v
                i += 2
            else:
                i += 1
        else:
            positional.append(args[i])
            i += 1

    size = opts.get("size", "62")
    width = opts.get("width", "1080")
    height = opts.get("height", "1920")
    base = opts.get("base", "0.80")
    pad_in = float(opts.get("pad-in", 0.03))
    pad_out = float(opts.get("pad-out", 0.08))

    if "texts" in opts:
        texts = opts["texts"].split("|")
        ranges = opts["times"].split("|")
        cues = []
        for t, r in zip(texts, ranges):
            a, b = r.split("-")
            cues.append((float(a), float(b), t.strip()))
        outdir = positional[1] if len(positional) > 1 else "字幕"
    else:
        if not positional:
            sys.exit(__doc__)
        srt = positional[0]
        outdir = positional[1] if len(positional) > 1 else os.path.join(os.path.dirname(srt) or ".", "字幕")
        cues = parse_srt(srt)

    if not cues:
        sys.exit("没有解析到字幕条目")

    os.makedirs(outdir, exist_ok=True)
    binp = ensure_binary()
    times = []
    for n, (start, end, text) in enumerate(cues, 1):
        png = os.path.join(outdir, "SUB_%d.png" % n)
        # 宽度自适应：汉字字宽≈字号，左右各留 96px 安全边，超了缩字号而不是换行
        fs = int(min(float(size), max(40.0, (float(width) - 192.0) / max(1, len(text)))))
        p = subprocess.run([binp, text, png, str(fs), width, height, base],
                           capture_output=True, text=True)
        if p.returncode != 0:
            sys.exit("渲染失败 %s: %s" % (png, p.stderr[-500:]))
        times.append({"png": png, "start": round(max(0.0, start - pad_in), 3),
                      "end": round(end + pad_out, 3)})
        print("SUB_%d  %.2f-%.2f  %s" % (n, start, end, text))

    js = os.path.join(os.path.dirname(os.path.abspath(outdir)), "_subtimes.json")
    json.dump(times, open(js, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("写出", js, "共", len(times), "条")


if __name__ == "__main__":
    main()
