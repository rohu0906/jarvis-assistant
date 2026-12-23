#!/usr/bin/env python3
"""
Milestone 1 round-trip smoke test:
    wake-word -> record -> STT -> static response -> TTS play

This is the M1 exit criterion from 06_Implementation_Plan.md §7:
"Full voice round-trip works: wake-word -> STT -> static response text
-> TTS -> audio output."

It drives the real pipeline modules so that passing it proves every
milestone-1 piece is wired together:

    1. Wake-word: openwakeword detector fires on "Hey Jarvis"
                  (proven pattern from tests/test_pipeline.py).
    2. Record:    sounddevice records the spoken command.
    3. STT:       STTEngine (faster-whisper, Vosk fallback) transcribes.
    4. Response:  a static string (or an echo of the transcript).
    5. TTS:       PiperTTSEngine speaks the response aloud.

Fully offline: no network calls at runtime (no torch.hub / Silero fetch —
that's the production AudioCapture path; this demo records with raw
sounddevice so it runs with no internet).

Usage:
    python scripts/round_trip_demo.py
    python scripts/round_trip_demo.py --skip-wake --echo
    python scripts/round_trip_demo.py --device 4 --record-seconds 4
"""

from __future__ import annotations

import argparse
import queue
import sys
import tempfile
import time
import wave
from pathlib import Path

# Make the jarvis package importable when run as a standalone script
# (same sys.path convention as tests/unit/*.py).
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import numpy as np
import sounddevice as sd

from jarvis.stt.stt_engine import STTEngine
from jarvis.tts.piper_engine import PiperTTSEngine
from jarvis.wake_word.wake_word import WakeWordDetector

SAMPLE_RATE = 16000
BLOCK_SIZE = 1280  # 80 ms at 16 kHz — openwakeword's native frame size


def _banner(step: int, total: int, text: str) -> None:
    print(f"\n=== [{step}/{total}] {text} ===", flush=True)


def wait_for_wake(
    detector: WakeWordDetector,
    device: int | None,
    timeout_s: float,
) -> bool:
    """Listen on the mic until the wake word fires or *timeout_s* elapses.

    Reuses the proven InputStream + callback + queue pattern from
    tests/test_pipeline.py, but on a mono stream.

    Returns:
        True if the wake word was detected, False on timeout.
    """
    q: queue.Queue[np.ndarray] = queue.Queue()
    detected = {"value": False}

    def callback(indata, frames, time_info, status):
        if status:
            print(f"  (audio status: {status})", flush=True)
        # Mono if the stream is mono; average stereo -> mono otherwise.
        mono = indata.mean(axis=1) if indata.ndim > 1 else indata.flatten()
        q.put(mono.copy())

    print("  Listening for 'Hey Jarvis'... speak now.")
    stream = sd.InputStream(
        device=device,
        samplerate=SAMPLE_RATE,
        channels=1,
        callback=callback,
        blocksize=BLOCK_SIZE,
    )
    start = time.time()
    with stream:
        while time.time() - start < timeout_s:
            try:
                chunk = q.get(timeout=1.0)
            except queue.Empty:
                continue

            scores = detector.predict(chunk)
            for name, score in scores.items():
                if "jarvis" in name.lower():
                    if score >= detector.threshold:
                        print(f"  Detected '{name}' (score {score:.4f}).")
                        detected["value"] = True
                        return True
                    if score > 0.01:
                        print(f"  '{name}' rising: {score:.4f}", flush=True)
    print("  No wake word detected before timeout.")
    return False


def _apply_vad(audio: np.ndarray, threshold: float, frame_size: int = 512) -> np.ndarray:
    """Trim *audio* to the span that contains speech (no frame deletion).

    Keeps everything from the first loud frame to the last loud frame so
    word/phoneme continuity survives. Deleting individual frames instead
    corrupts audio ("decrease the volume" -> "degrees volume").
    """
    if len(audio) == 0:
        return audio
    n_frames = len(audio) // frame_size
    if n_frames == 0:
        return audio
    frames = audio[:n_frames * frame_size].reshape(n_frames, frame_size)
    rms = np.sqrt(np.mean(frames**2, axis=1))
    loud = np.flatnonzero(rms > threshold)
    if len(loud) == 0:
        return audio
    start, end = int(loud[0] * frame_size), int(loud[-1] * frame_size + frame_size)
    return audio[start:end]


def record_command(device: int | None, seconds: float, wav_path: Path, vad_threshold: float = 0.0) -> Path:
    """Record *seconds* of mono 16 kHz audio and write a 16-bit WAV.

    If *vad_threshold* > 0, applies simple energy-based VAD to filter
    silence before writing (reduces hallucinations on tiny model).

    Returns:
        The path to the written WAV file.
    """
    print(f"  Now say your command ({seconds:.0f}s recording)...")
    time.sleep(0.5)
    frames = int(seconds * SAMPLE_RATE)
    try:
        recording = sd.rec(
            frames,
            samplerate=SAMPLE_RATE,
            channels=1,
            device=device,
            dtype="float32",
        )
        sd.wait()
    except Exception as exc:  # pragma: no cover - device fallback
        print(f"  (device {device} failed: {exc}; using default)")
        recording = sd.rec(frames, samplerate=SAMPLE_RATE, channels=1, device=None, dtype="float32")
        sd.wait()

    audio = np.clip(recording.flatten(), -1.0, 1.0)
    if vad_threshold > 0:
        audio = _apply_vad(audio, vad_threshold)
    pcm16 = (audio * 32767.0).astype(np.int16)
    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(pcm16.tobytes())
    return wav_path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Jarvis M1 voice round-trip smoke test.")
    parser.add_argument(
        "--skip-wake",
        action="store_true",
        help="Skip the wake-word step (record -> STT -> TTS only).",
    )
    parser.add_argument(
        "--device",
        type=int,
        default=None,
        help="sounddevice input device index (default: system default).",
    )
    parser.add_argument(
        "--wake-timeout",
        type=float,
        default=15.0,
        help="Seconds to listen for the wake word (default: 15).",
    )
    parser.add_argument(
        "--wake-threshold",
        type=float,
        default=0.35,
        help="Score the wake word must reach to fire (default: 0.35). "
        "Lower it (e.g. 0.25) if 'Hey Jarvis' is clearly heard but does not trigger.",
    )
    parser.add_argument(
        "--record-seconds",
        type=float,
        default=3.0,
        help="How long to record the command after the wake word (default: 3).",
    )
    parser.add_argument(
        "--model",
        default="base",
        help="faster-whisper model size for STT (default: base; tiny hallucinates on short/noisy clips).",
    )
    parser.add_argument(
        "--vad-threshold",
        type=float,
        default=0.0,
        help="Optional coarse energy pre-trim for the demo recording (default: off). "
        "The STT engine already trims silence with Silero VAD, so leave this off "
        "unless you need to trim a very long recording before writing the WAV.",
    )
    parser.add_argument(
        "--piper",
        default=str(Path.home() / ".jarvis" / "models" / "en_US-lessac-medium.onnx"),
        help="Path to the Piper voice .onnx model.",
    )
    parser.add_argument(
        "--echo",
        action="store_true",
        help="Speak 'You said: <transcript>' instead of a fixed response.",
    )
    parser.add_argument(
        "--execute",
        action="store_true",
        help="M2 exit-criteria mode: feed the transcript through the real "
        "intent parser + execution engine and speak the result "
        "(instead of a static response).",
    )
    parser.add_argument(
        "--repeat",
        action="store_true",
        help="With --execute: keep listening for more commands until "
        "you say 'stop' or Ctrl+C.",
    )
    parser.add_argument(
        "--fixed",
        default="Jarvis is online. The voice pipeline round-trip is complete.",
        help="Static response text to speak when --echo is not set.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    total = 4 if args.skip_wake else 5

    print("Loading wake-word detector...")
    detector = WakeWordDetector(threshold=args.wake_threshold)

    step = 1
    if not args.skip_wake:
        _banner(step, total, "WAKE-WORD: detect 'Hey Jarvis'")
        fired = wait_for_wake(detector, args.device, args.wake_timeout)
        if not fired:
            print("\nRound-trip stopped: wake word did not fire.")
            print("(Re-run with --skip-wake to test record->STT->TTS alone.)")
            return 1
        step += 1

    _banner(step, total, f"RECORD command ({args.record_seconds:.0f}s)")
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        wav_path = Path(tmp.name)
    record_command(args.device, args.record_seconds, wav_path, vad_threshold=args.vad_threshold)
    step += 1

    _banner(step, total, f"STT (faster-whisper {args.model})")
    stt = STTEngine(model_size=args.model, use_fallback=False)
    # Frozen s5.1 seam: bytes in -> TranscriptResult out.
    result = stt.transcribe_file(wav_path)
    transcript = result.text
    print(
        f"  Transcript: {transcript!r} "
        f"(confidence {result.confidence:.2f}, lang {result.language}, "
        f"{result.duration_ms} ms)"
    )
    wav_path.unlink(missing_ok=True)
    step += 1

    _banner(step, total, "STATIC RESPONSE")
    if args.echo:
        response = f"You said: {transcript}." if transcript.strip() else args.fixed
    else:
        response = args.fixed
    print(f"  Will speak: {response!r}")
    step += 1

    _banner(step, total, "TTS (Piper)")
    tts = PiperTTSEngine(args.piper)
    tts.speak(response)
    print("  Spoken. Round-trip complete.")

    print(
        f"\nALL {total} STEPS PASSED — "
        "Milestone 1 exit criteria (wake->STT->response->TTS) verified."
    )
    return 0


def main_execute() -> int:
    """M2 exit-criteria mode: wake -> record -> STT -> parser -> executor -> TTS.

    Instead of a static response, the transcript is fed through the real
    HybridIntentParser + DefaultCommandExecutor (real security gate, real
    app-launch / volume / file-search handlers) and the spoken response is
    the executor's result text. With --repeat, loops until 'stop' is
    transcribed or Ctrl+C.
    """
    args = parse_args()
    import sqlite3

    from jarvis.db.schema import SCHEMA_SQL
    from jarvis.execution.default_executor import DefaultCommandExecutor
    from jarvis.execution.security_adapter import make_security_check
    from jarvis.parser.intent_parser import HybridIntentParser
    from jarvis.security.security_manager import SecurityManager

    print("Loading wake-word detector...")
    detector = WakeWordDetector(threshold=args.wake_threshold)

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA_SQL)
    security = SecurityManager(conn)
    executor = DefaultCommandExecutor(
        security_check=make_security_check(security), record=False
    )
    parser = HybridIntentParser()
    tts = PiperTTSEngine(args.piper)
    stt = STTEngine(model_size=args.model, use_fallback=False)

    round_no = 0
    try:
        while True:
            round_no += 1
            print(f"\n--- Round {round_no} ---")

            if not args.skip_wake:
                fired = wait_for_wake(detector, args.device, args.wake_timeout)
                if not fired:
                    print("  No wake word heard; stopping.")
                    break

            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                wav_path = Path(tmp.name)
            record_command(args.device, args.record_seconds, wav_path, vad_threshold=args.vad_threshold)

            result = stt.transcribe_file(wav_path)
            transcript = result.text
            print(f"  Transcript: {transcript!r}")
            wav_path.unlink(missing_ok=True)

            if not transcript.strip():
                print("  No command heard; trying again.")
                if not args.repeat:
                    break
                continue

            # strip trailing punctuation so "stop!" / "stop." / "stop?" all work
            clean = transcript.strip().lower().rstrip("!?.")
            if clean in ("stop", "quit", "exit"):
                print(f"  '{clean}' heard; done.")
                break

            intent = parser.parse(transcript)
            exec_result = executor.execute(intent)
            print(
                f"  Parsed:  {intent.intent.value} {intent.entities} "
                f"(src={intent.source}, conf={intent.confidence})"
            )
            print(f"  Result:  ok={exec_result.success} :: {exec_result.response_text}")
            if exec_result.detail:
                print(f"  Detail:  {exec_result.detail}")
            tts.speak(exec_result.response_text)
            print("  Spoken.")

            if not args.repeat:
                break

            # Give TTS audio to finish (and fade from the mic) before the next
            # round, and clear accumulated detector state, so the response
            # itself can't fire a false wake word.
            time.sleep(1.5)
            detector.reset()
    except KeyboardInterrupt:
        print("\nInterrupted; done.")
    print(f"\nM2 exit-criteria check complete ({round_no} round(s)).")
    return 0


if __name__ == "__main__":
    sys.exit(main_execute() if "--execute" in sys.argv else main())
