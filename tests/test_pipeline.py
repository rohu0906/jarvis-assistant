"""
Continuous streaming integration test for wake-word detection pipeline.
Uses a zero-gap audio input stream matching production architecture.
"""

import queue
import time

import sounddevice as sd

from jarvis.wake_word.wake_word import WakeWordDetector


def run_test():
    print("Initializing wake-word detector...")
    detector = WakeWordDetector(threshold=0.35)

    q = queue.Queue()

    def callback(indata, frames, time_info, status):
        """Called by sounddevice for every incoming audio block."""
        if status:
            print(status, flush=True)
        # Convert multi-channel (stereo) audio to mono by averaging channels
        mono_chunk = indata.mean(axis=1) if indata.ndim > 1 else indata.flatten()
        q.put(mono_chunk.copy())

    print("\nListening continuously on Device 4 for 15 seconds...")
    print(">>> SPEAK NOW: Say 'Hey Jarvis' clearly into your microphone! <<<\n")

    # Request 2 channels to match Device 4's hardware configuration
    try:
        stream = sd.InputStream(
            device=4,
            samplerate=16000,
            channels=2,
            callback=callback,
            blocksize=1280,
        )
    except Exception as e:
        print(f"Failed to open input stream on Device 4 ({e}). Falling back to default device.")
        stream = sd.InputStream(
            device=None,
            samplerate=16000,
            channels=1,
            callback=callback,
            blocksize=1280,
        )

    start_time = time.time()
    with stream:
        while time.time() - start_time < 15:
            try:
                # Grab the latest 80ms audio block from the queue
                chunk = q.get(timeout=1.0)

                preds = detector.predict(chunk)

                for name, score in preds.items():
                    if "jarvis" in name.lower():
                        if score > 0.01:
                            print(f"{name}: {score:.4f}")

                        if score >= detector.threshold:
                            print(
                                f"\nSUCCESS: Detected 'Hey Jarvis' wake word with score {score:.4f}!"
                            )
                            return True
            except queue.Empty:
                continue

    print("\n\nTest finished. Did not detect 'Hey Jarvis'.")
    return False


if __name__ == "__main__":
    run_test()
