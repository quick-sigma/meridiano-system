/*
 * MERIDIANO System — extensión nativa mínima (C, sin dependencias externas).
 *
 * Calcula la envolvente (picos normalizados 0..1) de muestras PCM con signo de
 * 16 bits (mono o entrelazadas). Se usa desde Python vía ctypes para acelerar
 * las formas de onda de AudioPlayer.
 *
 * Compilar:  gcc -O3 -march=native -fPIC -shared -o system_app/_native.so system_app/_native.c
 */
#include <stddef.h>
#include <stdint.h>

static long double _sqrtld(long double x)
{
    if (x <= 0.0L) return 0.0L;
    long double g = x > 1.0L ? x : 1.0L;
    for (int i = 0; i < 40; ++i) g = 0.5L * (g + x / g);
    return g;
}

int meridiano_waveform_peaks_s16(const int16_t *samples, size_t n_values, size_t channels,
                                 int buckets, double *out_peaks, double *out_top)
{
    if (!out_peaks || buckets <= 0) {
        return -1;
    }
    if (!samples || n_values == 0) {
        for (int i = 0; i < buckets; ++i) out_peaks[i] = 0.0;
        if (out_top) *out_top = 0.0;
        return 0;
    }
    if (channels == 0) channels = 1;

    double top = 0.0;
    const size_t n = n_values;
    for (int b = 0; b < buckets; ++b) {
        size_t start = (size_t)(((unsigned long long)b * (unsigned long long)n) / (unsigned long long)buckets);
        size_t end = (size_t)(((unsigned long long)(b + 1) * (unsigned long long)n) / (unsigned long long)buckets);
        if (end <= start) end = (start + 1 <= n) ? start + 1 : n;
        int32_t peak = 0;
        for (size_t i = start; i < end; ++i) {
            int32_t v = (int32_t)samples[i];
            if (v < 0) v = -v;
            if (v > peak) peak = v;
        }
        double value = (double)peak / 32768.0;
        out_peaks[b] = value;
        if (value > top) top = value;
    }
    if (top > 0.0) {
        double inv = 1.0 / top;
        for (int b = 0; b < buckets; ++b) out_peaks[b] *= inv;
    }
    if (out_top) *out_top = top;
    return 0;
}

/* RMS de un buffer PCM s16 mono (diagnósticos/benchmarks). */
double meridiano_rms_s16(const int16_t *samples, size_t n_values)
{
    if (!samples || n_values == 0) return 0.0;
    long double acc = 0.0;
    for (size_t i = 0; i < n_values; ++i) {
        long double v = (long double)samples[i];
        acc += v * v;
    }
    return (double)(_sqrtld(acc / (long double)n_values) / 32768.0);
}