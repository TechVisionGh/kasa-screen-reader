/* Kasa Labs formant synthesizer: a cascade/parallel formant synthesizer in the style of Klatt (1980) and
 * Klatt and Klatt (1990), written from the published equations. One call renders a whole utterance from a
 * table of parameter frames; parameters are interpolated sample by sample, so there are no clicks between
 * frames. Mono, 16-bit, any sample rate (Kasa uses 22050 Hz).
 *
 * Frame layout (doubles, NPARAM per frame), see kasa_labs/params.py for the same list:
 *   0 F0   1 AV   2 OQ   3 TL   4 AH   5 AF
 *   6 F1   7 B1   8 F2   9 B2  10 F3  11 B3  12 F4  13 B4  14 F5  15 B5
 *  16 FNP 17 BNP 18 FNZ 19 BNZ
 *  20 A2  21 A3  22 A4  23 A5  24 A6  25 AB  26 F6 27 B6  28 AVP (voicing into the parallel branch)
 * Amplitudes are in dB (0 = off), frequencies and bandwidths in Hz.
 */
#include <math.h>
#include <stdint.h>
#include <string.h>

#define NPARAM 29

typedef struct { double a, b, c, y1, y2; } Reson;

static void reson_set(Reson *r, double f, double bw, double sr) {
    double t = 1.0 / sr;
    r->c = -exp(-2.0 * M_PI * bw * t);
    r->b = 2.0 * exp(-M_PI * bw * t) * cos(2.0 * M_PI * f * t);
    r->a = 1.0 - r->b - r->c;
}
static inline double reson(Reson *r, double x) {
    double y = r->a * x + r->b * r->y1 + r->c * r->y2;
    r->y2 = r->y1; r->y1 = y; return y;
}
/* Antiresonator: the inverse filter, a zero pair. */
static void anti_set(Reson *r, double f, double bw, double sr) {
    reson_set(r, f, bw, sr);
    double a0 = 1.0 / r->a;
    r->a = a0; r->b = -r->b * a0; r->c = -r->c * a0;
}
static inline double anti(Reson *r, double x) {
    double y = r->a * x + r->b * r->y1 + r->c * r->y2;
    r->y2 = r->y1; r->y1 = x; return y;
}
static inline double db_amp(double db) { return db <= 0.0 ? 0.0 : pow(10.0, (db - 60.0) / 20.0); }

static uint32_t rng = 0x9e3779b9u;
static inline double noise(void) {  /* uniform-ish, zero mean, then summed for a rough Gaussian */
    double s = 0.0;
    for (int i = 0; i < 4; i++) { rng = rng * 1664525u + 1013904223u; s += (double)(rng >> 8) / 16777216.0; }
    return s - 2.0;
}

/* Renders nframes frames of frame_len samples each into out (nframes * frame_len samples).
 * Returns the number of samples written. gain scales the whole output. */
int kasa_render(const double *frames, int nframes, int frame_len, int sr, double gain, double bright,
                double jitter, double shimmer, int16_t *out) {
    Reson r1 = {0}, r2 = {0}, r3 = {0}, r4 = {0}, r5 = {0}, r6 = {0}, r7 = {0}, rnp = {0}, rnz = {0};
    /* Higher vocal tract resonances. Five formants alone make 22 kHz speech dull: real voices have a
     * resonance about every 1000 Hz, and without them nothing is left above 4 kHz. */
    reson_set(&r6, 4950.0, 600.0, sr); reson_set(&r7, 5900.0, 900.0, sr);
    int hi = sr > 16000;
    Reson p1 = {0}, p2 = {0}, p3 = {0}, p4 = {0}, p5 = {0}, p6 = {0};
    double tilt_y = 0.0, last_noise = 0.0, prev_out = 0.0, dc_x = 0.0, dc_y = 0.0;
    double phase = 0.0;          /* position in the current glottal period, 0..1 */
    double t0 = 0.0, oq = 0.6, av_period = 0.0;  /* values latched at the start of each period */
    int n = 0;
    double cur[NPARAM], step[NPARAM];
    for (int f = 0; f < nframes; f++) {
        const double *a = frames + f * NPARAM;
        const double *b = (f + 1 < nframes) ? frames + (f + 1) * NPARAM : a;
        for (int k = 0; k < NPARAM; k++) { cur[k] = a[k]; step[k] = (b[k] - a[k]) / frame_len; }
        if (a[0] <= 0.0 || b[0] <= 0.0) step[0] = 0.0;  /* voicing starts or stops at a frame edge, never at 20 Hz */
        for (int i = 0; i < frame_len; i++) {
            /* Coefficients refresh every 16 samples: smooth enough, and cheap. */
            if ((i & 15) == 0) {
                reson_set(&r1, cur[6], cur[7], sr);  reson_set(&r2, cur[8], cur[9], sr);
                reson_set(&r3, cur[10], cur[11], sr); reson_set(&r4, cur[12], cur[13], sr);
                reson_set(&r5, cur[14], cur[15], sr);
                reson_set(&rnp, cur[16], cur[17], sr); anti_set(&rnz, cur[18], cur[19], sr);
                reson_set(&p1, cur[6], cur[7], sr);  reson_set(&p2, cur[8], cur[9], sr);
                reson_set(&p3, cur[10], cur[11], sr); reson_set(&p4, cur[12], cur[13], sr);
                reson_set(&p5, cur[14], cur[15], sr); reson_set(&p6, cur[26], cur[27], sr);
            }
            double f0 = cur[0];
            /* Voicing: KLGLOTT88 flow derivative, u'(t) = 2at - 3bt^2 in the open phase. */
            double voice = 0.0;
            if (f0 > 20.0) {
                if (phase == 0.0 || t0 <= 0.0) {
                    /* A human voice is never perfectly periodic: small random changes in each period's length
                     * (jitter) and loudness (shimmer) are much of what makes it sound alive. */
                    double j = noise() * 0.5, sh = noise() * 0.5;
                    t0 = sr / (f0 * (1.0 + jitter * j)); oq = cur[2];
                    av_period = db_amp(cur[1]) * (1.0 + shimmer * sh);
                }
                double t = phase * t0, te = oq * t0;
                if (t < te) {
                    double x = t / te;
                    voice = (2.0 * x - 3.0 * x * x) * av_period * 4.0;
                }
                phase += 1.0 / t0;
                if (phase >= 1.0) phase = 0.0;
            } else { phase = 0.0; t0 = 0.0; }
            /* Spectral tilt: a one-pole low-pass; TL in dB of extra fall at 3 kHz (0 = none). */
            double tl = cur[3] > 0 ? exp(-2.0 * M_PI * 3000.0 / sr / pow(10.0, cur[3] / 20.0 - 0.1)) : 0.0;
            tilt_y = voice + tl * tilt_y; voice = tilt_y * (1.0 - tl);
            double nz = noise();
            double flt_noise = nz + 0.75 * last_noise; last_noise = nz;  /* low-passed noise, as in Klatt */
            /* Aspiration rides on voicing; amplitude-modulated by the glottal cycle when voiced. */
            double asp = 3.0 * flt_noise * db_amp(cur[4]) * ((f0 > 20.0 && phase > oq) ? 0.5 : 1.0);
            double cascade_in = voice + asp;
            double c = anti(&rnz, reson(&rnp, cascade_in));
            if (hi) c = reson(&r7, reson(&r6, c));
            c = reson(&r1, reson(&r2, reson(&r3, reson(&r4, reson(&r5, c)))));
            /* Parallel branch: frication (and a little voicing for voiced fricatives), alternating signs. */
            double fr = flt_noise * db_amp(cur[5]);
            double pv = voice * db_amp(cur[28]);
            double par = reson(&p1, pv) * 1.0
                       - reson(&p2, fr + pv) * db_amp(cur[20])
                       + reson(&p3, fr) * db_amp(cur[21])
                       - reson(&p4, fr) * db_amp(cur[22])
                       + reson(&p5, fr) * db_amp(cur[23])
                       - reson(&p6, fr) * db_amp(cur[24])
                       + fr * db_amp(cur[25]);
            double y = c + par;
            /* Radiation and DC block. */
            double rad = y - bright * prev_out; prev_out = y;  /* partial radiation: brightness */
            dc_y = rad - dc_x + 0.995 * dc_y; dc_x = rad;
            double s = dc_y * gain * 2500.0;
            /* Soft limit above 24000 instead of hard clipping, which crackles. */
            if (s > 24000.0) s = 24000.0 + 8767.0 * tanh((s - 24000.0) / 8767.0);
            else if (s < -24000.0) s = -24000.0 - 8767.0 * tanh((-s - 24000.0) / 8767.0);
            out[n++] = (int16_t)s;
            for (int k = 0; k < NPARAM; k++) cur[k] += step[k];
        }
    }
    return n;
}
