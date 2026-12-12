import sounddevice as sd
import numpy as np

def test_all_mics():
    print("Speak out loud into your microphone while this runs...\n")
    devices = sd.query_devices()

    for i, dev in enumerate(devices):
        if dev['max_input_channels'] > 0:
            print(f"Testing Device [{i}]: {dev['name']} ({dev['hostapi']}) ...", end=" ", flush=True)
            try:
                # Try recording 1 second at device's default sample rate or 16kHz
                sr = int(dev['default_samplerate'])
                rec = sd.rec(int(1 * sr), samplerate=sr, channels=1, device=i, dtype="float32")
                sd.wait()
                mean_vol = np.mean(np.abs(rec))
                max_vol = np.max(np.abs(rec))

                if max_vol > 0.001:
                    print(f"✅ WORKING! (Max Vol: {max_vol:.4f})")
                else:
                    print(f"❌ SILENT (Max Vol: {max_vol:.4f})")
            except Exception as e:
                print(f"⚠️ Error: {e}")

if __name__ == "__main__":
    test_all_mics()
