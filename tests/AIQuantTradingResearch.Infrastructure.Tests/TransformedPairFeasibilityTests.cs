using System.Globalization;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;
using AIQuantTradingResearch.Application.MarketData;
using AIQuantTradingResearch.Infrastructure.Persistence.Sqlite;
using AIQuantTradingResearch.Worker;
using Xunit;

namespace AIQuantTradingResearch.Infrastructure.Tests;

public sealed class TransformedPairFeasibilityTests
{
    private static readonly DateTimeOffset BeforeMidnight = new(2026, 10, 23, 23, 59, 59, TimeSpan.Zero);
    private static readonly ResearchSnapshotRequest Btc = new("1.0", "BTC/USD", "1", null);
    private static readonly ResearchSnapshotRequest Eth = new("1.0", "ETH/USD", "1", null);

    private sealed class Clock : TimeProvider
    {
        public DateTimeOffset Now { get; set; } = BeforeMidnight;
        public override DateTimeOffset GetUtcNow() => Now;
    }

    // Immutable public wire documents only. Expected digests never travel with the candidate.
    private sealed record Pair(JsonElement Bitcoin, JsonElement Ether);
    private sealed record Oracle(Pair Responses, string BitcoinHash, string EtherHash);
    private enum Result { Accepted, WrongDay, MixedRevision, DigestMismatch }

    [Fact]
    public void CompletePairRejectsMixedCommitsAndTamperingAndRequiresFreshUtcProjection()
    {
        using var directory = new ResearchTestDirectory();
        using var store = new SqliteResearchStateStore(directory.Path, true);
        var generation = store.Read(ResearchInstrument.BtcUsd).Generation;
        store.ActivateTransform(new(generation, Enumerable.Range(0, 32).Select(i => (byte)i).ToArray(),
            Guid.Parse("11111111-1111-4111-8111-111111111111"), 1), 0);

        // Same retained window and missing minute as the endpoint fixture. Split BTC's
        // first batch so coherent instruments deliberately have unequal versions.
        foreach (var instrument in new[] { ResearchInstrument.BtcUsd, ResearchInstrument.EthUsd })
        {
            var initial = Enumerable.Range(0, 401).Select(i => ResearchTestDirectory.Candle(i, instrument));
            if (instrument == ResearchInstrument.BtcUsd)
            {
                Commit(instrument, initial.Take(400));
                Commit(instrument, initial.Skip(400));
            }
            else
            {
                Commit(instrument, initial);
            }

            Commit(instrument, Enumerable.Range(401, 605).Where(i => i != 600).Select(i =>
            {
                var row = ResearchTestDirectory.Candle(i, instrument);
                return i == 602
                    ? new CompletedResearchCandle(instrument, row.OpenTimeUtc, row.Open, row.High, row.Low, row.Close, null)
                    : row;
            }));
        }

        var clock = new Clock();
        var source = new ResearchSnapshotSource(store, clock);
        var first = Capture();
        Assert.NotEqual(Identity(first.Candidate.Bitcoin, "version"), Identity(first.Candidate.Ether, "version"));

        foreach (var instrument in new[] { ResearchInstrument.BtcUsd, ResearchInstrument.EthUsd })
        {
            Commit(instrument, [ResearchTestDirectory.Candle(601, instrument, 101),
                ResearchTestDirectory.Candle(1005, instrument, 104)]);
        }

        var revised = Capture();
        Assert.Equal(Result.MixedRevision, Validate(first.Candidate with { Ether = revised.Candidate.Ether },
            revised.Expected, clock.Now));
        Assert.Equal(Result.MixedRevision, Validate(revised.Candidate with { Ether = first.Candidate.Ether },
            revised.Expected, clock.Now));

        var edited = JsonNode.Parse(revised.Candidate.Ether.GetRawText())!;
        Assert.Equal(revised.Candidate.Ether.GetRawText(), edited.ToJsonString());
        edited["candles"]![0]!["volume"] = "2.000000000000";
        var tampered = revised.Candidate with { Ether = JsonSerializer.SerializeToElement(edited) };
        Assert.Equal(Result.DigestMismatch, Validate(tampered, revised.Expected, clock.Now));
        Assert.Equal(Result.Accepted, Validate(revised.Candidate, revised.Expected, clock.Now));

        clock.Now = BeforeMidnight.AddSeconds(1);
        // Yesterday's documents still match their own trusted hashes.
        Assert.Equal(Result.WrongDay, Validate(revised.Candidate, revised.Expected, clock.Now));
        var fresh = Capture();
        CheckReprojection(revised.Candidate.Bitcoin, fresh.Candidate.Bitcoin);
        CheckReprojection(revised.Candidate.Ether, fresh.Candidate.Ether);

        void Commit(ResearchInstrument instrument, IEnumerable<CompletedResearchCandle> rows)
        {
            var prior = store.Read(instrument);
            store.Commit(new(instrument, BeforeMidnight, TimeSpan.Zero), new(rows), generation, prior.Version);
        }

        (Pair Candidate, Oracle Expected) Capture()
        {
            // The fixture is the sole writer and commits only between captures.
            // Obtain the reference independently through the worker before staging.
            var btc = source.Read(Btc);
            var eth = source.Read(Eth);
            var expected = new Oracle(new(Decode(btc), Decode(eth)),
                Convert.ToHexString(SHA256.HashData(btc)), Convert.ToHexString(SHA256.HashData(eth)));
            var pair = new Pair(Project(Btc), Project(Eth));
            Assert.Equal(Result.Accepted, Validate(pair, expected, clock.Now));
            CheckFull(pair.Bitcoin, expected.Responses.Bitcoin, Btc.Instrument);
            CheckFull(pair.Ether, expected.Responses.Ether, Eth.Instrument);
            return (pair, expected);
        }

        JsonElement Project(ResearchSnapshotRequest request) =>
            store.UseTransformSnapshot(request.ResearchInstrument, (state, config) =>
                Decode(ResearchSnapshotTransformer.Project(state, config, request, clock.Now)));
    }

    private static Result Validate(Pair pair, Oracle expected, DateTimeOffset now)
    {
        var day = now.UtcDateTime.ToString("yyyy-MM-dd", CultureInfo.InvariantCulture);
        if (Identity(pair.Bitcoin, "displayDate") != day || Identity(pair.Ether, "displayDate") != day)
            return Result.WrongDay;

        if (Identity(pair.Bitcoin, "generation") != Identity(pair.Ether, "generation") ||
            Identity(pair.Bitcoin, "transformEpoch") != Identity(pair.Ether, "transformEpoch") ||
            Identity(pair.Bitcoin, "version") != Identity(expected.Responses.Bitcoin, "version") ||
            Identity(pair.Ether, "version") != Identity(expected.Responses.Ether, "version"))
            return Result.MixedRevision;

        // This fixture freezes request epoch and observation time for both paths.
        return Hash(pair.Bitcoin) == expected.BitcoinHash && Hash(pair.Ether) == expected.EtherHash
            ? Result.Accepted : Result.DigestMismatch;

        static string Hash(JsonElement response) => Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(response.GetRawText())));
    }

    private static JsonElement Decode(byte[] bytes)
    {
        using var document = ResearchSnapshotJson.Parse(bytes);
        return document.RootElement.Clone();
    }

    private static string Identity(JsonElement response, string field) =>
        ResearchSnapshotJson.Text(response.GetProperty("identity"), field);

    private static void CheckFull(JsonElement root, JsonElement reference, string instrument)
    {
        Assert.True(JsonElement.DeepEquals(reference, root));
        Assert.Equal("full", root.GetProperty("type").GetString());
        Assert.Equal(instrument, root.GetProperty("instrument").GetString());
        var candles = root.GetProperty("candles");
        var analytics = root.GetProperty("analytics");
        var classifications = root.GetProperty("classifications");
        Assert.Equal(1000, candles.GetArrayLength());
        Assert.Equal(1000, analytics.GetArrayLength());
        Assert.Equal(1000, classifications.GetArrayLength());
        for (var i = 0; i < 1000; i++)
        {
            // Retain minutes 5 through 1005 inclusive except minute 600.
            var minute = i < 595 ? i + 5 : i + 6;
            var time = ResearchTestDirectory.Start.AddMinutes(minute)
                .ToString("yyyy-MM-dd'T'HH:mm:ss'Z'", CultureInfo.InvariantCulture);
            Assert.Equal(time, candles[i].GetProperty("time").GetString());
            Assert.Equal(minute == 602 ? null : "1.000000000000", candles[i].GetProperty("volume").GetString());
            Assert.Equal(time, analytics[i].GetProperty("time").GetString());
            Assert.Equal(time, classifications[i].GetProperty("time").GetString());
        }

        Assert.Equal("Valid", classifications[999].GetProperty("validity").GetString());
        Assert.Equal(JsonValueKind.String, analytics[999].GetProperty("sma20").ValueKind);
        Assert.NotEmpty(root.GetProperty("events").EnumerateArray());
        Assert.NotEmpty(root.GetProperty("researchUnavailableIntervals").EnumerateArray());
        var gap = Assert.Single(root.GetProperty("marketDataGapIntervals").EnumerateArray());
        Assert.Equal("2026-10-01T10:00:00Z", gap.GetProperty("start").GetString());
        Assert.Equal("2026-10-01T10:01:00Z", gap.GetProperty("end").GetString());
    }

    private static void CheckReprojection(JsonElement previous, JsonElement current)
    {
        foreach (var field in new[] { "generation", "version", "transformEpoch" })
            Assert.Equal(Identity(previous, field), Identity(current, field));

        Assert.NotEqual(previous.GetProperty("candles")[999].GetProperty("close").GetString(),
            current.GetProperty("candles")[999].GetProperty("close").GetString());
    }
}
