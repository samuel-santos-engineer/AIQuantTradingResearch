using System.Globalization;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using AIQuantTradingResearch.Application.MarketData;
using AIQuantTradingResearch.Infrastructure.Persistence.Sqlite;

namespace AIQuantTradingResearch.Worker;

/// <summary>
/// Private preparation only. No transport, activation, file or publication capability.
/// The composition root must supply an independent authority, never artifact metadata.
/// No authority implementation or approved non-synthetic provenance is registered here.
/// </summary>
public sealed class ResearchTransformedPairExporter
{
    public const string Schema = "aiq-r115-t04-transformed/1";

    // Resolve before capture, without disclosing the candidate or any private store value.
    // The authority verifies eligibility, lineage, build, next revision and rollback floor
    // out of band. A digest calculated by this component cannot serve as its own grant.
    public interface IAuthority
    {
        Approval Resolve(CancellationToken cancellationToken);
    }

    public sealed record Floor(ResearchSnapshotIdentity Identity, string ProjectionSha256);
    public sealed record Predecessor(long Revision, string ManifestSha256, Floor Bitcoin, Floor Ether);
    public sealed record Approval(long Revision, DateTimeOffset CreatedAtUtc, DateTimeOffset ValidThroughUtc,
        string SourceCommit, string BuildSha256, string Provenance, string EligibilityReceiptSha256,
        string ExpectedManifestSha256, Predecessor? Previous);

    // Immutable compact JSON strings. File names in the manifest denote logical UTF-8
    // documents (no BOM or trailing newline), not a choice of storage provider.
    public sealed class Candidate
    {
        internal Candidate(string manifest, string bitcoin, string ether) =>
            (Manifest, Bitcoin, Ether) = (manifest, bitcoin, ether);

        public string Manifest { get; }
        public string Bitcoin { get; }
        public string Ether { get; }
    }

    private sealed record Projection(ResearchSnapshotIdentity Identity, string Json, int Size, string Hash);

    private static readonly CultureInfo Inv = CultureInfo.InvariantCulture;
    private static readonly (string Name, string Fields)[] Collections =
    [
        ("candles", "time segment segmentIndex open high low close volume"),
        ("analytics", "time sma20 ema20 bollingerLower bollingerMiddle bollingerUpper rsi14 macd macdSignal macdHistogram atr14 normalizedAtr14 bollingerWidth emaSlope5"),
        ("classifications", "time segment validity trendScore trend regime"),
        ("events", "time segment type previousTrend trend regime"),
        ("researchUnavailableIntervals", "start end"),
        ("marketDataGapIntervals", "start end")
    ];

    private readonly SqliteResearchStateStore store;
    private readonly IAuthority authority;
    private readonly TimeProvider clock;

    public ResearchTransformedPairExporter(SqliteResearchStateStore store, IAuthority authority, TimeProvider? clock = null)
    {
        this.store = store ?? throw new ArgumentNullException(nameof(store));
        this.authority = authority ?? throw new ArgumentNullException(nameof(authority));
        this.clock = clock ?? TimeProvider.System;
    }

    private static void Require(bool condition)
    {
        if (!condition) throw new ResearchSnapshotException("DATA_UNAVAILABLE");
    }

    private static bool Digest(string? value) => value is { Length: 64 } &&
        value.All(char.IsAsciiHexDigitUpper) && value.Any(c => c != '0');

    private static string Hash(byte[] bytes) => Convert.ToHexString(SHA256.HashData(bytes));

    private static void Validate(Approval a)
    {
        Require(a is not null && a.Provenance == "synthetic" && a.Revision > 0 &&
            a.SourceCommit is { Length: 40 } && a.SourceCommit.All(char.IsAsciiHexDigitLower) &&
            a.SourceCommit.Any(c => c != '0') && Digest(a.BuildSha256) && Digest(a.EligibilityReceiptSha256) &&
            Digest(a.ExpectedManifestSha256));
        Require(a.CreatedAtUtc.Offset == TimeSpan.Zero && a.ValidThroughUtc.Offset == TimeSpan.Zero &&
            a.CreatedAtUtc.Year is >= 2000 and <= 2099 && a.CreatedAtUtc.Ticks % 10 == 0 &&
            a.ValidThroughUtc.Ticks % 10 == 0 && a.CreatedAtUtc < a.ValidThroughUtc &&
            a.CreatedAtUtc.Date == a.ValidThroughUtc.Date);
        if (a.Previous is { } previous)
            Require(previous.Revision > 0 && previous.Revision < a.Revision && Digest(previous.ManifestSha256) &&
                previous.Bitcoin is not null && previous.Ether is not null);
        else
            Require(a.Revision == 1);
    }

    private static void CheckFloor(Floor floor, Projection current)
    {
        var old = floor.Identity;
        var id = current.Identity;
        Require(old is not null && Digest(floor.ProjectionSha256) && old.Generation == id.Generation &&
            ResearchSnapshotJson.Date(old.DisplayDate) && string.CompareOrdinal(old.DisplayDate, id.DisplayDate) <= 0 &&
            ResearchSnapshotJson.Counter(old.Version, true) && ResearchSnapshotJson.Counter(old.TransformEpoch, true) &&
            long.Parse(old.Version, Inv) <= long.Parse(id.Version, Inv) &&
            long.Parse(old.TransformEpoch, Inv) <= long.Parse(id.TransformEpoch, Inv));
        Require(old != id || floor.ProjectionSha256 == current.Hash);
    }

    private static void Shared(ResearchSnapshotIdentity btc, ResearchSnapshotIdentity eth) =>
        Require(btc.Generation == eth.Generation && btc.DisplayDate == eth.DisplayDate &&
            btc.TransformEpoch == eth.TransformEpoch);

    public Candidate Prepare(CancellationToken cancellationToken = default)
    {
        cancellationToken.ThrowIfCancellationRequested();
        var approval = authority.Resolve(cancellationToken);
        Validate(approval);
        var last = approval.CreatedAtUtc;
        DateTimeOffset Observe()
        {
            cancellationToken.ThrowIfCancellationRequested();
            var now = clock.GetUtcNow();
            Require(now.Offset == TimeSpan.Zero && now >= last && now < approval.ValidThroughUtc);
            return last = now;
        }

        Observe();
        // The concrete store holds its reentrant writer monitor and sets publication
        // throughout this callback. Ordinary Read validates the chain/witness again;
        // it is not a second UseTransformSnapshot. No writer or D5 activation may
        // intervene. These are distinct transactions, not an atomic two-call API.
        return store.UseTransformSnapshot(ResearchInstrument.BtcUsd, (bitcoin, config) =>
        {
            var ether = store.Read(ResearchInstrument.EthUsd);
            // An authority cannot backdate a candidate ahead of its source evidence.
            Require(bitcoin.LastCommitAt <= approval.CreatedAtUtc && ether.LastCommitAt <= approval.CreatedAtUtc &&
                bitcoin.LastSuccessfulProviderPollAt <= approval.CreatedAtUtc &&
                ether.LastSuccessfulProviderPollAt <= approval.CreatedAtUtc);
            var now = Observe();
            var btc = Project(bitcoin, config, "BTC/USD", now);
            var eth = Project(ether, config, "ETH/USD", now);
            Shared(btc.Identity, eth.Identity);
            if (approval.Previous is { } previous)
            {
                CheckFloor(previous.Bitcoin, btc);
                CheckFloor(previous.Ether, eth);
                Shared(previous.Bitcoin.Identity, previous.Ether.Identity);
            }

            var manifest = Manifest(approval, btc, eth);
            Require(manifest.Length <= 16384 && Hash(manifest) == approval.ExpectedManifestSha256);
            var result = new Candidate(Encoding.UTF8.GetString(manifest), btc.Json, eth.Json);

            // Revalidate both identities and all canonical bytes before leaving the
            // guard. Poll-only status changes can matter even without a version bump.
            var after = Observe();
            Require(Project(store.Read(ResearchInstrument.BtcUsd), config, "BTC/USD", after) == btc);
            Require(Project(store.Read(ResearchInstrument.EthUsd), config, "ETH/USD", after) == eth);
            Observe();
            return result;
        });
    }

    private static Projection Project(ResearchCommittedState state, ResearchTransformConfiguration config,
        string symbol, DateTimeOffset observed)
    {
        Require(state.Integrity == ResearchIntegrity.Protected && state.Version > 0 &&
            state.Candles.Count is > 0 and <= 1000 && state.Checkpoint is not null);
        var request = new ResearchSnapshotRequest("1.0", symbol, "1", null);
        var bytes = ResearchSnapshotTransformer.Project(state, config, request, observed);
        using var doc = ResearchSnapshotJson.Parse(bytes);
        var root = doc.RootElement;
        var identity = root.GetProperty("identity");
        var id = ResearchSnapshotJson.Identity(identity);
        Require(id.Generation == state.Generation.ToString("D") && id.Version == state.Version.ToString(Inv) &&
            id.DisplayDate == observed.ToString("yyyy-MM-dd", Inv) &&
            id.TransformEpoch == config.TransformEpoch.ToString(Inv));
        var contract = root.GetProperty("contract");
        ResearchSnapshotJson.Exact(contract, "researchAlgorithm", "transformAlgorithm", "intervalSeconds");
        Require(contract.GetProperty("researchAlgorithm").GetString() == ResearchSnapshotTransformer.ResearchAlgorithm &&
            contract.GetProperty("transformAlgorithm").GetString() == ResearchTransformConfiguration.Algorithm &&
            contract.GetProperty("intervalSeconds").GetInt32() == 60);
        var status = root.GetProperty("status");
        var fixedStatus = new Dictionary<string, JsonElement>();
        foreach (string key in new[] { "research", "integrity", "classificationValidity", "lastCompletedCandleAt",
                     "lastSuccessfulProviderPollAt", "lastCommitAt", "researchAsOfCandleAt" })
            fixedStatus.Add(key, status.GetProperty(key));

        // Preserve D4 order, decimal strings and explicit nulls. Never materialize
        // private state as JSON. Request epoch, observations and freshness are volatile.
        var output = ResearchSnapshotTransformer.Map(("instrument", symbol), ("identity", identity),
            ("contract", contract), ("status", fixedStatus));
        foreach (var (name, fields) in Collections)
        {
            var rows = root.GetProperty(name);
            int count = rows.GetArrayLength();
            Require(name switch
            {
                "events" => count <= 2 * state.Candles.Count,
                "researchUnavailableIntervals" or "marketDataGapIntervals" => count <= state.Candles.Count,
                _ => count == state.Candles.Count
            });
            var keys = fields.Split(' ');
            foreach (var row in rows.EnumerateArray())
                Require(row.EnumerateObject().Select(p => p.Name).SequenceEqual(keys));
            output.Add(name, rows);
        }
        byte[] canonical = ResearchSnapshotJson.Serialize(output);
        return new(id, Encoding.UTF8.GetString(canonical), canonical.Length, Hash(canonical));
    }

    private static byte[] Manifest(Approval a, Projection btc, Projection eth)
    {
        static object Entry(string instrument, string fileName, Projection p) => new
        {
            instrument,
            identity = new { generation = p.Identity.Generation, version = p.Identity.Version,
                displayDate = p.Identity.DisplayDate, transformEpoch = p.Identity.TransformEpoch },
            fileName, size = p.Size, sha256 = p.Hash
        };
        // BTC then ETH, exactly two raw 32-byte SHA-256 values.
        string pairSha256 = Hash([.. Convert.FromHexString(btc.Hash), .. Convert.FromHexString(eth.Hash)]);
        return ResearchSnapshotJson.Serialize(new
        {
            schema = Schema, artifactRevision = a.Revision.ToString(Inv),
            createdAtUtc = ResearchSnapshotTransformer.Observation(a.CreatedAtUtc),
            validThroughUtc = ResearchSnapshotTransformer.Observation(a.ValidThroughUtc),
            displayDate = btc.Identity.DisplayDate, producerSource = a.SourceCommit, producerBuild = a.BuildSha256,
            researchAlgorithm = ResearchSnapshotTransformer.ResearchAlgorithm,
            transformAlgorithm = ResearchTransformConfiguration.Algorithm,
            provenance = a.Provenance, eligibilityReceiptSha256 = a.EligibilityReceiptSha256,
            predecessorSha256 = a.Previous?.ManifestSha256,
            instruments = new[] { Entry("BTC/USD", "btc.json", btc), Entry("ETH/USD", "eth.json", eth) },
            pairSha256
        });
    }
}
