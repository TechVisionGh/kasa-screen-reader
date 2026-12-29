# Kasa Voice Lab: Eloquent comparison

Use the existing third-party ETI Eloquence runtime to compare pronunciation and voice settings offline. This does not change the engine or train its proprietary model.

From a Windows development checkout with the runtime installed, run `python -m kasa_sr --eloquent-lab voice-lab-results` from an environment where Kasa is installed. Choose a new folder, not an existing folder. The command generates six fixed-text WAV files and a JSON report containing actual versus requested native sample rate, peak and duration. No personal documents or online API calls are involved. If the runtime refuses 22 kHz, the WAV keeps its actual native rate. A failed sample appears as an error, not a success.

Listen to US and UK samples at equal playback volume, compare the 11/22 kHz pairs and the fast and inflection profiles. Record clarity, pronunciation, comfort at speed, and whether any syllables are lost. Raw PCM excludes the normal output gain and lead-in; test actual Kasa navigation, typing and headset changes separately. Do not adopt revised defaults until Windows listening and timing tests show an improvement. Existing settings remain unchanged.

Google natural voices: a future optional online provider, not enabled by this work. Evaluate pricing/free-tier limits, explicit opt-in, private-text exclusion, cancellation, offline fallback, and latency before integration. Do not enable billing or send user text during testing.
