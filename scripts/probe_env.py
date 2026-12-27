#!/usr/bin/env python3
"""环境能力探测：ffmpeg 滤镜、字体、本地音频模型、ffprobe。

用法: python probe_env.py [--models /path/to/sound-models]
模型根目录优先级：--models 参数 > 环境变量 SOUND_MODELS_DIR > ~/sound-models

输出一份「能力清单」，直接决定流水线走哪条路（字幕烧录方式、能否本地配音等）。
"""
import os
import shutil
import subprocess
import sys

DEFAULT_MODELS = os.environ.get("SOUND_MODELS_DIR") or os.path.expanduser("~/sound-models")

MODEL_NAME_HINTS = {
    "tts": ["cosy", "voxcpm", "ming", "indextts", "qwen3-tts", "tts"],
    "sfx": ["stable-audio", "sa3", "audio"],
    "asr": ["transcribe", "whisper", "asr"],
}

FF_CANDIDATES = ["ffmpeg", "/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg",
                 "/usr/bin/ffmpeg"]
WANT_FILTERS = ["subtitles", "ass", "drawtext", "zoompan", "xfade", "overlay", "loudnorm", "amix"]
FONT_CANDIDATES = [
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/System/Library/Fonts/STHeiti Light.ttc",
    "/System/Library/Fonts/Supplemental/Songti.ttc",
    "/System/Library/Fonts/Helvetica.ttc",
]


def which_ffmpeg():
    found = []
    for c in FF_CANDIDATES:
        p = shutil.which(c) if not c.startswith("/") else (c if os.path.exists(c) else None)
        if p and p not in found:
            found.append(os.path.realpath(p))
    return found


def filters_of(ff):
    try:
        out = subprocess.run([ff, "-hide_banner", "-filters"], capture_output=True, text=True).stdout
    except Exception:
        return set()
    names = set()
    for line in out.splitlines():
        parts = line.split()
        if len(parts) > 2 and parts[0].startswith(("T", "A", "V", "S", "C", "N", ".")):
            names.add(parts[1])
        elif len(parts) > 2 and parts[1] in WANT_FILTERS:
            names.add(parts[1])
    return names


def version_of(ff):
    try:
        out = subprocess.run([ff, "-hide_banner", "-version"], capture_output=True, text=True).stdout
        return out.splitlines()[0].strip() if out else "?"
    except Exception:
        return "?"


def scan_models(root):
    res = []
    if not root or not os.path.isdir(root):
        return res
    for name in sorted(os.listdir(root)):
        path = os.path.join(root, name)
        if not os.path.isdir(path):
            continue
        size = 0
        for dp, _, fs in os.walk(path):
            for f in fs:
                try:
                    size += os.path.getsize(os.path.join(dp, f))
                except OSError:
                    pass
        kind = "?"
        low = name.lower()
        for k, hints in MODEL_NAME_HINTS.items():
            if any(h in low for h in hints):
                kind = k
                break
        # 找可执行入口
        entry = ""
        for cand in os.listdir(path):
            cp = os.path.join(path, cand)
            if os.path.isfile(cp) and os.access(cp, os.X_OK) and not cand.endswith((".so", ".onnx", ".bin")):
                entry = cand
                break
            if cand == "bin" and os.path.isdir(cp):
                for c2 in os.listdir(cp):
                    if os.access(os.path.join(cp, c2), os.X_OK):
                        entry = "bin/" + c2
                        break
        res.append((name, kind, size, entry))
    return res


def main():
    root = DEFAULT_MODELS
    if "--models" in sys.argv:
        root = sys.argv[sys.argv.index("--models") + 1]

    print("=" * 60)
    print("环境能力清单")
    print("=" * 60)

    print("\n[ffmpeg]")
    ffs = which_ffmpeg()
    if not ffs:
        print("  ✗ 未找到 ffmpeg —— 合成不可用，需先安装")
        fset = set()
    else:
        fset = set()
        for ff in ffs:
            print("  · %s  %s" % (version_of(ff), ff))
            fset |= filters_of(ff)
    for f in WANT_FILTERS:
        mark = "✓" if f in fset else "✗"
        print("    %s %s" % (mark, f))
    if "subtitles" not in fset and "drawtext" not in fset:
        print("    → 字幕必须走 PNG overlay：python scripts/make_subs.py final.srt 字幕/")
    if "zoompan" not in fset:
        print("    → 无 zoompan，静帧占位不可用，只能给静止画面")

    print("\n[字体]")
    any_font = False
    for f in FONT_CANDIDATES:
        if os.path.exists(f):
            print("  ✓", f)
            any_font = True
    if not any_font:
        print("  ✗ 无中文粗体，字幕渲染会横竖不分")

    print("\n[swift / 字幕渲染]")
    sv = "/usr/bin/swiftc"
    print("  %s swiftc" % ("✓" if os.path.exists(sv) else "✗"))
    print("  %s /tmp/render_sub（已编译）" % ("✓" if os.path.exists("/tmp/render_sub") else "✗ 首次运行 make_subs.py 会自动编译"))

    print("\n[本地音频模型] %s" % root)
    models = scan_models(root)
    if not models:
        print("  ✗ 目录不存在或为空 —— 需走外部 TTS 或先下载模型")
    for name, kind, size, entry in models:
        print("  · %-46s %-4s %6.1f GB  %s" % (name, kind, size / 2**30, ("入口:" + entry) if entry else "无可执行入口"))
    has_tts = any(k == "tts" for _, k, _, _ in models)
    has_sfx = any(k == "sfx" for _, k, _, _ in models)
    print("  → 对白可用本机 TTS: %s ｜ 音效/BGM 可用本机: %s" % ("是" if has_tts else "否，需外部", "是" if has_sfx else "否，需外部"))

    print("\n[磁盘]")
    try:
        st = os.statvfs("/")
        print("  %.0f GB 可用" % (st.f_bavail * st.f_frsize / 2**30))
    except Exception:
        pass

    print("\n[视频生成额度]")
    print("  · 未知，调用失败两次即视为用尽 → 切 Ken Burns 静态占位，不要重试")

    print("\n" + "=" * 60)
    print("建议路线：字幕=%s；配音=%s；音效=%s" % (
        "SRT 直烧" if "subtitles" in fset else "PNG overlay",
        "本机" if has_tts else "外部",
        "本机" if has_sfx else "外部"))


if __name__ == "__main__":
    main()
