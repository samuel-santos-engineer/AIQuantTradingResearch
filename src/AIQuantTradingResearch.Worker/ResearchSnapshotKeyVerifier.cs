using System.Security.Cryptography;
using System.Text;

namespace AIQuantTradingResearch.Worker;

/// <summary>
/// One endpoint incarnation. The operator owns the fixed UTC deadline and
/// trusted chronology across restarts. Never renew the deadline on a read.
/// </summary>
internal sealed class ResearchSnapshotKeyVerifier
{
    private readonly byte[] active;
    private readonly byte[] previous = new byte[SHA256.HashSizeInBytes];
    private readonly TimeProvider clock;
    private readonly object gate = new();
    private readonly DateTimeOffset cutoff;
    private readonly long start;
    private readonly long frequency;
    private readonly TimeSpan remaining;
    private DateTimeOffset latestUtc;
    private long latestTimestamp;
    private bool open;

    internal ResearchSnapshotKeyVerifier(string apiKey, string? previousApiKey = null,
        DateTimeOffset? previousValidUntilUtc = null, TimeProvider? timeProvider = null)
    {
        if (!Valid(apiKey) || (previousApiKey is null) != (previousValidUntilUtc is null))
            throw InvalidConfiguration();

        active = Digest(apiKey);
        clock = timeProvider ?? TimeProvider.System;
        if (previousApiKey is null) return;
        if (!Valid(previousApiKey) || previousValidUntilUtc is not { } deadline || deadline.Offset != TimeSpan.Zero)
            throw InvalidConfiguration();

        previous = Digest(previousApiKey);
        if (CryptographicOperations.FixedTimeEquals(active, previous)) throw InvalidConfiguration();
        cutoff = deadline;
        try
        {
            // Anchor elapsed time before the single wall reading, so setup
            // latency cannot extend the remaining interval.
            frequency = clock.TimestampFrequency;
            start = latestTimestamp = clock.GetTimestamp();
            latestUtc = clock.GetUtcNow();
        }
        catch (Exception)
        {
            throw InvalidConfiguration();
        }

        remaining = cutoff - latestUtc;
        if (latestUtc.Offset != TimeSpan.Zero || remaining > TimeSpan.FromSeconds(300))
            throw InvalidConfiguration();
        open = remaining > TimeSpan.Zero && start >= 0 && frequency > 0;
    }

    internal bool Accepts(string? value)
    {
        if (value is null || !Valid(value)) return false;
        var digest = Digest(value);
        var matchesActive = CryptographicOperations.FixedTimeEquals(active, digest);
        var matchesPrevious = CryptographicOperations.FixedTimeEquals(previous, digest);
        // Observe even active and unknown keys. A later rollback must not
        // conceal an earlier observation that closed the previous key.
        var eligible = ObserveOverlap();
        return matchesActive | (matchesPrevious & eligible);
    }

    private bool ObserveOverlap()
    {
        lock (gate)
        {
            if (!open) return false;
            try
            {
                var now = clock.GetUtcNow();
                var stamp = clock.GetTimestamp();
                // Cross-multiply to avoid rounding a sub-second deadline or
                // overflowing a long on an unusual timestamp or frequency.
                if (now.Offset != TimeSpan.Zero || now < latestUtc || now >= cutoff ||
                    stamp < latestTimestamp || clock.TimestampFrequency != frequency ||
                    ((Int128)stamp - start) * TimeSpan.TicksPerSecond >= (Int128)remaining.Ticks * frequency)
                {
                    open = false;
                    return false;
                }

                latestUtc = now;
                latestTimestamp = stamp;
                return true;
            }
            catch (Exception)
            {
                // Unavailable time removes only the temporary permission.
                open = false;
                return false;
            }
        }
    }

    private static bool Valid(string? key) =>
        key is { Length: >= 16 and <= 256 } && key.All(c => c is >= '!' and <= '~');

    private static byte[] Digest(string key) => SHA256.HashData(Encoding.ASCII.GetBytes(key));
    private static ArgumentException InvalidConfiguration() => new("Research configuration unavailable.");
}
