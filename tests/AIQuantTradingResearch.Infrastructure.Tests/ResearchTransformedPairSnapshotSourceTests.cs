using System.Net;
using System.Net.Security;
using System.Security.Cryptography.X509Certificates;
using Reader = AIQuantTradingResearch.Worker.ResearchTransformedPairSnapshotSource;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;
using AIQuantTradingResearch.Application.MarketData;
using AIQuantTradingResearch.Infrastructure.Persistence.Sqlite;
using AIQuantTradingResearch.Worker;
using Xunit;
using Exporter = AIQuantTradingResearch.Worker.ResearchTransformedPairExporter;

namespace AIQuantTradingResearch.Infrastructure.Tests;

public sealed class ResearchTransformedPairSnapshotSourceTests
{
    private static readonly DateTimeOffset Now = ResearchTestDirectory.Start.AddDays(3);
    private static readonly string Source = new('a', 40);
    private static readonly string Build = Hash("synthetic build");
    private static readonly string Receipt = Hash("synthetic receipt");
    private static string Hash(string text) => Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(text)));

    private sealed class Clock : TimeProvider
    {
        public DateTimeOffset Utc { get; set; } = Now;
        public override DateTimeOffset GetUtcNow()
        {
            return Utc;
        }
    }

    private sealed class Authority(Exporter.Approval expected) : Exporter.IAuthority
    {
        public Exporter.Approval Resolve(CancellationToken cancellationToken) => expected;
    }

    private sealed class Fixture : IDisposable
    {
        private readonly ResearchTestDirectory directory = new();
        public SqliteResearchStateStore Store { get; }
        public Clock Time { get; } = new();

        public Fixture()
        {
            Store = new SqliteResearchStateStore(directory.Path, true);
            var generation = Store.Read(ResearchInstrument.BtcUsd).Generation;
            Store.ActivateTransform(new(generation, Enumerable.Repeat((byte)1, 32).ToArray(), Guid.NewGuid(), 1), 0);
            ResearchTestDirectory.Commit(Store, new([ResearchTestDirectory.Candle(0)]));
            ResearchTestDirectory.Commit(Store, new([ResearchTestDirectory.Candle(2)]));
            ResearchTestDirectory.Commit(Store,
                new([ResearchTestDirectory.Candle(0, ResearchInstrument.EthUsd)]), ResearchInstrument.EthUsd);
        }

        public (Reader.Head Head, Exporter.Candidate Pair) Capture(Exporter.Predecessor? previous = null)
        {
            var btc = Reference("BTC/USD");
            var eth = Reference("ETH/USD");
            var grant = Expected(btc, eth, previous);
            var floor = new Exporter.Predecessor(grant.Revision, grant.ExpectedManifestSha256, Floor(btc), Floor(eth));
            return (new Reader.Head(grant, floor), new Exporter(Store, new Authority(grant), Time).Prepare());
        }

        public void Revise()
        {
            ResearchTestDirectory.Commit(Store, new([ResearchTestDirectory.Candle(3)]));
            ResearchTestDirectory.Commit(Store, new([ResearchTestDirectory.Candle(1, ResearchInstrument.EthUsd)]),
                ResearchInstrument.EthUsd);
        }

        // Separate Worker path over a quiescent synthetic fixture. Remove dynamic
        // fields from a complete D4 document, without calling exporter helpers.
        public string Reference(string symbol)
        {
            var source = new ResearchSnapshotSource(Store, Time);
            var root = JsonNode.Parse(source.Read(new("1.0", symbol, "27", null)))!.AsObject();
            foreach (string field in new[] { "schemaVersion", "type", "requestEpoch", "observedAt" })
                Assert.True(root.Remove(field));
            var status = root["status"]!.AsObject();
            Assert.True(status.Remove("observedAt"));
            Assert.True(status.Remove("freshness"));
            return root.ToJsonString();
        }

        public void Dispose()
        {
            Store.Dispose();
            directory.Dispose();
        }
    }

    private static Exporter.Floor Floor(string document)
    {
        using var parsed = JsonDocument.Parse(document);
        return new(ResearchSnapshotJson.Identity(parsed.RootElement.GetProperty("identity")), Hash(document));
    }

    // Model a separately held pin. Only the test authority constructs this oracle.
    private static Exporter.Approval Expected(string btc, string eth, Exporter.Predecessor? prior = null) =>
        ExpectedManifest(btc, eth, prior).Approval;

    private static (Exporter.Approval Approval, string Manifest) ExpectedManifest(string btc, string eth, Exporter.Predecessor? prior)
    {
        static JsonObject Entry(string symbol, string name, string document) => new()
        {
            ["instrument"] = symbol,
            ["identity"] = JsonNode.Parse(document)!["identity"]!.DeepClone(),
            ["fileName"] = name,
            ["size"] = Encoding.UTF8.GetByteCount(document),
            ["sha256"] = Hash(document)
        };
        string combined = Hash(btc) + Hash(eth);
        string revision = prior is null ? "1" : "2";
        var manifest = new JsonObject
        {
            ["schema"] = "aiq-r115-t04-transformed/1",
            ["artifactRevision"] = revision,
            ["createdAtUtc"] = "2026-10-04T00:00:00.000000Z",
            ["validThroughUtc"] = "2026-10-04T01:00:00.000000Z",
            ["displayDate"] = "2026-10-04",
            ["producerSource"] = Source,
            ["producerBuild"] = Build,
            ["researchAlgorithm"] = "aiq-r115-research-v1",
            ["transformAlgorithm"] = "aiq-r115-transform-v1",
            ["provenance"] = "synthetic",
            ["eligibilityReceiptSha256"] = Receipt,
            ["predecessorSha256"] = prior?.ManifestSha256,
            ["instruments"] = new JsonArray(Entry("BTC/USD", "btc.json", btc), Entry("ETH/USD", "eth.json", eth)),
            ["pairSha256"] = Convert.ToHexString(SHA256.HashData(Convert.FromHexString(combined)))
        };
        return (new Exporter.Approval(prior is null ? 1 : 2, Now, Now.AddHours(1), Source, Build, "synthetic", Receipt,
            Hash(manifest.ToJsonString()), prior), manifest.ToJsonString());
    }

    private sealed class Trust(Reader.Head initial) : Reader.IAuthority
    {
        public Reader.Head Head { get; set; } = initial;
        public Reader.Head Current(CancellationToken cancellationToken) => Head;
    }

    private const string Key = "offline-test-service-key-12345678";
    private static X509Certificate2 Certificate()
    {
        using var rsa = RSA.Create(2048); var request = new CertificateRequest("CN=localhost", rsa, HashAlgorithmName.SHA256, RSASignaturePadding.Pkcs1);
        var san = new SubjectAlternativeNameBuilder(); san.AddDnsName("localhost"); san.AddIpAddress(IPAddress.Loopback);
        request.CertificateExtensions.Add(san.Build()); request.CertificateExtensions.Add(new X509BasicConstraintsExtension(true, false, 0, true));
        using var issued = request.CreateSelfSigned(DateTimeOffset.UtcNow.AddDays(-1), DateTimeOffset.UtcNow.AddDays(1));
        return X509CertificateLoader.LoadPkcs12(issued.Export(X509ContentType.Pfx), null);
    }
    private static HttpClient Client(string url, X509Certificate2 certificate)
    {
        var handler = new HttpClientHandler { UseProxy = false, AllowAutoRedirect = false };
        handler.ServerCertificateCustomValidationCallback = (_, cert, _, errors) =>
        {
            if (cert is null || (errors & ~SslPolicyErrors.RemoteCertificateChainErrors) != SslPolicyErrors.None) return false;
            using var chain = new X509Chain(); chain.ChainPolicy.TrustMode = X509ChainTrustMode.CustomRootTrust;
            chain.ChainPolicy.CustomTrustStore.Add(certificate); chain.ChainPolicy.RevocationMode = X509RevocationMode.NoCheck;
            return chain.Build(cert);
        };
        return new HttpClient(handler) { BaseAddress = new Uri(url), Timeout = TimeSpan.FromSeconds(5) };
    }
    private static StringContent Body(string instrument = "BTC/USD", string epoch = "1", JsonElement? identity = null) =>
        new(JsonSerializer.Serialize(new { schemaVersion = "1.0", instrument, requestEpoch = epoch, knownIdentity = identity }), Encoding.UTF8, "application/json");

    private static async Task Exercise(Reader reader, Func<HttpClient, Task> check)
    {
        using var certificate = Certificate();
        await using var app = ResearchSnapshotEndpoint.CreateTransformed(reader, Key, certificate);
        await app.StartAsync();
        using var client = Client(app.Urls.Single(), certificate);
        client.DefaultRequestHeaders.Add("X-API-Key", Key);
        await check(client);
    }

    private static async Task Error(HttpClient client, string symbol, string code, HttpStatusCode expected = HttpStatusCode.ServiceUnavailable)
    {
        using var body = Body(symbol);
        using var response = await client.PostAsync("/v1/research/snapshot", body);
        Assert.Equal(expected, response.StatusCode);
        using var doc = JsonDocument.Parse(await response.Content.ReadAsByteArrayAsync());
        Assert.Equal(code, doc.RootElement.GetProperty("error").GetProperty("code").GetString());
        Assert.False(doc.RootElement.TryGetProperty("candles", out _));
    }

    private static async Task<JsonElement> Compare(HttpClient client, Fixture f, string symbol,
        string epoch, string type, JsonElement? known = null)
    {
        using var body = Body(symbol, epoch, known);
        var request = ResearchSnapshotJson.Request(await body.ReadAsByteArrayAsync());
        var expected = new ResearchSnapshotSource(f.Store, f.Time).Read(request);
        using var response = await client.PostAsync("/v1/research/snapshot", body);
        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        var actual = await response.Content.ReadAsByteArrayAsync();
        Assert.Equal(expected, actual);
        using var doc = JsonDocument.Parse(actual);
        Assert.Equal(type, doc.RootElement.GetProperty("type").GetString());
        return doc.RootElement.GetProperty("identity").Clone();
    }

    private static void Load(Reader reader, Exporter.Candidate pair) =>
        reader.Activate(pair.Manifest, pair.Bitcoin, pair.Ether);

    [Fact]
    public async Task AuthenticatedPairMatchesWorkerAcrossUnchangedAndRevisedReads()
    {
        using var f = new Fixture();
        var first = f.Capture();
        var trust = new Trust(first.Head);
        var reader = new Reader(trust, f.Time);
        await Exercise(reader, async client =>
        {
            await Error(client, "BTC/USD", "DATASET_NOT_READY");
            Load(reader, first.Pair);
            client.DefaultRequestHeaders.Remove("X-API-Key");
            client.DefaultRequestHeaders.Add("X-API-Key", "invalid-synthetic-key");
            await Error(client, "ETH/USD", "UNAUTHORIZED", HttpStatusCode.Unauthorized);
            client.DefaultRequestHeaders.Remove("X-API-Key");
            client.DefaultRequestHeaders.Add("X-API-Key", Key);
            var btc = await Compare(client, f, "BTC/USD", "7", "full");
            var eth = await Compare(client, f, "ETH/USD", "8", "full");
            f.Time.Utc = Now.AddMinutes(4);
            await Compare(client, f, "BTC/USD", "9", "unchanged", btc);
            await Compare(client, f, "ETH/USD", "10", "unchanged", eth);
            f.Revise();
            var second = f.Capture(first.Head.Floor);
            trust.Head = second.Head;
            await Error(client, "ETH/USD", "DATA_UNAVAILABLE");
            Load(reader, second.Pair);
            await Compare(client, f, "BTC/USD", "11", "full", btc);
            await Compare(client, f, "ETH/USD", "12", "full", eth);
        });
    }

    [Fact]
    public async Task MissingSubstitutedTamperedAndMixedInputsWithdrawBothSymbols()
    {
        using var f = new Fixture();
        var first = f.Capture();
        f.Revise();
        var (head, pair) = f.Capture(first.Head.Floor);
        var trust = new Trust(head);
        var reader = new Reader(trust, f.Time);
        await Exercise(reader, async client =>
        {
            foreach (var bad in new Action[]
            {
                () => reader.Activate("", pair.Bitcoin, pair.Ether),
                () => reader.Activate(pair.Manifest + " ", pair.Bitcoin, pair.Ether),
                () => reader.Activate(pair.Manifest, pair.Bitcoin.Replace("Protected", "Corrupted", StringComparison.Ordinal), pair.Ether),
                () => reader.Activate(pair.Manifest, pair.Bitcoin, first.Pair.Ether),
                () => reader.Activate(pair.Manifest, first.Pair.Bitcoin, pair.Ether),
                () => reader.Activate(pair.Manifest, pair.Ether, pair.Bitcoin)
            })
            {
                Load(reader, pair);
                Assert.Throws<ResearchSnapshotException>(bad);
                await Error(client, "BTC/USD", "DATASET_NOT_READY");
                await Error(client, "ETH/USD", "DATASET_NOT_READY");
            }
        });
        foreach (var bad in new[]
        {
            head with { Approval = head.Approval with { EligibilityReceiptSha256 = Hash("substitute") } },
            head with { Approval = head.Approval with { ExpectedManifestSha256 = Hash("wrong") } },
            head with { Floor = head.Floor with { Ether = first.Head.Floor.Ether } },
            head with { Floor = null! }
        })
            Assert.Throws<ResearchSnapshotException>(() => Load(new Reader(new Trust(bad), f.Time), pair));
    }

    [Fact]
    public async Task AuthorityFloorRejectsReplayRestartAndPollOnlyDrift()
    {
        using var f = new Fixture();
        var first = f.Capture();
        var trust = new Trust(first.Head);
        var reader = new Reader(trust, f.Time);
        Load(reader, first.Pair);
        var old = first.Head.Floor;
        f.Store.Commit(new(ResearchInstrument.BtcUsd, Now.AddMinutes(-1), TimeSpan.Zero),
            new([ResearchTestDirectory.Candle(2)]), Guid.Parse(old.Bitcoin.Identity.Generation), 2);
        var poll = f.Capture();
        Assert.Equal(old.Bitcoin.Identity, poll.Head.Floor.Bitcoin.Identity);
        Assert.NotEqual(old.Bitcoin.ProjectionSha256, poll.Head.Floor.Bitcoin.ProjectionSha256);
        trust.Head = poll.Head;
        await Exercise(reader, async client =>
        {
            await Error(client, "BTC/USD", "DATA_UNAVAILABLE");
            Assert.Throws<ResearchSnapshotException>(() => Load(reader, poll.Pair));
            await Error(client, "ETH/USD", "DATASET_NOT_READY");
        });
        var next = Expected(poll.Pair.Bitcoin, poll.Pair.Ether, old);
        trust.Head = new(next, poll.Head.Floor with { Revision = 2, ManifestSha256 = next.ExpectedManifestSha256 });
        var drift = ExpectedManifest(poll.Pair.Bitcoin, poll.Pair.Ether, old);
        Assert.Throws<ResearchSnapshotException>(() =>
            reader.Activate(drift.Manifest, poll.Pair.Bitcoin, poll.Pair.Ether));
        // A second independent store supplies a genuine successor and a replay after restart.
        using var g = new Fixture();
        var before = g.Capture();
        g.Revise();
        var after = g.Capture(before.Head.Floor);
        var current = new Trust(after.Head);
        var restarted = new Reader(current, g.Time);
        Assert.Throws<ResearchSnapshotException>(() => Load(restarted, before.Pair));
        Load(restarted, after.Pair);
        current.Head = before.Head;
        Assert.Throws<ResearchSnapshotException>(() => Load(restarted, before.Pair));
        await Exercise(restarted, client => Error(client, "BTC/USD", "DATASET_NOT_READY"));
    }

    [Fact]
    public async Task ExpiryMidnightAndClockRegressionFailClosed()
    {
        using var f = new Fixture();
        var (head, pair) = f.Capture();
        foreach (var instant in new[] { Now.AddHours(1), Now.AddDays(1), Now.AddMinutes(1) })
        {
            f.Time.Utc = Now.AddMinutes(2);
            var reader = new Reader(new Trust(head), f.Time);
            Load(reader, pair);
            await Exercise(reader, async client =>
            {
                await Compare(client, f, "BTC/USD", "2", "full");
                f.Time.Utc = instant;
                await Error(client, "ETH/USD", "DATA_UNAVAILABLE");
                await Error(client, "BTC/USD", "DATASET_NOT_READY");
                Assert.Throws<ResearchSnapshotException>(() => Load(reader, pair));
            });
        }
    }

    [Fact]
    public async Task FreshnessChangesAtObservationWithoutChangingIdentity()
    {
        using var f = new Fixture();
        var state = f.Store.Read(ResearchInstrument.BtcUsd);
        int minute = (int)(Now - ResearchTestDirectory.Start).TotalMinutes - 1;
        f.Store.Commit(new(ResearchInstrument.BtcUsd, Now, TimeSpan.Zero),
            new([ResearchTestDirectory.Candle(minute)]), state.Generation, state.Version);
        var (head, pair) = f.Capture();
        var reader = new Reader(new Trust(head), f.Time);
        Load(reader, pair);
        await Exercise(reader, async client =>
        {
            f.Time.Utc = Now.AddSeconds(120);
            var id = await Compare(client, f, "BTC/USD", "17", "full");
            f.Time.Utc = f.Time.Utc.AddTicks(10);
            await Compare(client, f, "BTC/USD", "18", "unchanged", id);
        });
    }

    [Fact]
    public void MatchingDigestsCannotAuthorizeMalformedCollections()
    {
        using var f = new Fixture();
        var pair = f.Capture().Pair;
        JsonObject Original() => JsonNode.Parse(pair.Bitcoin)!.AsObject();

        // Each control gets its own coherent grant, including both projection floors.
        void Check(JsonObject root, bool accept = false)
        {
            var btc = root.ToJsonString();
            var (approval, manifest) = ExpectedManifest(btc, pair.Ether, null);
            var floor = new Exporter.Predecessor(1, approval.ExpectedManifestSha256, Floor(btc), Floor(pair.Ether));
            var reader = new Reader(new Trust(new Reader.Head(approval, floor)), f.Time);
            void Activate() => reader.Activate(manifest, btc, pair.Ether);
            if (accept) Activate();
            else Assert.Throws<ResearchSnapshotException>(Activate);
        }

        foreach (string key in ResearchSnapshotJson.Collections)
        {
            var root = Original();
            root[key]!.AsArray().Add(new JsonObject { ["extra"] = true });
            Check(root);
        }

        const string price = "4000000000.000000000000";
        const string excessive = "4000000000.000000000001";
        const string zero = "0.000000000000";
        const string one = "1.000000000000";
        const string wide = "1000000000000000000000000.000000000000";
        var limits = Original();
        var candle = limits["candles"]![0]!;
        candle["high"] = price;
        candle["volume"] = "1000000000000.000000000000";
        Check(limits, true);
        candle["high"] = excessive;
        Check(limits);
        candle["high"] = price;
        foreach (string volume in new[] { "1000000000000.000000000001", "1000000000001.000000000000", "-" + one })
        {
            candle["volume"] = volume;
            Check(limits);
        }
        candle["volume"] = zero;
        limits["status"]!["lastCommitAt"] = "2000-01-01T00:00:00.000000Z";
        Check(limits, true);
        limits["status"]!["lastCommitAt"] = "1999-12-31T23:59:59.999999Z";
        Check(limits);

        var early = Original();
        early["analytics"]![0]!["sma20"] = one;
        Check(early);
        var first = new Dictionary<string, int>
        {
            ["sma20"] = 20, ["ema20"] = 20, ["bollingerLower"] = 20, ["bollingerMiddle"] = 20,
            ["bollingerUpper"] = 20, ["rsi14"] = 15, ["macd"] = 26, ["macdSignal"] = 34,
            ["macdHistogram"] = 34, ["atr14"] = 14, ["normalizedAtr14"] = 14, ["bollingerWidth"] = 20,
            ["emaSlope5"] = 25
        };
        foreach (var (field, position) in first)
        {
            var root = Original();
            root["events"] = new JsonArray();
            var row = root["analytics"]![0]!;
            var bar = root["candles"]![0]!;
            bar["segmentIndex"] = (position - 1).ToString(System.Globalization.CultureInfo.InvariantCulture);
            row[field] = one;
            Check(root);
            bar["segmentIndex"] = position.ToString(System.Globalization.CultureInfo.InvariantCulture);
            bool large = field is "normalizedAtr14" or "bollingerWidth" or "emaSlope5";
            string maximum = field == "rsi14" ? "100.000000000000" : large ? wide : price;
            row[field] = maximum;
            Check(root, true);
            row[field] = maximum[..^1] + "1";
            Check(root);
            row[field] = "-" + one;
            Check(root, field is not ("rsi14" or "atr14" or "normalizedAtr14" or "bollingerWidth"));
        }

        // The third isolated candle starts C. Relabel every reference to make A,B,A.
        ResearchTestDirectory.Commit(f.Store, new([ResearchTestDirectory.Candle(4)]));
        var repeated = JsonNode.Parse(f.Reference("BTC/USD"))!.AsObject();
        Check(repeated, true);
        var bars = repeated["candles"]!;
        string a = bars[0]!["segment"]!.GetValue<string>();
        string c = bars[2]!["segment"]!.GetValue<string>();
        Assert.NotEqual(a, c);
        Check(JsonNode.Parse(repeated.ToJsonString().Replace(c, a, StringComparison.Ordinal))!.AsObject());

        // Two consecutive retained valid rows, Neutral then Bullish.
        var history = Original();
        var segment = history["candles"]![0]!["segment"]!.GetValue<string>();
        string[] times = ["2026-10-01T00:01:00Z", "2026-10-01T00:02:00Z"];
        for (int i = 0; i < 2; i++)
        {
            var bar = history["candles"]![i]!;
            var indicators = history["analytics"]![i]!;
            var cl = history["classifications"]![i]!;
            bar["time"] = times[i];
            bar["segment"] = segment;
            bar["segmentIndex"] = i == 0 ? "401" : "402";
            indicators["time"] = times[i];
            foreach (string field in first.Keys) indicators[field] = one;
            cl["time"] = times[i];
            cl["segment"] = segment;
            cl["validity"] = "Valid";
            cl["trendScore"] = i == 0 ? 0 : 2;
            cl["trend"] = i == 0 ? "Neutral" : "Bullish";
            cl["regime"] = "Trending";
        }
        history["researchUnavailableIntervals"] = new JsonArray();
        history["marketDataGapIntervals"] = new JsonArray();
        var status = history["status"]!;
        status["research"] = "Ready";
        status["classificationValidity"] = "Valid";
        status["researchAsOfCandleAt"] = times[1];
        JsonObject Transition(int i, string? prior) => new()
        {
            ["time"] = times[i], ["segment"] = segment, ["type"] = "TrendTransition",
            ["previousTrend"] = prior, ["trend"] = i == 0 ? "Neutral" : "Bullish", ["regime"] = "Trending"
        };
        var initial = Transition(0, null);
        var change = Transition(1, "Neutral");
        history["events"] = new JsonArray(initial, change);
        Check(history, true);
        foreach (string? wrong in new string?[] { null, "Bullish", "Bearish" })
        {
            change["previousTrend"] = wrong;
            Check(history);
        }
        change["previousTrend"] = "Neutral";
        initial["previousTrend"] = "Bearish";
        Check(history);
        history["candles"]![0]!["segmentIndex"] = "402";
        history["candles"]![1]!["segmentIndex"] = "403";
        Check(history, true);
        initial["previousTrend"] = null;
        Check(history);
    }
}
