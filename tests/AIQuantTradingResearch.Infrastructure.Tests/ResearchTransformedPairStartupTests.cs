using System.Buffers.Binary;
using System.Diagnostics;
using System.Globalization;
using System.Threading.Channels;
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

public sealed class ResearchTransformedPairStartupTests
{
    // Same separate quiescent Worker oracle as the component qualification.
    // The parent computes both approvals before launching any serving process.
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

        public Revision Capture(Exporter.Predecessor? previous = null)
        {
            var btc = Reference("BTC/USD");
            var eth = Reference("ETH/USD");
            var grant = Expected(btc, eth, previous);
            var floor = new Exporter.Predecessor(grant.Revision, grant.ExpectedManifestSha256, Floor(btc), Floor(eth));
            var pair = new Exporter(Store, new Authority(grant), Time).Prepare();
            return new(new Reader.Head(grant, floor), new Documents(pair.Manifest, pair.Bitcoin, pair.Ether));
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
    private static Exporter.Approval Expected(string btc, string eth, Exporter.Predecessor? prior)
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
        return new Exporter.Approval(prior is null ? 1 : 2, Now, Now.AddHours(1), Source, Build, "synthetic", Receipt,
            Hash(manifest.ToJsonString()), prior);
    }

    private const string Mode = "--research-transformed-synthetic-api";
    private sealed record Documents(string Manifest, string Bitcoin, string Ether);
    private sealed record Revision(Reader.Head Head, Documents Pair);

    private static (Revision First, Revision Second) Prepare()
    {
        using var f = new Fixture();
        var first = f.Capture();
        f.Revise();
        var second = f.Capture(first.Head.Floor);
        Assert.NotEqual(first.Head.Floor.Bitcoin, second.Head.Floor.Bitcoin);
        Assert.NotEqual(first.Head.Floor.Ether, second.Head.Floor.Ether);
        return (first, second);
    }

    // Test-owned current head survives child death. The challenge handler receives
    // neither candidate bytes nor candidate-derived selectors.
    private sealed class Controller(Reader.Head initial)
    {
        private volatile Reader.Head head = initial;
        public volatile Reader.Head? AdvanceAfterAnswer;
        public volatile bool Silent;
        public DateTimeOffset Utc { get; set; } = Now;
        public bool Offline { get; set; }
        public bool Contradiction { get; set; }
        public bool WrongChallenge { get; set; }
        public void Advance(Reader.Head next)
        {
            Assert.Equal(head.Floor, next.Approval.Previous);
            Assert.True(next.Floor.Revision > head.Floor.Revision);
            head = next;
        }

        public byte[] Answer(string challenge)
        {
            Reader.Head? current = Offline ? null : Contradiction
                ? head with { Approval = head.Approval with { ExpectedManifestSha256 = Hash("contradiction") } }
                : head;
            if (AdvanceAfterAnswer is { } next)
            {
                AdvanceAfterAnswer = null;
                Advance(next);
            }
            return JsonSerializer.SerializeToUtf8Bytes(new
            {
                Challenge = WrongChallenge ? "unrelated" : challenge, Utc, Head = current
            });
        }
    }

    private sealed class Child : IAsyncDisposable
    {
        private readonly DirectoryInfo sandbox = Directory.CreateTempSubdirectory("t04-");
        private readonly DirectoryInfo cwd;
        private readonly CancellationTokenSource timeout = new(TimeSpan.FromSeconds(30));
        private readonly Channel<string> messages = Channel.CreateBounded<string>(8);
        private readonly byte[] key = RandomNumberGenerator.GetBytes(32);
        private readonly Process process;
        private readonly Task monitor;
        private readonly Task<string> errors;
        private readonly Controller controller;
        private HttpClient? http;
        private bool verified;

        public Child(Controller controller, params string[] arguments)
        {
            this.controller = controller;
            cwd = sandbox.CreateSubdirectory("empty");
            var start = new ProcessStartInfo("dotnet")
            {
                UseShellExecute = false, RedirectStandardInput = true, RedirectStandardOutput = true,
                RedirectStandardError = true, StandardInputEncoding = new UTF8Encoding(false), WorkingDirectory = cwd.FullName
            };
            start.ArgumentList.Add(Path.Combine(AppContext.BaseDirectory, "AIQuantTradingResearch.Worker.dll"));
            if (arguments.Length == 0) start.ArgumentList.Add(Mode);
            foreach (string argument in arguments) start.ArgumentList.Add(argument);
            start.Environment.Clear();
            foreach (var name in new[] { "PATH", "DOTNET_ROOT", "SystemRoot" })
                if (Environment.GetEnvironmentVariable(name) is { } value) start.Environment[name] = value;
            start.Environment["DOTNET_PROCESSOR_COUNT"] = "1";
            start.Environment["DOTNET_EnableDiagnostics"] = "0";
            start.Environment["DOTNET_CLI_TELEMETRY_OPTOUT"] = "1";
            start.Environment["HOME"] = sandbox.FullName;
            start.Environment["TMPDIR"] = sandbox.FullName;
            if (OperatingSystem.IsWindows())
                start.Environment["TEMP"] = start.Environment["TMP"] = sandbox.FullName;
            start.Environment["TZ"] = "UTC";
            try { process = Process.Start(start) ?? throw new InvalidOperationException(); }
            catch { sandbox.Delete(true); timeout.Dispose(); throw; }
            errors = process.StandardError.ReadToEndAsync(timeout.Token);
            monitor = MonitorAsync();
        }

        // Tests await each command or HTTP response before sending the next command.
        // A head reply is sent only while the child is waiting on that operation.
        private async Task Send(char op, params byte[][] frames)
        {
            var input = process.StandardInput.BaseStream;
            await input.WriteAsync(new byte[] { (byte)op }, timeout.Token);
            foreach (var frame in frames)
            {
                byte[] header = new byte[4];
                BinaryPrimitives.WriteInt32BigEndian(header, frame.Length);
                await input.WriteAsync(header, timeout.Token);
                await input.WriteAsync(frame, timeout.Token);
            }
            await input.FlushAsync(timeout.Token);
        }

        private async Task MonitorAsync()
        {
            var challenges = new HashSet<string>();
            try
            {
                while (await process.StandardOutput.ReadLineAsync(timeout.Token) is { } line)
                {
                    Assert.InRange(line.Length, 1, 96);
                    if (line.StartsWith("HEAD ", StringComparison.Ordinal))
                    {
                        string challenge = line[5..];
                        Assert.True(challenge.Length == 32 && challenge.All(char.IsAsciiHexDigitUpper) &&
                            challenges.Add(challenge) && challenges.Count <= 128);
                        if (!controller.Silent) await Send('H', controller.Answer(challenge));
                    }
                    else Assert.True(messages.Writer.TryWrite(line));
                }
            }
            finally { messages.Writer.TryComplete(); }
        }

        public Task Begin() => Send('K', key);

        public async Task Stage(Documents pair)
        {
            await Send('S', Encoding.UTF8.GetBytes(pair.Manifest), Encoding.UTF8.GetBytes(pair.Bitcoin),
                Encoding.UTF8.GetBytes(pair.Ether));
            Assert.Equal("STAGED", await messages.Reader.ReadAsync(timeout.Token));
        }

        public async Task Activate(Documents pair)
        {
            if (http is null) await Begin();
            await Stage(pair);
            await ActivateStaged();
        }

        public async Task ActivateStaged()
        {
            await Send('A');
            string message = await messages.Reader.ReadAsync(timeout.Token);
            if (http is not null) { Assert.Equal("ACTIVE", message); return; }
            var parts = message.Split(' ');
            Assert.True(parts.Length == 3 && parts[0] == "READY" && parts[2].Length == 64);
            int port = int.Parse(parts[1], NumberStyles.None, CultureInfo.InvariantCulture);
            Assert.InRange(port, 1, 65535);
            var handler = new HttpClientHandler { UseProxy = false, AllowAutoRedirect = false };
            handler.ServerCertificateCustomValidationCallback = (_, cert, _, policy) =>
            {
                if (cert is null || (policy & ~SslPolicyErrors.RemoteCertificateChainErrors) != 0 ||
                    cert.GetCertHashString(HashAlgorithmName.SHA256) != parts[2]) return false;
                using var chain = new X509Chain();
                chain.ChainPolicy.TrustMode = X509ChainTrustMode.CustomRootTrust;
                chain.ChainPolicy.CustomTrustStore.Add(cert);
                chain.ChainPolicy.RevocationMode = X509RevocationMode.NoCheck;
                return chain.Build(cert);
            };
            http = new HttpClient(handler)
            {
                BaseAddress = new Uri($"https://127.0.0.1:{port}/"), Timeout = TimeSpan.FromSeconds(6)
            };
        }

        public async Task Check(string symbol, Revision expected, bool unchanged = false, int status = 200)
        {
            var doc = JsonNode.Parse(symbol == "BTC/USD" ? expected.Pair.Bitcoin : expected.Pair.Ether)!.AsObject();
            var request = new { schemaVersion = "1.0", instrument = symbol, requestEpoch = "71",
                knownIdentity = unchanged ? doc["identity"] : null };
            using var content = new StringContent(JsonSerializer.Serialize(request), Encoding.UTF8, "application/json");
            if (status != 401) content.Headers.Add("X-API-Key", Convert.ToHexString(key));
            using var response = await http!.PostAsync("/v1/research/snapshot", content, timeout.Token);
            Assert.Equal(status, (int)response.StatusCode);
            var result = JsonNode.Parse(await response.Content.ReadAsByteArrayAsync(timeout.Token))!.AsObject();
            if (status != 200)
            {
                Assert.Equal("error", result["type"]!.GetValue<string>());
                var code = result["error"]!["code"]!.GetValue<string>();
                if (status == 401) Assert.Equal("UNAUTHORIZED", code);
                else Assert.True(code is "DATA_UNAVAILABLE" or "DATASET_NOT_READY");
                Assert.False(result.ContainsKey("identity"));
                foreach (string field in ResearchSnapshotJson.Collections) Assert.False(result.ContainsKey(field));
                return;
            }
            Assert.Equal(unchanged ? "unchanged" : "full", result["type"]!.GetValue<string>());
            Assert.Equal("71", result["requestEpoch"]!.GetValue<string>());
            Assert.Equal(ResearchSnapshotTransformer.Observation(controller.Utc), result["observedAt"]!.GetValue<string>());
            foreach (string field in new[] { "identity", "instrument", "contract" })
                Assert.True(JsonNode.DeepEquals(doc[field], result[field]));
            foreach (string field in ResearchSnapshotJson.Collections)
                Assert.True(unchanged ? !result.ContainsKey(field) : JsonNode.DeepEquals(doc[field], result[field]));
        }

        public async Task Reject(Documents pair)
        {
            await Begin();
            await Stage(pair);
            await Send('A');
            await Exit("ACTIVATION");
        }

        public async Task InvalidFrame(byte[] bytes)
        {
            await Begin();
            await process.StandardInput.BaseStream.WriteAsync(bytes, timeout.Token);
            process.StandardInput.Close();
            await Exit(bytes[0] == 'A' ? "ACTIVATION" : "CONTROL");
        }

        public async Task Stop()
        {
            await Send('Q');
            await Exit(null);
        }

        public async Task Crash()
        {
            Assert.False(process.HasExited);
            process.Kill(entireProcessTree: true);
            await Exit(null, killed: true);
        }

        public async Task Exit(string? failure, bool killed = false)
        {
            await process.WaitForExitAsync(timeout.Token);
            await monitor;
            Assert.False(messages.Reader.TryRead(out _));
            if (killed) Assert.NotEqual(0, process.ExitCode);
            else Assert.Equal(failure is null ? 0 : 1, process.ExitCode);
            var error = await errors;
            Assert.True(error == (failure is null ? "" :
                "Synthetic transformed API unavailable. stage=" + failure + Environment.NewLine));
            Assert.Empty(cwd.EnumerateFileSystemInfos());
            Assert.DoesNotContain(sandbox.EnumerateFiles("*", SearchOption.AllDirectories),
                file => file.Extension is ".sqlite" or ".sqlite3" or ".db" ||
                    file.Name.EndsWith("-wal", StringComparison.Ordinal) ||
                    file.Name.EndsWith("-journal", StringComparison.Ordinal));
            verified = true;
        }

        public async ValueTask DisposeAsync()
        {
            try
            {
                if (!process.HasExited)
                {
                    process.Kill(entireProcessTree: true);
                    await process.WaitForExitAsync().WaitAsync(TimeSpan.FromSeconds(5));
                }
                if (verified && http is not null)
                    await Assert.ThrowsAsync<HttpRequestException>(() => http.GetAsync("/health"));
            }
            finally
            {
                http?.Dispose();
                process.Dispose();
                timeout.Dispose();
                sandbox.Delete(true);
            }
        }
    }

    [Fact]
    public async Task StandaloneAuthenticatedReadsTrackControllerAcrossAtomicActivation()
    {
        var (first, second) = Prepare();
        var control = new Controller(first.Head);
        await using var child = new Child(control);
        await child.Activate(first.Pair);
        await child.Check("BTC/USD", first, status: 401);
        foreach (string symbol in new[] { "BTC/USD", "ETH/USD" })
        {
            await child.Check(symbol, first);
            await child.Check(symbol, first, unchanged: true);
        }
        await child.Stage(second.Pair);
        await child.Check("BTC/USD", first);
        control.Advance(second.Head);
        await child.Check("BTC/USD", first, status: 503);
        await child.Check("ETH/USD", first, status: 503);
        await child.ActivateStaged();
        foreach (string symbol in new[] { "BTC/USD", "ETH/USD" })
        {
            await child.Check(symbol, second);
            await child.Check(symbol, second, unchanged: true);
        }
        await child.Stop();
    }

    [Fact]
    public async Task HeadAdvanceBetweenReadChecksSuppressesOldResponse()
    {
        var (first, second) = Prepare();
        var control = new Controller(first.Head);
        await using var child = new Child(control);
        await child.Activate(first.Pair);
        await child.Stage(second.Pair);
        control.AdvanceAfterAnswer = second.Head;
        await child.Check("BTC/USD", first, status: 503);
        Assert.Null(control.AdvanceAfterAnswer);
        await child.Check("ETH/USD", first, status: 503);
        await child.ActivateStaged();
        await child.Check("BTC/USD", second);
        await child.Check("ETH/USD", second);
        await child.Stop();
    }

    [Fact]
    public async Task InterruptedStagingRecoversOnlyTheIndependentlyCurrentRevision()
    {
        var (first, second) = Prepare();
        var control = new Controller(first.Head);
        await using (var before = new Child(control))
        {
            await before.Activate(first.Pair);
            await before.Stage(second.Pair);
            await before.Crash();
        }
        await using (var after = new Child(control))
        {
            await after.Activate(first.Pair);
            await after.Check("ETH/USD", first);
            await after.Stage(second.Pair);
            control.Advance(second.Head);
            await after.Crash();
        }
        await using (var replay = new Child(control)) await replay.Reject(first.Pair);
        await using var recovered = new Child(control);
        await recovered.Activate(second.Pair);
        await recovered.Check("BTC/USD", second);
        await recovered.Check("ETH/USD", second);
        await recovered.Stop();
    }

    [Fact]
    public async Task InvalidDocumentsAndSelfConsistentSubstitutionNeverStartServing()
    {
        var (first, second) = Prepare();
        var control = new Controller(first.Head);
        var other = Prepare().First;
        Assert.NotEqual(first.Head.Floor.ManifestSha256, other.Head.Floor.ManifestSha256);
        foreach (var invalid in new[]
        {
            first.Pair with { Manifest = "{" },
            first.Pair with { Bitcoin = first.Pair.Bitcoin + " " },
            first.Pair with { Ether = second.Pair.Ether },
            other.Pair
        })
        {
            await using var child = new Child(control);
            await child.Reject(invalid);
        }
        foreach (byte[] bytes in new byte[][]
        {
            [(byte)'S', 0, 0, 0, 2, (byte)'{'], // truncated
            [(byte)'S', 0, 0, 64, 1], // 16 KiB + 1
            [(byte)'S', 0, 0, 0, 1, 0xff], // invalid UTF-8
            [(byte)'A'] // no staged documents
        })
        {
            await using var child = new Child(control);
            await child.InvalidFrame(bytes);
        }
    }

    [Fact]
    public async Task AuthorityLossContradictionAndSyntheticTimeBoundariesWithdrawBothSymbols()
    {
        var first = Prepare().First;
        foreach (var change in new Action<Controller>[]
        {
            c => c.Offline = true,
            c => c.Silent = true,
            c => c.Contradiction = true,
            c => c.WrongChallenge = true,
            c => c.Utc = Now.AddHours(1),
            c => c.Utc = Now.AddDays(1),
            c => c.Utc = Now.AddTicks(-10)
        })
        {
            var control = new Controller(first.Head);
            await using var child = new Child(control);
            await child.Activate(first.Pair);
            await child.Check("BTC/USD", first);
            change(control);
            await child.Check("BTC/USD", first, status: 503);
            await child.Check("ETH/USD", first, status: 503);
            await child.Stop();
        }
        await using var unavailable = new Child(new Controller(first.Head) { Offline = true });
        await unavailable.Reject(first.Pair);
    }

    [Fact]
    public async Task MixedAndMalformedOptionsRejectBeforeOtherWorkerModes()
    {
        var control = new Controller(Prepare().First.Head);
        foreach (string[] args in new string[][]
        {
            [Mode, "--research-snapshot-api"],
            ["--research-initialize", Mode],
            ["--research-initialize-chart", Mode],
            ["--research-storage-probe", Mode],
            [Mode, "--Worker:Mode=HistoricalQuery"],
            [Mode, Mode],
            [Mode + "=true"],
            ["--research-initialize", "--alias=" + Mode],
            ["--research-snapshot-api", Mode.ToUpperInvariant()],
            ["--research-transformed"]
        })
        {
            await using var child = new Child(control, args);
            await child.Exit("INVOCATION");
        }
    }
}
