"""Delivery indicators measured from the answer audio itself.

The browser records webm/opus, which Python cannot decode without a heavy
ffmpeg dependency (PyAV is ~105 MB installed; librosa pulls in numba).
Instead the frontend decodes its own recording with WebAudio and uploads a
small 16 kHz mono WAV sidecar next to the original audio. This module reads
that WAV with the standard library and analyses it with numpy.

Everything here is a *delivery indicator*: pauses, pitch variation, volume
variation. No confidence claims, no accent judging. Any failure returns
None and the caller falls back to transcript-only metrics.
"""

import io
import math
import wave

try:
    import numpy as np
except ImportError:  # numpy missing -> audio indicators simply unavailable
    np = None

PAUSE_MIN_SECONDS = 0.7  # gaps at least this long count as a long pause


def decode_wav(data: bytes):
    """WAV bytes -> (mono float32 samples in [-1, 1], sample_rate) or None."""
    if np is None or not data:
        return None
    try:
        with wave.open(io.BytesIO(data), "rb") as wav:
            channels = wav.getnchannels()
            width = wav.getsampwidth()
            rate = wav.getframerate()
            frames = wav.readframes(wav.getnframes())
    except Exception:
        return None
    if rate <= 0 or channels <= 0 or not frames:
        return None
    try:
        if width == 1:  # unsigned 8-bit
            samples = (np.frombuffer(frames, dtype=np.uint8).astype(np.float32) - 128) / 128
        elif width == 2:
            samples = np.frombuffer(frames, dtype="<i2").astype(np.float32) / 32768
        elif width == 3:  # 24-bit little endian
            raw = np.frombuffer(frames, dtype=np.uint8).reshape(-1, 3).astype(np.int32)
            values = raw[:, 0] | (raw[:, 1] << 8) | (raw[:, 2] << 16)
            values = np.where(values >= 1 << 23, values - (1 << 24), values)
            samples = values.astype(np.float32) / (1 << 23)
            channels = 1  # already interleaved bytes; treat as mono below
            return samples, rate
        elif width == 4:
            samples = np.frombuffer(frames, dtype="<i4").astype(np.float32) / (1 << 31)
        else:
            return None
    except Exception:
        return None
    if channels > 1:
        usable = len(samples) - (len(samples) % channels)
        samples = samples[:usable].reshape(-1, channels).mean(axis=1)
    return samples.astype(np.float32), rate


def _frame_rms_db(samples, rate: int, window_s=0.025, hop_s=0.01):
    """RMS level in dBFS for short overlapping frames."""
    window = max(1, int(rate * window_s))
    hop = max(1, int(rate * hop_s))
    if len(samples) < window:
        return np.array([]), hop
    count = 1 + (len(samples) - window) // hop
    frames = np.lib.stride_tricks.as_strided(
        samples,
        shape=(count, window),
        strides=(samples.strides[0] * hop, samples.strides[0]),
    )
    rms = np.sqrt(np.mean(frames.astype(np.float64) ** 2, axis=1))
    return 20 * np.log10(np.maximum(rms, 1e-9)), hop


def _speech_mask(rms_db):
    """Voiced/speech frames via an adaptive threshold above the noise floor."""
    if len(rms_db) == 0:
        return np.array([], dtype=bool)
    floor = np.percentile(rms_db, 10)
    peak = np.percentile(rms_db, 95)
    threshold = min(max(floor + 10, -55), peak - 12) if peak > floor + 12 else peak - 6
    mask = rms_db > threshold
    # Fill tiny gaps (<150 ms = 15 frames) inside speech: stop consonants etc.
    filled = mask.copy()
    i = 0
    while i < len(mask):
        if not mask[i]:
            j = i
            while j < len(mask) and not mask[j]:
                j += 1
            if 0 < i and j < len(mask) and (j - i) <= 15:
                filled[i:j] = True
            i = j
        else:
            i += 1
    return filled


def _pause_stats(mask, hop_s: float) -> dict:
    speech_idx = np.flatnonzero(mask)
    if len(speech_idx) == 0:
        return {"pause_count": 0, "longest_pause_seconds": 0.0,
                "silence_share_percent": 100.0}
    first, last = speech_idx[0], speech_idx[-1]
    pauses = []
    i = first
    while i <= last:
        if not mask[i]:
            j = i
            while j <= last and not mask[j]:
                j += 1
            gap = (j - i) * hop_s
            if gap >= PAUSE_MIN_SECONDS:
                pauses.append(gap)
            i = j
        else:
            i += 1
    silence_share = 100.0 * float(np.mean(~mask)) if len(mask) else 0.0
    return {
        "pause_count": len(pauses),
        "longest_pause_seconds": round(float(max(pauses)), 1) if pauses else 0.0,
        "silence_share_percent": round(silence_share),
    }


def _pitch_track(samples, rate: int, mask, hop: int):
    """Autocorrelation pitch (Hz) for speech frames every ~50 ms."""
    window = int(rate * 0.04)  # 40 ms holds 2+ cycles down to 50 Hz
    min_lag, max_lag = int(rate / 400), int(rate / 50)  # 400..50 Hz
    pitches = []
    frame_step = max(1, int(0.05 / (hop / rate)))  # every ~50 ms of frames
    for frame_idx in range(0, len(mask), frame_step):
        if not mask[frame_idx]:
            continue
        start = frame_idx * hop
        frame = samples[start:start + window].astype(np.float64)
        if len(frame) < window:
            continue
        frame = frame - frame.mean()
        if np.sqrt(np.mean(frame ** 2)) < 0.01:
            continue
        corr = np.correlate(frame, frame, mode="full")[window - 1:]
        if corr[0] <= 0:
            continue
        corr = corr / corr[0]
        segment = corr[min_lag:max_lag + 1]
        if len(segment) == 0:
            continue
        lag = min_lag + int(np.argmax(segment))
        if segment.max() < 0.5:  # not clearly periodic (unvoiced/noise)
            continue
        # Parabolic interpolation for a finer lag estimate.
        if 0 < lag < len(corr) - 1:
            a, b, c = corr[lag - 1], corr[lag], corr[lag + 1]
            denom = a - 2 * b + c
            if denom != 0:
                lag = lag + 0.5 * (a - c) / denom
        pitches.append(rate / lag)
    return pitches


def _pitch_label(variation_semitones: float) -> str:
    if variation_semitones < 1.0:
        return "mostly flat pitch"
    if variation_semitones < 2.0:
        return "some pitch variation"
    return "expressive pitch variation"


def _volume_label(variation_db: float) -> str:
    if variation_db < 3:
        return "steady volume"
    if variation_db < 6:
        return "some volume variation"
    return "wide volume variation"


def analyze_samples(samples, rate: int) -> dict | None:
    """Pause / pitch / volume indicators from mono samples. None if unusable."""
    if np is None or samples is None or rate <= 0 or len(samples) < rate // 2:
        return None
    try:
        rms_db, hop = _frame_rms_db(samples, rate)
        if len(rms_db) == 0:
            return None
        if np.percentile(rms_db, 95) < -50:
            return None  # effectively silent recording
        mask = _speech_mask(rms_db)
        if not mask.any():
            return None
        result = _pause_stats(mask, hop / rate)

        # Volume uses a lower bar than the pause mask, so quiet-but-real
        # speech still counts toward variation instead of being cut off.
        peak = np.percentile(rms_db, 95)
        speech_idx = np.flatnonzero(mask)
        span = np.zeros(len(rms_db), dtype=bool)
        span[speech_idx[0]:speech_idx[-1] + 1] = True
        voiced_db = rms_db[span & (rms_db > max(peak - 40, -55))]
        volume_variation = float(np.std(voiced_db)) if len(voiced_db) > 1 else 0.0
        result["volume_variation_db"] = round(volume_variation, 1)
        result["volume_label"] = _volume_label(volume_variation)

        pitches = _pitch_track(samples, rate, mask, hop)
        if len(pitches) >= 5:
            median = float(np.median(pitches))
            semitones = [12 * math.log2(p / median) for p in pitches if p > 0]
            variation = float(np.std(semitones)) if len(semitones) > 1 else 0.0
            result["pitch_median_hz"] = round(median)
            result["pitch_variation_semitones"] = round(variation, 1)
            result["pitch_label"] = _pitch_label(variation)
        else:
            result["pitch_median_hz"] = None
            result["pitch_variation_semitones"] = None
            result["pitch_label"] = "pitch not measurable"

        result["summary_lines"] = _summary_lines(result)
        return result
    except Exception:
        return None


def _summary_lines(a: dict) -> list[str]:
    lines = []
    if a["pause_count"] == 0:
        lines.append("No long pauses (over 0.7s) — good flow")
    else:
        noun = "pause" if a["pause_count"] == 1 else "pauses"
        lines.append(
            f"{a['pause_count']} long {noun} (longest {a['longest_pause_seconds']}s)"
        )
    lines.append(f"Silence: {a['silence_share_percent']}% of the answer")
    if a.get("pitch_median_hz"):
        lines.append(
            f"Pitch: {a['pitch_label']} "
            f"(median {a['pitch_median_hz']} Hz, "
            f"variation {a['pitch_variation_semitones']} semitones)"
        )
    lines.append(f"Volume: {a['volume_label']}")
    return lines


def analyze_wav_bytes(data: bytes) -> dict | None:
    """Safe entry point: WAV bytes -> indicators dict, or None on any failure."""
    decoded = decode_wav(data)
    if decoded is None:
        return None
    samples, rate = decoded
    return analyze_samples(samples, rate)
