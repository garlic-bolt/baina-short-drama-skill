#!/usr/bin/env python3
"""按 timeline.json 出片：静帧 Ken Burns + 视频片段 + 多层音频混音 + 字幕叠加 + 响度归一。

用法:
    python assemble.py timeline.json            # 出片
    python assemble.py timeline.json --check    # 只校验素材
    python assemble.py timeline.json --dry      # 只打印命令
    python assemble.py timeline.json --ffmpeg /path/to/ffmpeg

timeline.json 规范见 references/storyboard-schema.md（v2）。
- clips: file / type(still|video) / trim / motion / transition / transition_dur
- audio: file / start / volume / type
- subtitles: [{png,start,end}]，省略则自动读同目录 _subtimes.json
- srt: 若本机 ffmpeg 有 libass 且没有 PNG 字幕数组，则自动烧录
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

MOTION = {
    "zoom_in":      ("1+0.12*on/{D}", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),
    "zoom_in_slow": ("1+0.05*on/{D}", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),
    "zoom_out":     ("1.14-0.11*on/{D}", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),
    "pan_left":     ("1.10", "(iw-iw/zoom)*(1-on/{D})", "ih/2-(ih/zoom/2)"),
    "pan_right":    ("1.10", "(iw-iw/zoom)*(on/{D})", "ih/2-(ih/zoom/2)"),
    "hold":         ("1.02", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),
}
TRANSITIONS = {"cut": None, "fade": "fade", "dissolve": "dissolve"}
STILL_EXT = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".bmp"}


def find_ffmpeg(explicit=None):
    if explicit:
        return explicit
    env = os.environ.get("FFMPEG")
    if env and os.path.exists(env):
        return env
    for c in ("ffmpeg", "/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg", "/usr/bin/ffmpeg"):
        p = shutil.which(c) if not c.startswith("/") else (c if os.path.exists(c) else None)
        if p:
            return p
    sys.exit("找不到 ffmpeg，请用 --ffmpeg 指定或用环境变量 FFMPEG")


def has_filter(ff, name):
    try:
        out = subprocess.run([ff, "-hide_banner", "-filters"], capture_output=True, text=True).stdout
    except Exception:
        return False
    for line in out.splitlines():
        parts = line.split()
        if len(parts) > 2 and parts[1] == name:
            return True
    return False


def _run_ffmpeg(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        print("命令失败:\n" + " ".join(cmd)[:600])
        print(p.stderr[-3000:])
        sys.exit(1)
    return p.stdout


def guess_type(c):
    if c.get("type"):
        return c["type"]
    return "still" if os.path.splitext(c["file"])[1].lower() in STILL_EXT else "video"


def main():
    args = sys.argv[1:]
    ff_arg = None
    if "--ffmpeg" in args:
        i = args.index("--ffmpeg")
        ff_arg = args[i + 1]
        del args[i:i + 2]
    check = "--check" in args
    dry = "--dry" in args
    args = [a for a in args if not a.startswith("--")]
    if not args:
        sys.exit(__doc__)

    tl_path = args[0]
    base = os.path.dirname(os.path.abspath(tl_path)) or "."
    tl = json.load(open(tl_path, encoding="utf-8"))
    W, H = int(tl.get("width", 1080)), int(tl.get("height", 1920))
    FPS = int(tl.get("fps", 24))
    total = tl.get("duration")
    lufs = float(tl.get("loudness_target", -14.0))
    clips, audio = tl.get("clips", []), tl.get("audio", [])
    subs = tl.get("subtitles") or []
    srt_only = None
    if isinstance(subs, str):          # 兼容旧 schema：subtitles 是 srt 路径
        srt_only, subs = subs, []
    if not subs:
        st = os.path.join(base, "_subtimes.json")
        if os.path.exists(st):
            subs = json.load(open(st, encoding="utf-8"))
    out = os.path.join(base, tl.get("output", "final.mp4"))
    media = tl.get("media_dir")          # 素材根目录（相对 timeline 所在目录或绝对路径）

    def p(x):
        if os.path.isabs(x):
            return x
        if media:
            cand = os.path.join(base if not os.path.isabs(media) else "", media, x)
            if os.path.exists(cand):
                return cand
            if os.path.exists(x):
                return x
            return cand
        return os.path.join(base, x)

    missing = [c["file"] for c in clips if not os.path.exists(p(c["file"]))]
    missing += [a["file"] for a in audio if not os.path.exists(p(a["file"]))]
    missing += [s["png"] for s in subs if not os.path.exists(p(s["png"]))]
    if missing:
        print("缺失素材 %d 个：" % len(missing))
        for m in missing:
            print("  -", m, "→", p(m))
        print("提示：可在 timeline.json 加 \"media_dir\" 指定素材根目录，或用绝对路径。")
        sys.exit(1)
    if not clips:
        sys.exit("timeline 里没有 clips")
    dur_sum = sum(float(c.get("trim") or 0) for c in clips)
    if total and abs(dur_sum - float(total)) > 0.05:
        print("[警告] clips 累计 %.3fs 与 duration %.3fs 不一致" % (dur_sum, float(total)))
    if check:
        print("校验通过：%d 片段 / %d 音轨 / %d 字幕，累计 %.2fs" %
              (len(clips), len(audio), len(subs), dur_sum))
        return

    ff = find_ffmpeg(ff_arg)
    tmp = tempfile.mkdtemp(prefix="baina_")

    # --dry 模式：只打印命令，不执行、不写文件
    def run(cmd):
        if dry:
            print(" ·", " ".join(cmd))
            return ""
        return _run_ffmpeg(cmd)

    # ---------- 每镜规整成统一规格 ----------
    norm = []
    for i, c in enumerate(clips, 1):
        src = p(c["file"])
        dur = float(c.get("trim") or 3.0)
        tgt = os.path.join(tmp, "c%02d.mp4" % i)
        if guess_type(c) == "still":
            D = max(2, round(dur * FPS))
            z, x, y = MOTION.get(c.get("motion", "zoom_in"), MOTION["zoom_in"])
            z, x, y = z.format(D=D), x.format(D=D), y.format(D=D)
            vf = ("scale=%d:%d:force_original_aspect_ratio=increase,"
                  "crop=%d:%d,"
                  "zoompan=z='%s':x='%s':y='%s':d=1:s=%dx%d:fps=%d,"
                  "setsar=1,format=yuv420p") % (W * 2, H * 2, W * 2, H * 2, z, x, y, W, H, FPS)
            cmd = [ff, "-hide_banner", "-loglevel", "error", "-y", "-loop", "1",
                   "-t", "%.3f" % dur, "-i", src, "-vf", vf, "-r", str(FPS),
                   "-c:v", "libx264", "-preset", "medium", "-crf", "19",
                   "-pix_fmt", "yuv420p", tgt]
        else:
            vf = ("scale=%d:%d:force_original_aspect_ratio=decrease,"
                  "pad=%d:%d:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=%d,format=yuv420p") % (W, H, W, H, FPS)
            cmd = [ff, "-hide_banner", "-loglevel", "error", "-y", "-i", src,
                   "-t", "%.3f" % dur, "-vf", vf,
                   "-c:v", "libx264", "-preset", "medium", "-crf", "19",
                   "-pix_fmt", "yuv420p", "-an", tgt]
        if dry:
            print("[clip %d]" % i, end=" ")
        run(cmd)
        norm.append((tgt, dur, c))

    # ---------- 拼接 ----------
    video = os.path.join(tmp, "video.mp4")
    need_xfade = any(TRANSITIONS.get(c.get("transition", "cut")) for _, _, c in norm)
    if not need_xfade:
        lst = os.path.join(tmp, "list.txt")
        with open(lst, "w", encoding="utf-8") as f:
            for t, _, _ in norm:
                f.write("file '%s'\n" % t.replace("'", "'\\''"))
        run([ff, "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0",
             "-i", lst, "-c", "copy", video])
    else:
        ins, fc, acc, cur = [], [], 0.0, "[0:v]"
        for t, _, _ in norm:
            ins += ["-i", t]
        for i in range(1, len(norm)):
            c = norm[i][2]
            tr = c.get("transition", "cut")
            td = float(c.get("transition_dur", 0.3)) if TRANSITIONS.get(tr) else 0.0
            acc += norm[i - 1][1]
            lbl = "[x%d]" % i
            if td > 0:
                fc.append("%s[%d:v]xfade=transition=%s:duration=%.2f:offset=%.3f%s"
                          % (cur, i, TRANSITIONS[tr], td, max(acc - td, 0), lbl))
                acc -= td
            else:
                fc.append("%s[%d:v]concat=n=2:v=1:a=0%s" % (cur, i, lbl))
            cur = lbl
        fc.append("%snull[vo]" % cur)
        run([ff, "-hide_banner", "-loglevel", "error", "-y"] + ins +
            ["-filter_complex", ";".join(fc), "-map", "[vo]",
             "-c:v", "libx264", "-preset", "medium", "-crf", "19",
             "-pix_fmt", "yuv420p", video])

    # ---------- 音频混音 ----------
    audio_wav = None
    if audio:
        ins, filt, n = [], [], 0
        for a in audio:
            ins += ["-i", p(a["file"])]
            ms = int(float(a.get("start", 0)) * 1000)
            filt.append("[%d:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
                        "volume=%.3f,adelay=%d|%d[a%d]"
                        % (n, float(a.get("volume", 1.0)), ms, ms, n))
            n += 1
        mixin = "".join("[a%d]" % i for i in range(n))
        tail = "amix=inputs=%d:duration=longest:normalize=0" % n
        if total:
            tail += ",atrim=0:%.3f,apad=whole_dur=%.3f" % (float(total), float(total))
        filt.append(mixin + tail + ",loudnorm=I=%.1f:TP=-1.5:LRA=11[aout]" % lufs)
        audio_wav = os.path.join(tmp, "audio.wav")
        cmd = [ff, "-hide_banner", "-loglevel", "error", "-y"] + ins + \
              ["-filter_complex", ";".join(filt), "-map", "[aout]",
               "-ar", "48000", "-c:a", "pcm_s16le", audio_wav]
        run(cmd)

    # ---------- 字幕 ----------
    burn_srt = None
    srt_path = srt_only or tl.get("srt")
    if not subs and srt_path and os.path.exists(p(srt_path)):
        if has_filter(ff, "subtitles"):
            burn_srt = p(srt_path)
        else:
            print("[提示] 本机 ffmpeg 无 subtitles 滤镜，跳过 SRT 烧录；"
                  "请先跑 make_subs.py 生成字幕 PNG 写进 timeline.subtitles。")

    # ---------- 输出 ----------
    if burn_srt:
        cmd = [ff, "-hide_banner", "-loglevel", "error", "-y", "-i", video]
        if audio_wav:
            cmd += ["-i", audio_wav]
        cmd += ["-vf", "subtitles=%s" % burn_srt]
        if audio_wav:
            cmd += ["-map", "0:v", "-map", "1:a"]
    else:
        ins = ["-i", video]
        for s in subs:
            ins += ["-i", p(s["png"])]
        if audio_wav:
            ins += ["-i", audio_wav]
        fc, cur = [], "[0:v]"
        for i, s in enumerate(subs, 1):
            fc.append("%s[%d:v]overlay=0:0:enable='between(t,%.3f,%.3f)'[v%d]"
                      % (cur, i, float(s["start"]), float(s["end"]), i))
            cur = "[v%d]" % i
        fc.append("%snull[vo]" % cur)
        cmd = [ff, "-hide_banner", "-loglevel", "error", "-y"] + ins + \
              ["-filter_complex", ";".join(fc), "-map", "[vo]"]
        if audio_wav:
            cmd += ["-map", "%d:a" % (1 + len(subs))]
    cmd += ["-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k"]
    if total:
        cmd += ["-t", "%.3f" % float(total)]
    cmd += ["-shortest", out]
    run(cmd)
    if dry:
        print("# --dry：以上为将执行的命令，未生成任何文件")
        return
    print("完成:", out)


if __name__ == "__main__":
    main()
