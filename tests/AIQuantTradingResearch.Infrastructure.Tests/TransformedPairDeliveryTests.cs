using System.Diagnostics;
using System.Globalization;
using System.Net;
using System.Net.Security;
using System.Net.Sockets;
using System.Security.Cryptography;
using System.Security.Cryptography.X509Certificates;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;
using AIQuantTradingResearch.Application.MarketData;
using AIQuantTradingResearch.Infrastructure.Persistence.Sqlite;
using AIQuantTradingResearch.Worker;
using Microsoft.AspNetCore.Builder;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Http;
using Microsoft.Data.Sqlite;
using Microsoft.Extensions.Logging;
using Xunit;
using Xunit.Abstractions;

namespace AIQuantTradingResearch.Infrastructure.Tests;

public sealed class TransformedPairDeliveryTests(ITestOutputHelper evidence)
{
    private static readonly CultureInfo Inv = CultureInfo.InvariantCulture;
    private static readonly UTF8Encoding Utf8 = new(false, true);
    private static readonly string[] Symbols = ["BTC/USD", "ETH/USD"];
    private static readonly ResearchSnapshotRequest[] Requests =
        [new("1.0", "BTC/USD", "1", null), new("1.0", "ETH/USD", "1", null)];
    private const int TransferLimit = 16 << 20;
    private static string Hash(byte[] bytes) => Convert.ToHexString(SHA256.HashData(bytes));
    private static string Stamp(DateTimeOffset t) => ResearchSnapshotTransformer.Observation(t);
    private sealed class Clock(DateTimeOffset now) : TimeProvider
    {
        public override DateTimeOffset GetUtcNow() => now;
    }

    private sealed record Frozen(int Revision, DateTimeOffset Issued, JsonElement Bitcoin, JsonElement Ether,
        JsonElement BitcoinOracle, JsonElement EtherOracle)
    {
        public JsonElement Expected(int i) => i == 0 ? BitcoinOracle : EtherOracle;
        public string Pin(int i) => Hash(Utf8.GetBytes(Expected(i).GetRawText()));
    }

    private static (Frozen Initial, Frozen Revised) Produce()
    {
        using var directory = new ResearchTestDirectory();
        using var store = new SqliteResearchStateStore(directory.Path, true);
        var generation = store.Read(ResearchInstrument.BtcUsd).Generation;
        store.ActivateTransform(new(generation, Enumerable.Range(0, 32).Select(i => (byte)i).ToArray(),
            Guid.Parse("11111111-1111-4111-8111-111111111111"), 1), 0);
        var now = DateTimeOffset.UtcNow;
        var start = new DateTimeOffset(now.UtcDateTime.Date.AddDays(-2), TimeSpan.Zero);

        // Translate the synthetic window to a completed UTC day. No live inputs.
        CompletedResearchCandle Candle(int minute, ResearchInstrument instrument, decimal close = 100)
        {
            var row = ResearchTestDirectory.Candle(minute, instrument, close);
            return new(instrument, start.AddMinutes(minute), row.Open, row.High, row.Low, row.Close,
                minute == 602 ? null : row.Volume);
        }

        void Commit(ResearchInstrument instrument, IEnumerable<CompletedResearchCandle> rows)
        {
            var prior = store.Read(instrument);
            store.Commit(new(instrument, now, TimeSpan.Zero), new(rows), generation, prior.Version);
        }

        // Sole writer: no commits during capture. Pin each version, not equality between instruments.
        Frozen Capture(int revision)
        {
            var issued = DateTimeOffset.UtcNow;
            var source = new ResearchSnapshotSource(store, new Clock(issued));
            var versions = Requests.Select(r => store.Read(r.ResearchInstrument).Version).ToArray();
            var expected = Requests.Select(r => Decode(source.Read(r))).ToArray();
            var actual = Requests.Select((r, i) => store.UseTransformSnapshot(r.ResearchInstrument, (state, config) =>
            {
                Assert.Equal(generation, state.Generation);
                Assert.Equal(versions[i], state.Version);
                return Decode(ResearchSnapshotTransformer.Project(state, config, r, issued));
            })).ToArray();
            Assert.NotEqual(versions[0], versions[1]);
            for (int i = 0; i < 2; i++)
            {
                Assert.Equal(versions[i], store.Read(Requests[i].ResearchInstrument).Version);
                Assert.True(JsonElement.DeepEquals(expected[i], actual[i]));
                foreach (var name in Tables.Skip(1).Take(3)) Assert.Equal(1000, actual[i].GetProperty(name).GetArrayLength());
                foreach (var name in Tables.Skip(4)) Assert.NotEmpty(actual[i].GetProperty(name).EnumerateArray());
                var gap = Assert.Single(actual[i].GetProperty("marketDataGapIntervals").EnumerateArray());
                Assert.Equal(ResearchSnapshotTransformer.Minute(start.AddMinutes(600)), gap.GetProperty("start").GetString());
                Assert.Equal(ResearchSnapshotTransformer.Minute(start.AddMinutes(601)), gap.GetProperty("end").GetString());
                Assert.Equal(JsonValueKind.Null, actual[i].GetProperty("candles")[596].GetProperty("volume").ValueKind);
                Assert.Equal("1.000000000000", actual[i].GetProperty("candles")[0].GetProperty("volume").GetString());
            }
            return new(revision, issued, actual[0], actual[1], expected[0], expected[1]);
        }

        foreach (var instrument in Enum.GetValues<ResearchInstrument>())
        {
            var initial = Enumerable.Range(0, 401).Select(i => Candle(i, instrument));
            if (instrument == ResearchInstrument.BtcUsd)
            {
                Commit(instrument, initial.Take(400));
                Commit(instrument, initial.Skip(400));
            }
            else Commit(instrument, initial);
            Commit(instrument, Enumerable.Range(401, 605).Where(i => i != 600).Select(i => Candle(i, instrument)));
        }
        var first = Capture(1);
        foreach (var instrument in Enum.GetValues<ResearchInstrument>())
            Commit(instrument, [Candle(601, instrument, 101), Candle(1005, instrument, 104)]);
        var second = Capture(2);
        for (int i = 0; i < 2; i++)
        {
            var oldIdentity = first.Expected(i).GetProperty("identity");
            var newIdentity = second.Expected(i).GetProperty("identity");
            Assert.Equal(oldIdentity.GetProperty("generation").GetString(), newIdentity.GetProperty("generation").GetString());
            Assert.NotEqual(oldIdentity.GetProperty("version").GetString(), newIdentity.GetProperty("version").GetString());
            Assert.NotEqual(first.Expected(i).GetProperty("candles")[999].GetProperty("close").GetString(),
                second.Expected(i).GetProperty("candles")[999].GetProperty("close").GetString());
        }
        return (first, second);
    }

    private static JsonElement Decode(byte[] bytes)
    {
        using var doc = ResearchSnapshotJson.Parse(bytes);
        return doc.RootElement.Clone();
    }

    private static readonly string[] Tables =
        ["metadata", "candles", "analytics", "classifications", "events", "researchUnavailableIntervals", "marketDataGapIntervals"];

    // '?' means nullable. Decimal and counter strings stay exact; only trendScore is a JSON number.
    private static readonly string[][] Columns =
    [
        "generation version displayDate transformEpoch research integrity classificationValidity lastCompletedCandleAt lastSuccessfulProviderPollAt lastCommitAt researchAsOfCandleAt".Split(' '),
        "time segment segmentIndex open high low close volume?".Split(' '),
        "time sma20? ema20? bollingerLower? bollingerMiddle? bollingerUpper? rsi14? macd? macdSignal? macdHistogram? atr14? normalizedAtr14? bollingerWidth? emaSlope5?".Split(' '),
        "time segment validity trendScore? trend? regime?".Split(' '),
        "time segment type previousTrend? trend? regime?".Split(' '),
        ["start", "end"],
        ["start", "end"]
    ];

    private static string Ddl(int index)
    {
        var columns = Columns[index].Select(field => "\"" + field.TrimEnd('?') + "\" " +
            (field == "trendScore?" ? "INTEGER" : "TEXT") + (field.EndsWith('?') ? "" : " NOT NULL"));
        return $"CREATE TABLE {Tables[index]} (symbol TEXT NOT NULL,pos INTEGER NOT NULL," +
            string.Join(",", columns) + ",PRIMARY KEY(symbol,pos)) STRICT, WITHOUT ROWID";
    }

    // Each section starts with BTC, then ETH. No JSON payload, private store or free text is copied.
    private static IEnumerable<object?[]> Rows(Frozen pair, int table)
    {
        foreach (var root in new[] { pair.Bitcoin, pair.Ether })
        {
            var symbol = root.GetProperty("instrument").GetString()!;
            if (table == 0)
            {
                object?[] fields = Columns[0].Select((k, i) => (object?)root.GetProperty(i < 4 ? "identity" : "status")
                    .GetProperty(k).GetString()).ToArray();
                yield return [symbol, 0, .. fields];
                continue;
            }
            int pos = 0;
            foreach (var row in root.GetProperty(Tables[table]).EnumerateArray())
            {
                var fields = new object?[Columns[table].Length + 2];
                fields[0] = symbol;
                fields[1] = pos++;
                for (int i = 0; i < Columns[table].Length; i++)
                {
                    string name = Columns[table][i].TrimEnd('?');
                    var cell = row.GetProperty(name);
                    fields[i + 2] = cell.ValueKind == JsonValueKind.Null ? null :
                        name == "trendScore" ? cell.GetInt32() : cell.GetString();
                }
                yield return fields;
            }
        }
    }

    private static byte[] Csv(Frozen pair)
    {
        var text = new StringBuilder();
        for (int i = 0; i < Tables.Length; i++)
        {
            text.Append("symbol,pos,").AppendJoin(",", Columns[i].Select(k => k.TrimEnd('?'))).Append('\n');
            foreach (var row in Rows(pair, i))
            {
                var fields = row.Select(v => v is null ? "" : Convert.ToString(v, Inv)!).ToArray();
                if (fields.Any(f => f.Any(c => c < '!' || c > '~' || c == ',' || c == '"')))
                    throw new InvalidDataException();
                text.AppendJoin(",", fields).Append('\n');
            }
        }
        return Utf8.GetBytes(text.ToString());
    }

    private static byte[] Sqlite(Frozen pair)
    {
        using var temp = new ResearchTestDirectory();
        Directory.CreateDirectory(temp.Path);
        var path = Path.Combine(temp.Path, "pair.sqlite");
        using (var db = new SqliteConnection(new SqliteConnectionStringBuilder { DataSource = path, Pooling = false }.ToString()))
        {
            db.Open();
            using var cmd = db.CreateCommand();
            cmd.CommandText = "PRAGMA journal_mode=DELETE";
            Assert.Equal("delete", cmd.ExecuteScalar());
            using var tx = db.BeginTransaction();
            cmd.Transaction = tx;
            for (int i = 0; i < Tables.Length; i++)
            {
                cmd.Parameters.Clear();
                cmd.CommandText = Ddl(i);
                cmd.ExecuteNonQuery();
                var names = Enumerable.Range(0, Columns[i].Length + 2).Select(n => "$p" + n.ToString(Inv)).ToArray();
                cmd.CommandText = $"INSERT INTO {Tables[i]} VALUES ({string.Join(",", names)})";
                foreach (var name in names) cmd.Parameters.AddWithValue(name, DBNull.Value);
                foreach (var row in Rows(pair, i))
                {
                    for (int j = 0; j < names.Length; j++) cmd.Parameters[j].Value = row[j] ?? DBNull.Value;
                    Assert.Equal(1, cmd.ExecuteNonQuery());
                }
            }
            tx.Commit();
        }
        Assert.Equal(path, Assert.Single(Directory.EnumerateFileSystemEntries(temp.Path)));
        return File.ReadAllBytes(path);
    }

    private static X509Certificate2 Certificate()
    {
        using var key = ECDsa.Create(ECCurve.NamedCurves.nistP256);
        var request = new CertificateRequest("CN=localhost", key, HashAlgorithmName.SHA256);
        var names = new SubjectAlternativeNameBuilder();
        names.AddIpAddress(IPAddress.Loopback);
        request.CertificateExtensions.Add(names.Build());
        request.CertificateExtensions.Add(new X509EnhancedKeyUsageExtension(
            new OidCollection { new Oid("1.3.6.1.5.5.7.3.1") }, true));
        return request.CreateSelfSigned(DateTimeOffset.UtcNow.AddMinutes(-1), DateTimeOffset.UtcNow.AddMinutes(15));
    }

    private static HttpClient Client(int port, X509Certificate2 trust, int seconds)
    {
        var policy = new X509ChainPolicy
        {
            TrustMode = X509ChainTrustMode.CustomRootTrust, RevocationMode = X509RevocationMode.NoCheck,
            DisableCertificateDownloads = true
        };
        policy.CustomTrustStore.Add(trust);
        return new HttpClient(new SocketsHttpHandler
        {
            UseProxy = false, AllowAutoRedirect = false, UseCookies = false,
            SslOptions = new SslClientAuthenticationOptions { CertificateChainPolicy = policy }
        })
        {
            BaseAddress = new Uri($"https://127.0.0.1:{port}/"), Timeout = TimeSpan.FromSeconds(seconds),
            MaxResponseContentBufferSize = seconds == 2 ? 4 << 20 : 16 << 20
        };
    }

    // One private Unix socket connection per fresh process. The external supervisor
    // must bind only this fixed candidate, isolate it before exec, relay stdin/stdout
    // and append the measured exit frame after reaping. It accepts no launch options.
    // Only the broker may send this frame, after verifying the frozen build hash,
    // enforcing cpu.max <= 0.5 CPU, memory/swap and staging limits, and checking
    // teardown. CPU is the per-process subtree delta, never a reset of the budget.
    public sealed class DeliveryFactAttribute : FactAttribute
    {
        public DeliveryFactAttribute()
        {
            if (string.IsNullOrEmpty(Environment.GetEnvironmentVariable("AIQ_T03_BROKER")))
                Skip = "Requires the separately admitted isolated T03 host.";
        }
    }

    [DeliveryFact]
    public async Task FullPairDelivery()
    {
        var (initial, revised) = Produce(); // Private SQLite disposed before serving.
        var broker = new UnixDomainSocketEndPoint(Environment.GetEnvironmentVariable("AIQ_T03_BROKER")!);
        var transferred = new Dictionary<(string, int), long>();
        using var originCert = Certificate();
        int requests = 0;
        long maxQuery = 0, totalCpu = 0;
        void Count() => Assert.InRange(Interlocked.Increment(ref requests), 1, 64);

        async Task Exercise(string backend, Frozen pair, string scenario)
        {
            string key = Convert.ToHexString(RandomNumberGenerator.GetBytes(32));
            var staged = scenario == "projection" ? pair with { Ether = initial.Ether } : pair;
            byte[] body = backend == "sqlite" ? Sqlite(staged) : Csv(staged);
            if (scenario == "schema") body[0] = (byte)'X';
            var issued = scenario == "expired" ? pair.Issued.AddMinutes(-10) : pair.Issued;
            var manifest = Utf8.GetBytes(FormattableString.Invariant(
                $"T03/1|{backend}|{pair.Revision}|{Stamp(issued)}|{Stamp(issued.AddMinutes(8))}|{body.Length}|{Hash(body)}"));
            var pin = Hash(manifest);
            byte[] wire = scenario == "outage" ? [] : [.. manifest, 10, .. body];
            if (scenario == "tamper") wire[^1] ^= 1;
            Assert.InRange(wire.Length, 0, TransferLimit);
            var id = (backend, pair.Revision);
            transferred[id] = transferred.GetValueOrDefault(id) + wire.Length;
            Assert.InRange(transferred[id], 0L, (long)TransferLimit);

            int pulls = 0;
            var builder = WebApplication.CreateBuilder();
            builder.Logging.ClearProviders();
            builder.WebHost.ConfigureKestrel(k => k.Listen(IPAddress.Loopback, 0, o => o.UseHttps(originCert)));
            await using var origin = builder.Build();
            origin.MapGet("/pair", async (HttpContext context) =>
            {
                Count();
                Assert.Equal(1, Interlocked.Increment(ref pulls));
                Assert.True(context.Request.IsHttps && context.Request.Headers["X-API-Key"].ToString() == key);
                context.Response.StatusCode = scenario == "outage" ? 503 : 200;
                context.Response.ContentLength = wire.Length;
                await context.Response.Body.WriteAsync(wire);
            });
            await origin.StartAsync();
            var port = new Uri(origin.Urls.Single()).Port;
            using var startup = new CancellationTokenSource(TimeSpan.FromSeconds(30));
            var elapsed = Stopwatch.StartNew();
            using var socket = new Socket(AddressFamily.Unix, SocketType.Stream, ProtocolType.Unspecified);
            await socket.ConnectAsync(broker, startup.Token);
            using var pipe = new NetworkStream(socket);
            using var reader = new StreamReader(pipe, Utf8, false, 4096, true);
            using var writer = new StreamWriter(pipe, Utf8, 4096, true) { AutoFlush = true, NewLine = "\n" };
            string control = FormattableString.Invariant(
                $"{port} {Convert.ToBase64String(originCert.RawData)} {key} {pin} {pair.Pin(0)} {pair.Pin(1)}");
            await writer.WriteLineAsync(control.AsMemory(), startup.Token);
            string reply = await reader.ReadLineAsync(startup.Token) ?? throw new EndOfStreamException();
            elapsed.Stop();
            Assert.True(elapsed.Elapsed <= TimeSpan.FromSeconds(30));
            await origin.StopAsync();
            Assert.Equal(1, Volatile.Read(ref pulls));
            async Task Witness(int expectedExit)
            {
                var frame = await reader.ReadLineAsync().WaitAsync(TimeSpan.FromSeconds(5));
                Assert.True(frame is { Length: > 0 and <= 120 });
                var parts = frame!.Split(' ');
                Assert.True(parts.Length == 7 && parts[0] == "exit" && parts[1] == expectedExit.ToString(Inv)
                    && parts[5] == "0" && parts[6] == "verified");
                long cpu = long.Parse(parts[2], NumberStyles.None, Inv);
                long memory = long.Parse(parts[3], NumberStyles.None, Inv);
                long staging = long.Parse(parts[4], NumberStyles.None, Inv);
                Assert.InRange(cpu, 1L, 60_000_000L);
                totalCpu += cpu;
                Assert.InRange(totalCpu, 1L, 60_000_000L);
                Assert.InRange(memory, 1L, 256L << 20);
                Assert.InRange(staging, expectedExit == 0 ? body.LongLength : 0L, 64L << 20);
                evidence.WriteLine($"{backend} cpu_us={cpu} memory_peak={memory} staging_peak={staging} swap=0 cleanup=verified");
            }

            if (scenario != "serve")
            {
                var rejection = reply.Split(' ');
                Assert.True(rejection.Length == 3 && rejection[0] == "reject" && rejection[1] == scenario);
                long rejectedMs = long.Parse(rejection[2], NumberStyles.None, Inv);
                Assert.InRange(rejectedMs, 0L, 10000L);
                await Witness(2);
                evidence.WriteLine($"{backend} rejection={scenario} bytes={wire.Length} transfer_ms={rejectedMs} startup_ms={elapsed.ElapsedMilliseconds}");
                return;
            }

            var ready = reply.Split(' ');
            Assert.True(ready.Length == 6 && ready[0] == "ready");
            using var trust = X509CertificateLoader.LoadCertificate(Convert.FromBase64String(ready[2]));
            using var client = Client(int.Parse(ready[1], Inv), trust, 2);
            long transfer = long.Parse(ready[3], Inv);
            long active = long.Parse(ready[4], Inv);
            Assert.InRange(transfer, 0L, 10000L);
            Assert.InRange(active, transfer, 30000L);
            Assert.Equal(body.LongLength, long.Parse(ready[5], Inv));
            evidence.WriteLine($"{backend} revision={pair.Revision} bytes={wire.Length} staged={body.Length} transfer_ms={transfer} activation_ms={active} startup_ms={elapsed.ElapsedMilliseconds}");

            async Task Query(int i, string mode)
            {
                Count();
                var expected = pair.Expected(i);
                var epoch = requests.ToString(Inv);
                JsonElement? known = mode switch
                {
                    "unchanged" => expected.GetProperty("identity"),
                    "revised" => initial.Expected(i).GetProperty("identity"),
                    _ => null
                };
                using var request = new HttpRequestMessage(HttpMethod.Post, "/v1/research/snapshot");
                request.Headers.Add("X-API-Key", mode == "unauthorized" ? "invalid-test-key" : key);
                request.Content = new StringContent(JsonSerializer.Serialize(new
                {
                    schemaVersion = "1.0", instrument = Symbols[i], requestEpoch = epoch, knownIdentity = known
                }), Utf8, "application/json");
                var before = DateTimeOffset.UtcNow;
                var timer = Stopwatch.StartNew();
                using var response = await client.SendAsync(request);
                var bytes = await response.Content.ReadAsByteArrayAsync();
                timer.Stop();
                var after = DateTimeOffset.UtcNow;
                Assert.True(timer.Elapsed <= TimeSpan.FromSeconds(2));
                maxQuery = Math.Max(maxQuery, timer.ElapsedMilliseconds);
                var actual = Decode(bytes);
                if (mode == "unauthorized")
                {
                    Assert.Equal(HttpStatusCode.Unauthorized, response.StatusCode);
                    Assert.Equal("UNAUTHORIZED", actual.GetProperty("error").GetProperty("code").GetString());
                    Assert.False(actual.TryGetProperty("candles", out _));
                    return;
                }
                Assert.Equal(HttpStatusCode.OK, response.StatusCode);
                var observed = actual.GetProperty("observedAt").GetString()!;
                var at = DateTimeOffset.ParseExact(observed, "yyyy-MM-dd'T'HH:mm:ss.ffffff'Z'", Inv,
                    DateTimeStyles.AssumeUniversal | DateTimeStyles.AdjustToUniversal);
                Assert.InRange(at, before.AddTicks(-9), after);
                Assert.Equal(expected.GetProperty("identity").GetProperty("displayDate").GetString(), observed[..10]);
                // Only request and observation vary. The fixture window remains stale.
                var oracle = JsonNode.Parse(expected.GetRawText())!.AsObject();
                oracle["requestEpoch"] = epoch;
                oracle["observedAt"] = observed;
                oracle["status"]!["observedAt"] = observed;
                if (mode == "unchanged")
                {
                    oracle["type"] = "unchanged";
                    foreach (var name in Tables.Skip(1)) Assert.True(oracle.Remove(name));
                }
                Assert.True(JsonElement.DeepEquals(JsonSerializer.SerializeToElement(oracle), actual));
                evidence.WriteLine($"{backend} instrument={Symbols[i]} mode={mode} ms={timer.ElapsedMilliseconds} bytes={bytes.Length}");
            }

            for (int i = 0; i < 2; i++)
            {
                if (pair.Revision == 1)
                {
                    await Query(i, "cold");
                    for (int n = 0; n < 10; n++) await Query(i, "warm");
                    await Query(i, "unchanged");
                }
                else await Query(i, "revised");
            }
            if (pair.Revision == 1) await Query(0, "unauthorized");
            await writer.WriteLineAsync("stop");
            Assert.True(await reader.ReadLineAsync().WaitAsync(TimeSpan.FromSeconds(5)) == "clean");
            await Witness(0);
        }

        await Exercise("sqlite", initial, "serve");
        await Exercise("sqlite", initial, "tamper");
        await Exercise("csv", initial, "serve"); // Fresh independent delivery after rejection.
        await Exercise("csv", initial, "schema");
        await Exercise("sqlite", revised, "projection");
        await Exercise("sqlite", revised, "serve");
        await Exercise("csv", revised, "serve");
        await Exercise("csv", revised, "expired");
        await Exercise("sqlite", revised, "outage");
        await Exercise("csv", revised, "outage");
        Assert.Equal(64, requests);
        evidence.WriteLine($"T03 synthetic requests={requests} total_cpu_us={totalCpu} max_query_ms={maxQuery} parity=verified PUBLIC_RUNTIME_VERIFIED=False");
    }
}
