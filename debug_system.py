import sounddevice as sd
import numpy as np
import sys

def debug_system():
    print("--- 1. Python & System Info ---")
    print(f"Python: {sys.version}")
    print(f"Platform: {sys.platform}")

    print("\n--- 2. Audio Devices ---")
    try:
        devices = sd.query_devices()
        print(devices)
        default_in = sd.default.device[0]
        print(f"\nDefault Input Device Index: {default_in}")
        print(f"Default Input Device Info: {sd.query_devices(default_in, 'input')}")
    except Exception as e:
        print(f"Error querying devices: {e}")

    print("\n--- 3. Attempting 1s Record (This may hang if no mic access) ---")
    try:
        # Record 1 second
        rec = sd.rec(int(1 * 16000), samplerate=16000, channels=1, dtype="float32")
        sd.wait()
        print("Recording finished.")
        print(f"Min: {np.min(rec):.4f}, Max: {np.max(rec):.4f}, Mean absolute: {np.mean(np.abs(rec)):.4f}")
    except Exception as e:
        print(f"Recording error: {e}")
        print("HINT: If this error is 'PortAudioError', it means Python cannot open your mic.")

if __name__ == "__main__":
    debug_system()
