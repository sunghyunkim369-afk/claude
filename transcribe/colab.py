#@title ▶ 실행 — 녹음 파일 고르기 → 전사문 받기
#@markdown **모델**: `large-v3` 가장 정확 · `large-v3-turbo` 2~3배 빠르고 약간 덜 정확
MODEL = "large-v3"  #@param ["large-v3", "large-v3-turbo"]
#@markdown **자주 나오는 이름·용어** (쉼표로 구분). 기본값은 관세·물류 강의용이에요. 다른 주제면 바꾸거나 지우세요
KEYWORDS = "보세화물, 적재화물목록, 하우스B/L, B/L, AEO, 포워더, 관세청장, 법규수행도, 과태료, 매니페스트, 현대글로비스, 산식, 가중치"  #@param {type:"string"}
#@markdown **음질 보정**: 작은 목소리 키우기, 웅웅거리는 저음 줄이기
CLEAN_AUDIO = True  #@param {type:"boolean"}
#@markdown **문단 나누기**: 이 초 이상 말이 끊기면 새 문단
PARAGRAPH_GAP = 2.0  #@param {type:"number"}
#@markdown **구글 드라이브 쓰기**: 드라이브 `녹음함` 폴더의 새 녹음을 가져오고, 전사문은 `전사문` 폴더에 저장해요
SAVE_TO_DRIVE = True  #@param {type:"boolean"}

WORK_DIR = "/content/transcribe"
OUT_DIR = WORK_DIR
DRIVE_DIR = "/content/drive/MyDrive/전사문"
INBOX_DIR = "/content/drive/MyDrive/녹음함"
CUDA12_DIR = "/content/cuda12"

# @@CORE@@


def already_done(base, drive_dir):
    """전사문이 이미 있는 녹음. 런타임이 초기화돼 다시 올려도 드라이브에 있는 건 건너뛰어요."""
    folders = [WORK_DIR] + ([drive_dir] if drive_dir else [])
    return any(os.path.exists(os.path.join(d, f"{base}_전사.txt")) for d in folders)


def pending_audio(drive_dir):
    """아직 전사문이 없는 녹음: 드라이브 녹음함에 넣어 둔 것과, 앞서 올렸다가 중간에 멈춘 것."""
    folders = ([INBOX_DIR] if drive_dir else []) + ["/content", WORK_DIR]
    found, seen = [], set()
    for folder in folders:
        for path in sorted(glob.glob(os.path.join(folder, "*"))):
            base, ext = os.path.splitext(os.path.basename(path))
            if ext.lower() not in AUDIO_EXTS or base.endswith("_16k") or base in seen:
                continue
            seen.add(base)
            if not already_done(base, drive_dir):
                found.append(path)
    return found


def mount_drive():
    from google.colab import drive
    print("구글 드라이브 연결: 뜨는 창에서 계정을 고르고 '허용'을 눌러 주세요.")
    try:
        drive.mount("/content/drive")
        os.makedirs(DRIVE_DIR, exist_ok=True)
        os.makedirs(INBOX_DIR, exist_ok=True)
        return DRIVE_DIR
    except Exception as e:
        print(f"드라이브에 연결하지 못했어요 ({e}). 내려받기로만 저장할게요.\n")
        return None


def main():
    from google.colab import files

    os.makedirs(WORK_DIR, exist_ok=True)
    gpu = has_gpu()
    if not gpu:
        print("⚠️ GPU가 꺼져 있어요. 위 메뉴 [런타임 → 런타임 유형 변경 → T4 GPU]를 고르고 다시 ▶ 누르면 10배 이상 빨라요.")
        print("   지금은 CPU로 해요 (1시간 녹음이면 1시간 넘게 걸릴 수 있어요).\n")

    drive_dir = mount_drive() if SAVE_TO_DRIVE else None

    install_faster_whisper()

    audio = pending_audio(drive_dir)
    if audio:
        print(f"전사할 녹음 {len(audio)}개를 찾았어요:")
        for path in audio:
            where = "드라이브 녹음함" if path.startswith(INBOX_DIR) else "지난번에 올린 것"
            print(f"  - {os.path.basename(path)} ({where})")
    else:
        if drive_dir:
            print("드라이브 '녹음함' 폴더에 새 녹음이 없어요. 여기서 바로 골라도 돼요.")
        print("녹음 파일을 골라 주세요 (m4a·mp3·wav·mp4 등, 여러 개 가능)")
        audio = [os.path.abspath(name) for name in files.upload()]
        if not audio:
            print("고른 파일이 없어요. 다시 ▶ 눌러 주세요.")
            return
        done = [p for p in audio if already_done(os.path.splitext(os.path.basename(p))[0], drive_dir)]
        for path in done:
            print(f"  건너뜀: {os.path.basename(path)} (드라이브 '전사문' 폴더에 전사문이 이미 있어요)")
        audio = [p for p in audio if p not in done]
        if not audio:
            print("올린 녹음은 모두 전사가 끝나 있어요.")
            return

    if gpu:
        ensure_cuda12_libs()
    print(f"\n{MODEL} 모델 준비 중 (처음엔 3GB 내려받느라 1~2분)...")
    model, device = load_model(gpu)
    print(f"준비 완료 ({device})\n")

    for path in audio:
        name = os.path.basename(path)
        base = os.path.splitext(name)[0]
        if path.startswith(INBOX_DIR):
            src = path  # 녹음함의 원본은 옮기지 않고 그 자리에서 읽어요
        else:
            src = os.path.join(WORK_DIR, name)
            if path != src:
                os.replace(path, src)
        wav = os.path.join(WORK_DIR, base + "_16k.wav")
        print(f"▶ {name}")
        try:
            prepare_audio(src, wav)
        except subprocess.CalledProcessError:
            print("  이 파일은 소리를 못 읽었어요. 녹음 파일이 맞는지 확인해 주세요.\n")
            continue
        words = split_keywords(KEYWORDS)
        raw, duration = transcribe(model, wav, words)
        rows = clean_segments(raw, words)
        txt_path, srt_path, paras, marks = write_outputs(base, rows, duration, MODEL)
        print(f"  완료: {len(paras)}문단 · 걸러낸 헛소리/반복 {len(raw) - len(rows)}줄 · ⭐ 강조 {len(marks)}곳\n")
        if marks:
            print("⭐ 중요하다고 말한 부분")
            for start, text in marks:
                print(f"  [{fmt_time(start, hours=duration >= 3600)}] {text}")
        print("─" * 40)
        for p in paras:
            star = "⭐ " if EMPHASIS_RE.search(p["text"]) else ""
            print(f"{star}[{fmt_time(p['start'], hours=duration >= 3600)}] {p['text']}\n")
        print("─" * 40)
        if drive_dir:
            for path in (txt_path, srt_path):
                shutil.copy(path, drive_dir)
            print(f"  드라이브 저장: 내 드라이브/전사문/{os.path.basename(txt_path)}")
        try:
            files.download(txt_path)
            files.download(srt_path)
        except Exception:
            print("  내려받기 창을 못 띄웠어요. 위 글을 복사하거나 드라이브에서 열어 주세요.")

    print("\n✅ 끝. 전사문(_전사.txt)을 내려받았어요." + (" 구글 드라이브 '전사문' 폴더에도 있어요." if drive_dir else ""))
    print(f"요약이 필요하면 이 페이지에 전사문 파일을 올리세요: {SUMMARY_PAGE}")


main()
