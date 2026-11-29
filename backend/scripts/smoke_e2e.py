"""端到端冒烟测试：生成测试视频 → 上传 → worker 解析 → 笔记/知识点/联动验证。

前置：API 服务与 worker 已启动；FFmpeg 可用；本地 Qwen（Ollama）已就绪。
用法：python scripts/smoke_e2e.py [--no-generate]（--no-generate 复用上次生成的样例）
"""

import argparse
import json
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

BASE = "http://127.0.0.1:8000/api"
SAMPLE = Path(__file__).resolve().parent / "sample.mp4"


def ffmpeg_bin() -> str:
    """优先 PATH，其次 imageio-ffmpeg 自带二进制。"""
    which = shutil.which("ffmpeg")
    if which:
        return which
    import imageio_ffmpeg

    return imageio_ffmpeg.get_ffmpeg_exe()


def http_json(method: str, path: str, payload: dict | None = None, timeout: int = 60):
    req = urllib.request.Request(
        BASE + path,
        method=method,
        headers={"Content-Type": "application/json"},
        data=json.dumps(payload).encode() if payload is not None else None,
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode())


def generate_sample() -> None:
    """Windows SAPI 合成英文语音 + testsrc 视频合成样例（whisper 可识别）。"""
    root = SAMPLE.parent
    speech_wav = root / "speech.wav"
    ps_script = (
        "Add-Type -AssemblyName System.Speech;"
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer;"
        "$s.SetOutputToWaveFile('" + str(speech_wav).replace("\\", "/") + "');"
        "$s.Rate = 0;"
        "$s.Speak('Today we talk about knowledge management. "
        "First, capture ideas immediately when they appear. "
        "Second, organize notes into a personal knowledge base with tags. "
        "Third, review your notes regularly to build long term memory. "
        "Finally, turn insights into concrete action items.');"
        "$s.Dispose()"
    )
    subprocess.run(["powershell", "-NoProfile", "-Command", ps_script], check=True, timeout=120)

    # 6s 起的视频流 + 语音合成视频（音频驱动时长）
    subprocess.run(
        [
            ffmpeg_bin(), "-y",
            "-f", "lavfi", "-i", "testsrc=size=320x240:rate=15",
            "-i", str(speech_wav),
            "-c:v", "libx264", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-shortest",
            str(SAMPLE),
        ],
        check=True, timeout=300,
    )
    print(f"[OK] 样例视频已生成：{SAMPLE}（{SAMPLE.stat().st_size // 1024} KB）")


def wait_job(job_id: str, timeout_min: int = 15) -> dict:
    deadline = time.time() + timeout_min * 60
    last = None
    while time.time() < deadline:
        detail = http_json("GET", f"/parse/jobs/{job_id}")
        if detail["status"] != last:
            last = detail["status"]
            print(f"    状态 → {last}")
        if detail["status"] == "COMPLETED":
            return detail
        if detail["status"] == "FAILED":
            raise SystemExit(f"[FAIL] 解析失败：{detail.get('error_msg')}")
        time.sleep(3)
    raise SystemExit("[FAIL] 等待超时")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-generate", action="store_true")
    args = parser.parse_args()

    assert http_json("GET", "/health")["ok"], "API 健康检查失败"
    print("[OK] API 健康检查")

    if not args.no_generate or not SAMPLE.exists():
        generate_sample()

    # multipart 上传
    boundary = "----gmSmokeBoundary"
    body = (
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"sample.mp4\"\r\n"
        "Content-Type: video/mp4\r\n\r\n"
    ).encode() + SAMPLE.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(
        BASE + "/parse/upload",
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        job = json.loads(resp.read().decode())
    print(f"[OK] 已上传，任务 ID：{job['id']}")

    detail = wait_job(job["id"])
    assert detail["summary"], "摘要为空"
    assert len(detail["knowledge_points"]) >= 1, "知识点为空"
    assert len(detail["actions"]) >= 1, "行动点为空"
    assert detail["tags"], "标签为空"
    print(f"[OK] 解析完成：摘要 {len(detail['summary'])} 字 | 知识点 {len(detail['knowledge_points'])} | 行动点 {len(detail['actions'])} | 标签 {detail['tags']}")

    # 行动点 → 待办联动
    todo = http_json("POST", f"/parse/jobs/{job['id']}/actions/0/to-todo", {"priority": "medium"})
    assert todo["source"] == "parse"
    print(f"[OK] 行动点已转待办：{todo['title']}")

    # 笔记已入库且可检索
    note_id = detail["note_id"]
    note = http_json("GET", f"/notes/{note_id}")
    assert note["title"], "笔记标题为空"
    search = http_json("GET", "/notes?q=knowledge")
    assert any(h["note"]["id"] == note_id for h in search), "全文检索未命中笔记"
    print(f"[OK] 笔记已入库（{note['status']}），全文检索命中")

    print("\n=== 端到端冒烟测试通过 ===")


if __name__ == "__main__":
    sys.exit(main())
