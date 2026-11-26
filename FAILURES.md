# Failures

Format: blocker -> what we tried -> resolution.

## F1
- Blocker:
- Tried:
- Resolution:

## F2: Gemini TTS quota exhaustion (3 RPM / 10 RPD)
- Blocker: `gemini-3.8-flash-tts` free tier is 3 requests/min and 10 requests/day. Running narration for 8 shots back-to-back exhausted the daily bucket; retries on 429 then spiked RPM and made it worse.
- Tried: naive retry loop with fixed sleep; re-running the whole stage (no cache) repeated calls.
- Resolution: strict hash-based cache (`outputs/narration/{shot_id}_{hash[:10]}.wav`) skips any existing non-empty file with no API call and no log; 22s minimum spacing between Gemini calls; 429 inspection: per-minute backs off and retries up to 2x, daily fails fast to next provider; 3-tier fallback chain (gemini-3.8-flash-tts -> gemini-3.8-flash-lite-tts -> edge-tts am-ET-MekdesNeural converted to 24kHz mono WAV). `TTS_PROVIDER=auto` starts on lite-tts to avoid the exhausted bucket.