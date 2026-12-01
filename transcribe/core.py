# ── 공통: 전사·정리 (Colab·Kaggle 노트북이 같이 써요. 고친 뒤 build_notebook.py 실행) ──
import ctypes
import datetime
import glob
import os
import re
import shutil
import subprocess
import sys
import time

SUMMARY_PAGE = "https://claude.ai/artifact/KWUbqdVfGP4Mwnnz7ryzgG"
AUDIO_EXTS = {".m4a", ".mp3", ".wav", ".mp4", ".aac", ".flac", ".ogg", ".opus", ".qta", ".caf", ".mov", ".webm", ".amr", ".3gp"}

# 유튜브 자막에서 배운 Whisper 단골 헛소리. 녹음에 없는데 조용한 구간에서 튀어나와요.
HALLUCINATIONS = [
    r"시청\s*(해|하여)?\s*주셔서\s*감사",
    r"구독\s*(과|,)?\s*좋아요",
    r"좋아요\s*(와|,)?\s*구독",
    r"알림\s*설정",
    r"다음\s*(영상|시간)에서\s*(만나요|뵙겠습니다)",
    r"끝까지\s*시청",
    r"자막\s*(제공|제작|by)",
    r"(MBC|KBS|SBS|YTN)\s*뉴스\s*\S+입니다",
    r"한글\s*자막",
]
HALLUCINATION_RE = re.compile("|".join(HALLUCINATIONS), re.IGNORECASE)
LOOP_RE = re.compile(r"(\S.{0,19}?)(?:\s*\1){3,}")
# 말하는 사람이 강조할 때 쓰는 말. 이 말이 든 줄에 ⭐를 붙여요.
EMPHASIS_RE = re.compile(
    r"중요(?:합니다|해요|하다|한|하고|하죠|하거든)|핵심|치명적이|심각(?:합니다|해요|하다|한)|중대(?:한|하다|합니다)"
    r"|반드시|꼭\s|시험에\s*(?:나|잘)|기억하세요|기억해|명심|주의(?:하세요|해야|하셔야|할)|조심|잊지\s*마|강조"
)


def fmt_time(sec, srt=False, hours=False):
    sec = max(0.0, sec)
    h, rem = divmod(int(sec), 3600)
    m, s = divmod(rem, 60)
    if srt:
        ms = int(round((sec - int(sec)) * 1000))
        if ms == 1000:
            ms = 999
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
    return f"{h}:{m:02d}:{s:02d}" if h or hours else f"{m:02d}:{s:02d}"


def split_keywords(keywords):
    return [w.strip() for w in re.split(r"[,，\n]", keywords) if w.strip()]


def clean_segments(segments, words=()):
    """Whisper 헛소리·반복을 걸러 (start, end, text) 목록으로 돌려줘요."""
    out = []
    for seg in segments:
        text = LOOP_RE.sub(r"\1", seg.text.strip())
        if not text:
            continue
        if len(text) < 40 and HALLUCINATION_RE.search(text):
            continue
        # 힌트 단어를 그대로 읊은 줄 (조용한 구간에서 힌트 목록이 튀어나옴)
        hits = [w for w in words if w in text]
        if len(hits) >= 3 and len(text) < 2 * sum(len(w) for w in hits):
            continue
        if out and len(text) >= 6 and text == out[-1][2]:
            continue
        out.append((seg.start, seg.end, text))
    return out


def to_paragraphs(rows, gap):
    paras = []
    for start, end, text in rows:
        if paras:
            last = paras[-1]
            long_enough = len(last["text"]) > 400 and last["text"][-1:] in ".?!"
            if start - last["end"] < gap and not long_enough:
                last["text"] += " " + text
                last["end"] = end
                continue
        paras.append({"start": start, "end": end, "text": text})
    return paras


def emphasized(rows):
    """강조하는 말이 든 줄을 (시작 시각, 문장) 목록으로 돌려줘요."""
    return [(start, text) for start, _, text in rows if EMPHASIS_RE.search(text)]


def write_outputs(base, rows, duration, model_name):
    paras = to_paragraphs(rows, PARAGRAPH_GAP)
    marks = emphasized(rows)
    long = duration >= 3600
    txt_path = os.path.join(OUT_DIR, f"{base}_전사.txt")
    srt_path = os.path.join(OUT_DIR, f"{base}_자막.srt")
    today = datetime.date.today().isoformat()
    with open(txt_path, "w", encoding="utf-8") as f:
        f.write(f"파일: {base}\n길이: {fmt_time(duration)}\n모델: {model_name} · {today}\n\n")
        if marks:
            f.write(f"⭐ 중요하다고 말한 부분 ({len(marks)}곳, '중요·치명적·반드시·시험에' 같은 말로 자동으로 찾았어요)\n")
            for start, text in marks:
                f.write(f"  [{fmt_time(start, hours=long)}] {text}\n")
            f.write("\n" + "─" * 30 + "\n\n")
        for p in paras:
            star = "⭐ " if EMPHASIS_RE.search(p["text"]) else ""
            f.write(f"{star}[{fmt_time(p['start'], hours=long)}] {p['text']}\n\n")
    with open(srt_path, "w", encoding="utf-8") as f:
        for i, (start, end, text) in enumerate(rows, 1):
            f.write(f"{i}\n{fmt_time(start, True)} --> {fmt_time(end, True)}\n{text}\n\n")
    return txt_path, srt_path, paras, marks


def has_gpu():
    try:
        r = subprocess.run(["nvidia-smi", "-L"], capture_output=True, text=True)
    except FileNotFoundError:
        return False
    return r.returncode == 0 and "GPU" in r.stdout


def ensure_cuda12_libs():
    """faster-whisper(CTranslate2)는 CUDA 12용 cuBLAS·cuDNN을 찾아요.
    Colab이 CUDA 13으로 바뀌어 없으면 따로 깔고, 같은 이름으로 먼저 올려 둬서 그걸 쓰게 해요."""
    try:
        ctypes.CDLL("libcublas.so.12")
        ctypes.CDLL("libcudnn_ops.so.9")
        return
    except OSError:
        pass
    libs = sorted(glob.glob(os.path.join(CUDA12_DIR, "nvidia", "*", "lib", "*.so*")))
    if not any(os.path.basename(p) == "libcublas.so.12" for p in libs):
        print("GPU용 라이브러리(CUDA 12) 설치 중 (처음 한 번, 1~2분)...")
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--target", CUDA12_DIR,
                        "nvidia-cublas-cu12", "nvidia-cudnn-cu12"], check=True)
        libs = sorted(glob.glob(os.path.join(CUDA12_DIR, "nvidia", "*", "lib", "*.so*")))
    # 서로 기대는 라이브러리가 있어서, 더 올라가지 않을 때까지 몇 번 돌려요.
    pending = [p for p in libs if "nvblas" not in p]
    for _ in range(5):
        left = []
        for so in pending:
            try:
                ctypes.CDLL(so, mode=ctypes.RTLD_GLOBAL)
            except OSError:
                left.append(so)
        if len(left) == len(pending):
            break
        pending = left


def install_faster_whisper():
    try:
        import faster_whisper  # noqa: F401
    except ImportError:
        print("프로그램 설치 중 (처음 한 번, 1분쯤)...")
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "faster-whisper"], check=True)


def ffmpeg_bin():
    path = shutil.which("ffmpeg")
    if path:
        return path
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "imageio-ffmpeg"], check=True)
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def prepare_audio(src, dst):
    cmd = [ffmpeg_bin(), "-y", "-loglevel", "error", "-i", src, "-vn", "-ac", "1", "-ar", "16000"]
    if CLEAN_AUDIO:
        cmd += ["-af", "highpass=f=70,dynaudnorm=f=250:g=15:m=10"]
    subprocess.run(cmd + [dst], check=True)


def read_wav(path):
    # faster-whisper의 파일 읽기(PyAV)가 최신 PyAV와 안 맞아서, 16kHz wav를 직접 읽어 넘겨요.
    import wave
    import numpy as np
    with wave.open(path, "rb") as w:
        pcm = w.readframes(w.getnframes())
    return np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0


def load_model(gpu):
    import numpy as np
    from faster_whisper import WhisperModel
    if gpu:
        # float16이 안 되는 옛 GPU(P100 등)도 있어서 float32로 한 번 더 시도해요.
        for compute_type in ("float16", "float32"):
            try:
                model = WhisperModel(MODEL, device="cuda", compute_type=compute_type)
                # 라이브러리 문제는 모델을 띄울 때가 아니라 처음 계산할 때 터져서, 1초짜리 무음으로 미리 시험해요.
                segments, _ = model.transcribe(np.zeros(16000, dtype=np.float32), language="ko", vad_filter=False)
                list(segments)
                return model, "GPU"
            except Exception as e:
                error = e
        print(f"⚠️ GPU를 쓰지 못해 CPU로 바꿔요 (아주 느려요): {error}")
    return WhisperModel(MODEL, device="cpu", compute_type="int8"), "CPU"


def transcribe(model, wav, words):
    # initial_prompt는 쓰지 않아요: 힌트를 넣은 안내 문장을 녹음 첫머리에 그대로 적어 버리는 일이 있었어요.
    segments, info = model.transcribe(
        read_wav(wav),
        language="ko",
        beam_size=5,
        vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 500, "speech_pad_ms": 300},
        condition_on_previous_text=False,
        hotwords=", ".join(words) or None,
    )
    raw, next_mark, started = [], 0.05, time.time()
    for seg in segments:
        raw.append(seg)
        done = seg.end / info.duration if info.duration else 1
        if done >= next_mark:
            print(f"  {done:4.0%}  {fmt_time(seg.end)} / {fmt_time(info.duration)}  ({time.time() - started:.0f}초 걸림)")
            next_mark = done + 0.05
    return raw, info.duration
