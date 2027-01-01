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

public sealed class ResearchTransformedPairExporterTests
{
    private static readonly DateTimeOffset Now = ResearchTestDirectory.Start.AddDays(3);
    private static readonly string Source = new('a', 40);
    private static readonly string Build = Hash("synthetic build");
    private static readonly string Receipt = Hash("synthetic receipt");
    private static string Hash(string text) => Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(text)));

    private sealed class Clock : TimeProvider
    {
        public DateTimeOffset Utc { get; set; } = Now;
        public Action? OnRead { get; set; }
        public override DateTimeOffset GetUtcNow()
        {
            OnRead?.Invoke();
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
            Rotate(0);
            ResearchTestDirectory.Commit(Store, new([ResearchTestDirectory.Candle(0)]));
            ResearchTestDirectory.Commit(Store, new([ResearchTestDirectory.Candle(2)]));
            ResearchTestDirectory.Commit(Store,
                new([ResearchTestDirectory.Candle(0, ResearchInstrument.EthUsd)]), ResearchInstrument.EthUsd);
        }

        public void Rotate(long previous)
        {
            var generation = Store.Read(ResearchInstrument.BtcUsd).Generation;
            Store.ActivateTransform(new(generation, Enumerable.Repeat((byte)(previous + 1), 32).ToArray(),
                Guid.NewGuid(), previous + 1), previous);
        }

        public Exporter.Candidate Prepare(Exporter.Approval grant, CancellationToken token = default) =>
            new Exporter(Store, new Authority(grant), Time).Prepare(token);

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
    private static Exporter.Approval Expected(string btc, string eth, Exporter.Predecessor? prior = null)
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
        return new(prior is null ? 1 : 2, Now, Now.AddHours(1), Source, Build, "synthetic", Receipt,
            Hash(manifest.ToJsonString()), prior);
    }

    [Fact]
    public void CanonicalDocumentsMatchSeparateWorkerReadsAcrossObservationChanges()
    {
        using var f = new Fixture();
        string btc = f.Reference("BTC/USD"), eth = f.Reference("ETH/USD");
        Assert.NotEqual(Floor(btc).Identity.Version, Floor(eth).Identity.Version);
        var grant = Expected(btc, eth);
        f.Time.Utc = Now.AddMinutes(7);
        var candidate = f.Prepare(grant);
        Assert.Equal(btc, candidate.Bitcoin);
        Assert.Equal(eth, candidate.Ether);
        Assert.Equal(grant.ExpectedManifestSha256, Hash(candidate.Manifest));
        foreach (string document in new[] { btc, eth })
        {
            using var parsed = JsonDocument.Parse(document);
            foreach (string key in ResearchSnapshotJson.Collections)
                Assert.Equal(JsonValueKind.Array, parsed.RootElement.GetProperty(key).ValueKind);
        }
    }

    [Fact]
    public void RejectsMissingOrSubstitutedEvidenceAndProjectionTampering()
    {
        using var f = new Fixture();
        string btc = f.Reference("BTC/USD"), eth = f.Reference("ETH/USD");
        var grant = Expected(btc, eth);
        var changed = JsonNode.Parse(btc)!;
        changed["candles"]![0]!["volume"] = null;
        foreach (var invalid in new[]
        {
            grant with { EligibilityReceiptSha256 = "" },
            grant with { EligibilityReceiptSha256 = Hash("other") },
            grant with { ExpectedManifestSha256 = "" },
            grant with { SourceCommit = new string('b', 40) },
            grant with { BuildSha256 = Hash("wrong") },
            grant with { Provenance = "provider" },
            grant with { Revision = 2 },
            Expected(changed.ToJsonString(), eth), Expected(eth, btc)
        })
            Assert.Throws<ResearchSnapshotException>(() => f.Prepare(invalid));
        Assert.Throws<ArgumentNullException>(() => new Exporter(f.Store, null!));
        Assert.Throws<OperationCanceledException>(() => f.Prepare(grant, new CancellationToken(true)));
    }

    [Fact]
    public void RejectsMixedRevisionAndRollbackOrCollisionDespiteMatchingManifest()
    {
        using var f = new Fixture();
        string btc = f.Reference("BTC/USD"), eth = f.Reference("ETH/USD");
        var grant = Expected(btc, eth);
        var floor = new Exporter.Predecessor(1, grant.ExpectedManifestSha256, Floor(btc), Floor(eth));
        ResearchTestDirectory.Commit(f.Store, new([ResearchTestDirectory.Candle(3)]));
        string revised = f.Reference("BTC/USD");
        ResearchTestDirectory.Commit(f.Store, new([ResearchTestDirectory.Candle(1, ResearchInstrument.EthUsd)]),
            ResearchInstrument.EthUsd);
        Assert.Throws<ResearchSnapshotException>(() => f.Prepare(Expected(revised, eth, floor)));
        string revisedEth = f.Reference("ETH/USD");
        Assert.Throws<ResearchSnapshotException>(() => f.Prepare(Expected(btc, revisedEth, floor)));
        var next = Expected(revised, revisedEth, floor);
        Assert.Equal(revised, f.Prepare(next).Bitcoin);
        var current = Floor(revised);
        foreach (var bad in new[]
        {
            current with { ProjectionSha256 = Hash("collision") },
            current with { Identity = current.Identity with { Version = "99" } },
            current with { Identity = current.Identity with { TransformEpoch = "2" } },
            current with { Identity = current.Identity with { DisplayDate = "2026-10-05" } }
        })
            Assert.Throws<ResearchSnapshotException>(() => f.Prepare(next with { Previous = floor with { Bitcoin = bad } }));
    }

    [Fact]
    public void RejectsPollOnlyDriftAndRotation()
    {
        using var f = new Fixture();
        string btc = f.Reference("BTC/USD"), eth = f.Reference("ETH/USD");
        var grant = Expected(btc, eth);
        var old = Floor(btc);
        f.Store.Commit(new(ResearchInstrument.BtcUsd, Now.AddMinutes(-1), TimeSpan.Zero),
            new([ResearchTestDirectory.Candle(2)]), Guid.Parse(old.Identity.Generation), 2);
        string polled = f.Reference("BTC/USD");
        Assert.Equal(old.Identity, Floor(polled).Identity);
        Assert.NotEqual(btc, polled);
        Assert.Throws<ResearchSnapshotException>(() => f.Prepare(grant));
        var beforeRotation = Expected(polled, eth);
        f.Rotate(1);
        Assert.Throws<ResearchSnapshotException>(() => f.Prepare(beforeRotation));
    }

    [Fact]
    public void ProtectedBracketRejectsInterleavingExpiryClockRegressionAndMidnight()
    {
        using var f = new Fixture();
        var grant = Expected(f.Reference("BTC/USD"), f.Reference("ETH/USD"));
        int reads = 0;
        f.Time.OnRead = () =>
        {
            if (++reads == 3) ResearchTestDirectory.Commit(f.Store, new([ResearchTestDirectory.Candle(3)]));
        };
        Assert.Throws<ResearchUnavailableException>(() => f.Prepare(grant));
        foreach (var time in new[] { Now.AddHours(1), Now.AddDays(1), Now.AddMinutes(1) })
        {
            reads = 0;
            f.Time.Utc = Now.AddMinutes(2);
            f.Time.OnRead = () => { if (++reads == 3) f.Time.Utc = time; };
            Assert.Throws<ResearchSnapshotException>(() => f.Prepare(grant));
        }
        f.Time.OnRead = null;
        f.Time.Utc = Now;
        Assert.Equal(grant.ExpectedManifestSha256, Hash(f.Prepare(grant).Manifest));
    }
}
