using System.Globalization;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using AIQuantTradingResearch.Application.MarketData;
using Exporter = AIQuantTradingResearch.Worker.ResearchTransformedPairExporter;
using static AIQuantTradingResearch.Application.MarketData.ResearchSnapshotTransformer;

namespace AIQuantTradingResearch.Worker;

/// <summary>Consumes only approved synthetic logical documents. No store, key or writable fallback.</summary>
public sealed class ResearchTransformedPairSnapshotSource
{
    // Independently authenticated current head, including eligibility and both content floors.
    // The authority must enforce monotonicity across restarts. Never derive it from an upload.
    public interface IAuthority
    {
        Head Current(CancellationToken cancellationToken);
    }

    public sealed record Head(Exporter.Approval Approval, Exporter.Predecessor Floor);
    private sealed record Projection(JsonElement Root, Exporter.Floor Floor, int Size, DateTimeOffset Last);
    private sealed record Pair(Head Head, Projection Bitcoin, Projection Ether);

    private static readonly CultureInfo Inv = CultureInfo.InvariantCulture;
    private static readonly UTF8Encoding Utf8 = new(false, true);
    private readonly object gate = new();
    private readonly IAuthority authority;
    private readonly TimeProvider clock;
    private DateTimeOffset watermark;
    private Head? observed;
    private Pair? active;

    public ResearchTransformedPairSnapshotSource(IAuthority authority, TimeProvider? clock = null)
    {
        this.authority = authority ?? throw new ArgumentNullException(nameof(authority));
        this.clock = clock ?? TimeProvider.System;
    }

    private static void Require(bool condition)
    {
        if (!condition) throw new ResearchSnapshotException("DATA_UNAVAILABLE");
    }

    private static string Hash(byte[] bytes) => Convert.ToHexString(SHA256.HashData(bytes));
    private static bool Digest(string value) => value is { Length: 64 } &&
        value.All(char.IsAsciiHexDigitUpper) && value.Any(c => c != '0');

    private static byte[] Bytes(string text, int limit)
    {
        Require(text.Length <= limit && Utf8.GetByteCount(text) <= limit);
        return Utf8.GetBytes(text);
    }

    private static void CheckFloor(Exporter.Predecessor floor)
    {
        Require(floor.Revision > 0 && Digest(floor.ManifestSha256));
        foreach (var item in new[] { floor.Bitcoin, floor.Ether })
        {
            var id = item.Identity;
            Require(Digest(item.ProjectionSha256) && ResearchSnapshotJson.Uuid(id.Generation) &&
                ResearchSnapshotJson.Counter(id.Version, true) && ResearchSnapshotJson.Date(id.DisplayDate) &&
                ResearchSnapshotJson.Counter(id.TransformEpoch, true));
        }
        var btc = floor.Bitcoin.Identity;
        var eth = floor.Ether.Identity;
        Require(btc.Generation == eth.Generation && btc.DisplayDate == eth.DisplayDate &&
            btc.TransformEpoch == eth.TransformEpoch);
    }

    private static void Advance(Exporter.Floor before, Exporter.Floor after)
    {
        var old = before.Identity;
        var id = after.Identity;
        Require(old.Generation == id.Generation && string.CompareOrdinal(old.DisplayDate, id.DisplayDate) <= 0 &&
            long.Parse(old.TransformEpoch, Inv) <= long.Parse(id.TransformEpoch, Inv) &&
            long.Parse(old.Version, Inv) <= long.Parse(id.Version, Inv) &&
            (old != id || before.ProjectionSha256 == after.ProjectionSha256));
    }

    private Head Resolve(CancellationToken token)
    {
        token.ThrowIfCancellationRequested();
        var head = authority.Current(token);
        var a = head.Approval;
        var floor = head.Floor;
        CheckFloor(floor);
        Require(a.Revision == floor.Revision && a.ExpectedManifestSha256 == floor.ManifestSha256 &&
            a.Provenance == "synthetic" && Digest(a.EligibilityReceiptSha256) && Digest(a.BuildSha256) &&
            a.SourceCommit is { Length: 40 } && a.SourceCommit.All(char.IsAsciiHexDigitLower) &&
            a.SourceCommit.Any(c => c != '0') && a.CreatedAtUtc.Offset == TimeSpan.Zero &&
            a.ValidThroughUtc.Offset == TimeSpan.Zero && a.CreatedAtUtc.Ticks % 10 == 0 &&
            a.ValidThroughUtc.Ticks % 10 == 0 && a.CreatedAtUtc < a.ValidThroughUtc &&
            a.CreatedAtUtc.Date == a.ValidThroughUtc.Date &&
            a.CreatedAtUtc.ToString("yyyy-MM-dd", Inv) == floor.Bitcoin.Identity.DisplayDate);
        if (a.Previous is { } prior)
        {
            CheckFloor(prior);
            Require(prior.Revision < a.Revision && prior.ManifestSha256 != floor.ManifestSha256);
            Advance(prior.Bitcoin, floor.Bitcoin);
            Advance(prior.Ether, floor.Ether);
        }
        else Require(a.Revision == 1);
        if (observed is { } old && old != head)
            Require(a.Previous == old.Floor && a.CreatedAtUtc >= old.Approval.CreatedAtUtc);
        observed = head;
        return head;
    }

    private DateTimeOffset Observe(Head head, CancellationToken token)
    {
        token.ThrowIfCancellationRequested();
        var now = clock.GetUtcNow();
        Require(now.Offset == TimeSpan.Zero && now >= watermark);
        watermark = now;
        Require(now >= head.Approval.CreatedAtUtc && now < head.Approval.ValidThroughUtc);
        return now;
    }

    // One lock covers both authority observations and the single publication point.
    // Failed validation withdraws availability without lowering either watermark.
    public void Activate(string manifest, string bitcoin, string ether, CancellationToken token = default)
    {
        lock (gate)
        {
            active = null;
            try
            {
                var head = Resolve(token);
                var observedAt = Observe(head, token);
                var bytes = Bytes(manifest, 16384);
                Require(Hash(bytes) == head.Floor.ManifestSha256);
                var btc = Validate(bitcoin, "BTC/USD", head.Floor.Bitcoin, head.Approval.CreatedAtUtc);
                var eth = Validate(ether, "ETH/USD", head.Floor.Ether, head.Approval.CreatedAtUtc);
                Require(bytes.SequenceEqual(Manifest(head.Approval, btc, eth)));
                var pair = new Pair(head, btc, eth);
                foreach (var projection in new[] { btc, eth })
                    _ = Response(projection, new("1.0", projection.Root.GetProperty("instrument").GetString()!,
                        long.MaxValue.ToString(Inv), null), observedAt);
                Require(Resolve(token) == head);
                Observe(head, token);
                active = pair;
            }
            catch (OperationCanceledException) when (token.IsCancellationRequested) { throw; }
            catch (Exception) { throw new ResearchSnapshotException("DATA_UNAVAILABLE"); }
        }
    }

    internal byte[] Read(ResearchSnapshotRequest request, CancellationToken token)
    {
        lock (gate)
        {
            var pair = active ?? throw new ResearchSnapshotException("DATASET_NOT_READY");
            var projection = request.Instrument == "BTC/USD" ? pair.Bitcoin : pair.Ether;
            var id = projection.Floor.Identity;
            if (request.KnownIdentity is { } known && known.Generation == id.Generation)
            {
                if (string.CompareOrdinal(known.DisplayDate, id.DisplayDate) > 0 ||
                    long.Parse(known.TransformEpoch, Inv) > long.Parse(id.TransformEpoch, Inv))
                    throw new ResearchSnapshotException("UNTRUSTED_TIME");
                Require(long.Parse(known.Version, Inv) <= long.Parse(id.Version, Inv));
            }
            try
            {
                Require(Resolve(token) == pair.Head);
                var now = Observe(pair.Head, token);
                var bytes = Response(projection, request, now);
                Require(Resolve(token) == pair.Head);
                Observe(pair.Head, token);
                return bytes;
            }
            catch (OperationCanceledException) when (token.IsCancellationRequested) { throw; }
            catch (Exception)
            {
                active = null;
                throw new ResearchSnapshotException("DATA_UNAVAILABLE");
            }
        }
    }

    private static byte[] Response(Projection projection, ResearchSnapshotRequest request, DateTimeOffset now)
    {
        now = now.AddTicks(-(now.Ticks % 10));
        var root = projection.Root;
        var unchanged = request.KnownIdentity == projection.Floor.Identity;
        var status = Map(("observedAt", Observation(now)));
        foreach (var property in root.GetProperty("status").EnumerateObject())
        {
            status.Add(property.Name, property.Value);
            if (property.Name == "research")
                status.Add("freshness", now - projection.Last.AddMinutes(1) <= TimeSpan.FromSeconds(120) ? "Current" : "Stale");
        }
        var result = Map(("schemaVersion", "1.0"), ("type", unchanged ? "unchanged" : "full"),
            ("instrument", request.Instrument), ("requestEpoch", request.RequestEpoch), ("observedAt", Observation(now)),
            ("identity", root.GetProperty("identity")), ("contract", root.GetProperty("contract")), ("status", status));
        if (!unchanged)
            foreach (var key in Collections) result.Add(key, root.GetProperty(key));
        return ResearchSnapshotJson.Serialize(result);
    }

    private static readonly string[] Collections =
        ["candles", "analytics", "classifications", "events", "researchUnavailableIntervals", "marketDataGapIntervals"];

    private static void Fields(JsonElement row, string keys) =>
        Require(row.EnumerateObject().Select(p => p.Name).SequenceEqual(keys.Split(' ')));

    private static string? Get(JsonElement row, string field) => row.GetProperty(field).GetString();

    private static DateTimeOffset Timestamp(string? value, bool minute = false)
    {
        var time = DateTimeOffset.ParseExact(value!, minute ? "yyyy-MM-dd'T'HH:mm:ss'Z'" : "yyyy-MM-dd'T'HH:mm:ss.ffffff'Z'",
            Inv, DateTimeStyles.AssumeUniversal | DateTimeStyles.AdjustToUniversal);
        Require(time.Year is >= 2000 and <= 2099 && (minute ? Minute(time) : Observation(time)) == value);
        return time;
    }

    private static Projection Validate(string json, string symbol, Exporter.Floor floor, DateTimeOffset created)
    {
        var bytes = Bytes(json, ResearchSnapshotJson.ResponseLimit);
        Require(Hash(bytes) == floor.ProjectionSha256);
        using var document = ResearchSnapshotJson.Parse(bytes);
        var root = document.RootElement;
        Require(ResearchSnapshotJson.Serialize(root).SequenceEqual(bytes));
        Fields(root, "instrument identity contract status " + string.Join(" ", Collections));
        Require(Get(root, "instrument") == symbol);
        var identity = root.GetProperty("identity");
        Fields(identity, "generation version displayDate transformEpoch");
        Require(ResearchSnapshotJson.Identity(identity) == floor.Identity);
        var contract = root.GetProperty("contract");
        Fields(contract, "researchAlgorithm transformAlgorithm intervalSeconds");
        Require(Get(contract, "researchAlgorithm") == ResearchAlgorithm &&
            Get(contract, "transformAlgorithm") == ResearchTransformConfiguration.Algorithm &&
            contract.GetProperty("intervalSeconds").GetRawText() == "60");
        var status = root.GetProperty("status");
        Fields(status, "research integrity classificationValidity lastCompletedCandleAt lastSuccessfulProviderPollAt lastCommitAt researchAsOfCandleAt");
        var last = ValidateRows(root, status);
        var poll = Timestamp(Get(status, "lastSuccessfulProviderPollAt"));
        Require(Get(status, "integrity") == "Protected" && last.AddMinutes(1) <= poll && poll <= created &&
            Timestamp(Get(status, "lastCommitAt")) <= created && Get(status, "lastCompletedCandleAt") == Minute(last));
        return new(root.Clone(), floor, bytes.Length, last);
    }

    private static readonly System.Numerics.BigInteger PriceLimit = Units("4000000000.000000000000");
    private static readonly System.Numerics.BigInteger VolumeLimit = Units("1000000000000.000000000000");

    private static void ValidateIndicator(string name, string value, long index)
    {
        int first = name switch
        {
            "atr14" or "normalizedAtr14" => 14,
            "rsi14" => 15,
            "sma20" or "ema20" or "bollingerLower" or "bollingerMiddle" or "bollingerUpper" or "bollingerWidth" => 20,
            "emaSlope5" => 25,
            "macd" => 26,
            "macdSignal" or "macdHistogram" => 34,
            _ => throw new ResearchSnapshotException("DATA_UNAVAILABLE")
        };
        Require(index >= first);
        var units = Units(value); // Canonical fixed-point and absolute 10^24 ceiling.
        if (name is "rsi14" or "atr14" or "normalizedAtr14" or "bollingerWidth") Require(units >= 0);
        if (name == "rsi14") Require(units <= 100000000000000L);
        else if (name is not ("normalizedAtr14" or "bollingerWidth" or "emaSlope5"))
            Require(System.Numerics.BigInteger.Abs(units) <= PriceLimit);
    }

    private static DateTimeOffset ValidateRows(JsonElement root, JsonElement status)
    {
        var candles = root.GetProperty("candles");
        var analytics = root.GetProperty("analytics");
        var classes = root.GetProperty("classifications");
        int count = candles.GetArrayLength();
        Require(count is > 0 and <= 1000 && analytics.GetArrayLength() == count && classes.GetArrayLength() == count);
        var gaps = new List<(DateTimeOffset Start, DateTimeOffset End)>();
        var missing = new List<(DateTimeOffset Start, DateTimeOffset End)>();
        var events = root.GetProperty("events").EnumerateArray();
        bool pending = events.MoveNext();
        DateTimeOffset last = default;
        string? segment = null, asOf = null;
        var segments = new HashSet<string>(StringComparer.Ordinal);
        string? previousValid = null;
        long index = 0;
        bool valid = false;
        for (int i = 0; i < count; i++)
        {
            var candle = candles[i];
            var analysis = analytics[i];
            var classification = classes[i];
            Fields(candle, "time segment segmentIndex open high low close volume");
            Fields(analysis, "time sma20 ema20 bollingerLower bollingerMiddle bollingerUpper rsi14 macd macdSignal macdHistogram atr14 normalizedAtr14 bollingerWidth emaSlope5");
            Fields(classification, "time segment validity trendScore trend regime");
            var time = Get(candle, "time");
            var instant = Timestamp(time, true);
            var next = Get(candle, "segment");
            var number = Get(candle, "segmentIndex");
            Require(ResearchSnapshotJson.Uuid(next) && ResearchSnapshotJson.Counter(number, true));
            var position = long.Parse(number!, Inv);
            Require(instant > last && Get(analysis, "time") == time && Get(classification, "time") == time &&
                Get(classification, "segment") == next);
            if (i > 0)
            {
                Require(next == segment ? instant == last.AddMinutes(1) && position == index + 1 : position == 1);
                if (instant > last.AddMinutes(1)) gaps.Add((last.AddMinutes(1), instant));
            }
            if (next != segment)
            {
                Require(segments.Add(next!));
                previousValid = null;
            }
            (last, segment, index) = (instant, next, position);
            var prices = new[] { "open", "high", "low", "close" }.Select(k => Units(Get(candle, k)!)).ToArray();
            Require(prices.Min() > 0 && prices.Min() == prices[2] && prices.Max() == prices[1] && prices[1] <= PriceLimit);
            if (Get(candle, "volume") is { } volume)
            {
                var quantity = Units(volume);
                Require(quantity >= 0 && quantity <= VolumeLimit);
            }
            valid = Get(classification, "validity") == "Valid";
            foreach (var field in analysis.EnumerateObject().Skip(1))
            {
                if (field.Value.GetString() is not { } value) { Require(!valid); continue; }
                ValidateIndicator(field.Name, value, index);
            }
            var score = classification.GetProperty("trendScore");
            var trend = Get(classification, "trend");
            var regime = Get(classification, "regime");
            if (valid)
            {
                int n = score.GetInt32();
                Require(index >= 401 && n is >= -3 and <= 3 && score.GetRawText() == n.ToString(Inv) &&
                    trend == (n >= 2 ? "Bullish" : n <= -2 ? "Bearish" : "Neutral") &&
                    regime is "Volatile" or "Trending" or "Ranging" or "Undetermined");
                asOf = time;
            }
            else
            {
                Require(Get(classification, "validity") == "Unavailable" && score.ValueKind == JsonValueKind.Null &&
                    trend is null && regime is null);
                if (missing.Count > 0 && missing[^1].End == instant)
                    missing[^1] = (missing[^1].Start, instant.AddMinutes(1));
                else missing.Add((instant, instant.AddMinutes(1)));
            }
            if (pending && Get(events.Current, "time") == time)
            {
                var item = events.Current;
                Fields(item, "time segment type previousTrend trend regime");
                Require(Get(item, "segment") == segment);
                if (Get(item, "type") == "SegmentStart")
                    Require(index == 1 && Get(item, "previousTrend") is null &&
                        Get(item, "trend") is null && Get(item, "regime") is null);
                else
                {
                    var prior = Get(item, "previousTrend");
                    Require(valid && Get(item, "type") == "TrendTransition" &&
                        prior is null or "Bullish" or "Bearish" or "Neutral" && prior != trend &&
                        Get(item, "trend") == trend && Get(item, "regime") == regime);
                    // A retained window can start after the first valid classification.
                    Require(previousValid is not null ? prior == previousValid :
                        index == 401 ? prior is null : prior is not null);
                }
                pending = events.MoveNext();
            }
            if (valid) previousValid = trend;
        }
        Require(!pending && Get(status, "researchAsOfCandleAt") == asOf &&
            Get(status, "classificationValidity") == (valid ? "Valid" : "Unavailable") &&
            (valid ? Get(status, "research") == "Ready" : Get(status, "research") is "Recalibrating" or "Unavailable"));
        Intervals(root.GetProperty("marketDataGapIntervals"), gaps);
        Intervals(root.GetProperty("researchUnavailableIntervals"), missing);
        return last;
    }

    private static void Intervals(JsonElement rows, List<(DateTimeOffset Start, DateTimeOffset End)> expected)
    {
        Require(rows.GetArrayLength() == expected.Count);
        foreach (var (row, interval) in rows.EnumerateArray().Zip(expected))
        {
            Fields(row, "start end");
            Require(Get(row, "start") == Minute(interval.Start) && Get(row, "end") == Minute(interval.End));
        }
    }

    // Reconstruct the only accepted manifest bytes from independent authority and verified payloads.
    private static byte[] Manifest(Exporter.Approval a, Projection btc, Projection eth)
    {
        static object Entry(string instrument, string fileName, Projection p) => new
        {
            instrument,
            identity = new { generation = p.Floor.Identity.Generation, version = p.Floor.Identity.Version,
                displayDate = p.Floor.Identity.DisplayDate, transformEpoch = p.Floor.Identity.TransformEpoch },
            fileName, size = p.Size, sha256 = p.Floor.ProjectionSha256
        };
        // BTC then ETH, exactly two raw 32-byte SHA-256 values.
        string pairSha256 = Hash([.. Convert.FromHexString(btc.Floor.ProjectionSha256), .. Convert.FromHexString(eth.Floor.ProjectionSha256)]);
        return ResearchSnapshotJson.Serialize(new
        {
            schema = Exporter.Schema, artifactRevision = a.Revision.ToString(Inv),
            createdAtUtc = ResearchSnapshotTransformer.Observation(a.CreatedAtUtc),
            validThroughUtc = ResearchSnapshotTransformer.Observation(a.ValidThroughUtc),
            displayDate = btc.Floor.Identity.DisplayDate, producerSource = a.SourceCommit, producerBuild = a.BuildSha256,
            researchAlgorithm = ResearchSnapshotTransformer.ResearchAlgorithm,
            transformAlgorithm = ResearchTransformConfiguration.Algorithm,
            provenance = a.Provenance, eligibilityReceiptSha256 = a.EligibilityReceiptSha256,
            predecessorSha256 = a.Previous?.ManifestSha256,
            instruments = new[] { Entry("BTC/USD", "btc.json", btc), Entry("ETH/USD", "eth.json", eth) },
            pairSha256
        });
    }
}
