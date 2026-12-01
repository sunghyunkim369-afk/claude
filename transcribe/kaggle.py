# ▶ 실행 — 붙여 둔 녹음(Input)을 전부 전사해서 Output의 '전사문' 폴더에 넣어요
# 아래 네 줄만 필요하면 바꾸세요.

# 모델: "large-v3" 가장 정확 · "large-v3-turbo" 2~3배 빠르고 약간 덜 정확
MODEL = "large-v3"
# 자주 나오는 이름·용어 (쉼표로 구분). 기본값은 관세·물류 강의용이에요. 다른 주제면 바꾸거나 ""로 비우세요
KEYWORDS = "보세화물, 적재화물목록, 하우스B/L, B/L, AEO, 포워더, 관세청장, 법규수행도, 과태료, 매니페스트, 현대글로비스, 산식, 가중치"
# 음질 보정: 작은 목소리 키우기, 웅웅거리는 저음 줄이기
CLEAN_AUDIO = True
# 문단 나누기: 이 초 이상 말이 끊기면 새 문단
PARAGRAPH_GAP = 2.0

INPUT_DIR = "/kaggle/input"
OUT_DIR = "/kaggle/working/전사문"
WORK_DIR = "/tmp/transcribe"  # 변환한 wav 같은 임시 파일. Output에 섞이지 않게 따로 둬요
CUDA12_DIR = "/tmp/cuda12"

# @@CORE@@


def done_bases():
    """이미 전사문이 있는 녹음 이름. 이번에 만든 것과, 예전 결과를 Input으로 붙여 둔 것 모두 봐요."""
    found = glob.glob(os.path.join(OUT_DIR, "*_전사.txt"))
    found += glob.glob(os.path.join(INPUT_DIR, "**", "*_전사.txt"), recursive=True)
    return {os.path.basename(p)[: -len("_전사.txt")] for p in found}


def input_audio():
    found, seen = [], set()
    for path in sorted(glob.glob(os.path.join(INPUT_DIR, "**", "*"), recursive=True)):
        base, ext = os.path.splitext(os.path.basename(path))
        if ext.lower() in AUDIO_EXTS and base not in seen:
            seen.add(base)
            found.append(path)
    return found


def main():
    os.makedirs(WORK_DIR, exist_ok=True)
    os.makedirs(OUT_DIR, exist_ok=True)
    gpu = has_gpu()
    if not gpu:
        print("⚠️ GPU가 꺼져 있어요. 오른쪽 Settings → Accelerator에서 'GPU T4 x2'를 고르고 다시 실행하면 10배 이상 빨라요.")
        print("   지금은 CPU로 해요 (1시간 녹음이면 1시간 넘게 걸릴 수 있어요).\n")

    audio = input_audio()
    if not audio:
        print("녹음이 없어요. 오른쪽 Input 칸의 '+ Add Input' → Upload로 녹음을 올린 뒤 다시 실행해 주세요.")
        return
    done = done_bases()
    todo = [p for p in audio if os.path.splitext(os.path.basename(p))[0] not in done]
    print(f"녹음 {len(audio)}개 중 전사할 것 {len(todo)}개:")
    for path in audio:
        mark = "건너뜀 (전사문 있음)" if path not in todo else "전사"
        print(f"  - {os.path.basename(path)}: {mark}")
    if not todo:
        return

    install_faster_whisper()
    if gpu:
        ensure_cuda12_libs()
    print(f"\n{MODEL} 모델 준비 중 (처음엔 3GB 내려받느라 1~2분)...")
    model, device = load_model(gpu)
    print(f"준비 완료 ({device})\n")

    words = split_keywords(KEYWORDS)
    for path in todo:
        name = os.path.basename(path)
        base = os.path.splitext(name)[0]
        wav = os.path.join(WORK_DIR, base + "_16k.wav")
        print(f"▶ {name}")
        try:
            prepare_audio(path, wav)
        except subprocess.CalledProcessError:
            print("  이 파일은 소리를 못 읽었어요. 녹음 파일이 맞는지 확인해 주세요.\n")
            continue
        raw, duration = transcribe(model, wav, words)
        os.remove(wav)
        rows = clean_segments(raw, words)
        txt_path, _, paras, marks = write_outputs(base, rows, duration, MODEL)
        print(f"  완료: {len(paras)}문단 · ⭐ 강조 {len(marks)}곳 → Output/전사문/{os.path.basename(txt_path)}\n")

    # 한 번에 내려받기 좋게 묶어 둬요
    zip_path = shutil.make_archive("/kaggle/working/전사문", "zip", OUT_DIR)
    print("✅ 끝. 오른쪽 Output 칸(/kaggle/working)에서 '전사문.zip'이나 '전사문' 폴더의 파일을 내려받으세요.")
    print(f"요약이 필요하면 이 페이지에 _전사.txt를 올리세요: {SUMMARY_PAGE}")
    try:
        from IPython.display import FileLink, display
        display(FileLink(os.path.relpath(zip_path, "/kaggle/working")))
    except Exception:
        pass


main()
