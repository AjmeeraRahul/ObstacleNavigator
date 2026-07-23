# ObstacleNavigator

A real-time obstacle detection and voice-guided navigation system for visually impaired users. It uses a live camera feed to detect nearby objects, estimates how far away they are, and gives spoken directions plus spatial audio cues to help the user avoid them.

## How it works

1. **Detection** — Each camera frame is passed through a YOLOv8 model (`ultralytics`) to detect objects (people, vehicles, furniture, etc.) with confidence and size filtering to remove noise.
2. **Distance estimation** — For every detected object, distance is estimated using the similar-triangles principle (`distance = (real-world height × focal length) / pixel height`), with per-class real-world height assumptions (e.g. person ≈ 1.7m, car ≈ 1.5m).
3. **Threat zone classification** — Each object is classified as **SAFE** (>3m), **CAUTION** (1.5–3m), or **DANGER** (<1.5m), and located as LEFT / CENTER / RIGHT based on its position in the frame.
4. **Navigation commands** — The closest CAUTION/DANGER object is prioritized, and a direction (STOP / LEFT / RIGHT / CAUTION) is generated along with a spoken instruction (e.g. *"Danger! person 1.2 meters ahead! Move right!"*).
5. **Audio-visual feedback** — Instructions are delivered via text-to-speech (Windows SAPI, with `pyttsx3` and OS-level TTS as fallbacks) and accompanied by directional stereo audio cues (louder in the left/right channel depending on obstacle position). A live overlay also draws color-coded bounding boxes (green/yellow/red) with distance and confidence on screen.

## Tech stack

- **Computer vision:** YOLOv8 (`ultralytics`), OpenCV
- **Audio:** `pygame` for spatial stereo cues, `pyttsx3` / Windows SAPI / OS-level TTS for speech
- **Core logic:** Python (dataclasses for detections and navigation commands, threading for non-blocking speech)

## Running it

```bash
pip install -r requirements.txt
python src/main.py
```

Requires a connected webcam. Press `Q` to quit, `T` to test the voice output, `S` to hear the current status.

## Notes

Distance estimates are approximate (based on average real-world object heights, not true depth sensing), and the current TTS setup is optimized for Windows. This was built as a learning project exploring real-time CV pipelines and assistive navigation — not production hardware-tested.
