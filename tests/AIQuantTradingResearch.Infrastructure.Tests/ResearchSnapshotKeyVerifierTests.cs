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
using Xunit;
using Exporter = AIQuantTradingResearch.Worker.ResearchTransformedPairExporter;
using Reader = AIQuantTradingResearch.Worker.ResearchTransformedPairSnapshotSource;

namespace AIQuantTradingResearch.Infrastructure.Tests;

public sealed class ResearchSnapshotKeyVerifierTests : IDisposable
{
    private static readonly DateTimeOffset Now = ResearchTestDirectory.Start.AddDays(3);
    private const string Active = "synthetic-active-rotation-key";
    private const string Previous = "synthetic-previous-rotation-key";
    private const string Other = "different-environment-synthetic-key";
    private const string Route = "/v1/research/snapshot";

    private sealed class Clock : TimeProvider
    {
        public DateTimeOffset Utc { get; set; } = Now;
        public long Timestamp { get; set; }
        public bool Unavailable { get; set; }
        public override long TimestampFrequency => TimeSpan.TicksPerSecond;
        public override long GetTimestamp() => Timestamp;
        public override DateTimeOffset GetUtcNow() => Unavailable ? throw new InvalidOperationException() : Utc;

        public void Set(int wallSeconds, int elapsedSeconds)
        {
            Utc = Now.AddSeconds(wallSeconds);
            Timestamp = TimeSpan.FromSeconds(elapsedSeconds).Ticks;
        }
    }

    private sealed class Trust(Reader.Head head) : Reader.IAuthority
    {
        public Reader.Head Current(CancellationToken cancellationToken) => head;
    }

    private readonly ResearchTestDirectory directory = new();
    private readonly X509Certificate2 certificate = Certificate();
    private readonly SqliteResearchStateStore store;
    private readonly ResearchSnapshotSource original;
    private readonly Reader transformed;

    public ResearchSnapshotKeyVerifierTests()
    {
        // Keep data time fixed. Only the authentication clock jumps.
        var dataTime = new Clock();
        store = new SqliteResearchStateStore(directory.Path, true);
        var generation = store.Read(ResearchInstrument.BtcUsd).Generation;
        store.ActivateTransform(new(generation, Enumerable.Repeat((byte)1, 32).ToArray(), Guid.NewGuid(), 1), 0);
        ResearchTestDirectory.Commit(store, new([ResearchTestDirectory.Candle(0)]));
        ResearchTestDirectory.Commit(store,
            new([ResearchTestDirectory.Candle(0, ResearchInstrument.EthUsd)]), ResearchInstrument.EthUsd);
        original = new ResearchSnapshotSource(store, dataTime);
        transformed = ActivatePair(dataTime);
    }

    public void Dispose()
    {
        store.Dispose();
        certificate.Dispose();
        directory.Dispose();
    }

    // Pin a single synthetic pair directly from quiescent Worker full reads.
    private Reader ActivatePair(Clock dataTime)
    {
        static string Hash(string text) => Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(text)));
        (string Text, Exporter.Floor Floor, object Entry) Projection(string instrument, string fileName)
        {
            var root = JsonNode.Parse(original.Read(new("1.0", instrument, "1", null)))!.AsObject();
            foreach (var key in new[] { "schemaVersion", "type", "requestEpoch", "observedAt" })
                Assert.True(root.Remove(key));
            var status = root["status"]!.AsObject();
            Assert.True(status.Remove("observedAt"));
            Assert.True(status.Remove("freshness"));
            var text = root.ToJsonString();
            var identity = JsonSerializer.SerializeToElement(root["identity"]);
            var sha256 = Hash(text);
            return (text, new Exporter.Floor(ResearchSnapshotJson.Identity(identity), sha256),
                new { instrument, identity, fileName, size = Encoding.UTF8.GetByteCount(text), sha256 });
        }

        var btc = Projection("BTC/USD", "btc.json");
        var eth = Projection("ETH/USD", "eth.json");
        var producerSource = new string('a', 40);
        var producerBuild = Hash("synthetic build");
        var eligibilityReceiptSha256 = Hash("synthetic receipt");
        var manifest = JsonSerializer.Serialize(new
        {
            schema = Exporter.Schema, artifactRevision = "1",
            createdAtUtc = ResearchSnapshotTransformer.Observation(Now),
            validThroughUtc = ResearchSnapshotTransformer.Observation(Now.AddHours(1)),
            displayDate = btc.Floor.Identity.DisplayDate, producerSource, producerBuild,
            researchAlgorithm = ResearchSnapshotTransformer.ResearchAlgorithm,
            transformAlgorithm = ResearchTransformConfiguration.Algorithm,
            provenance = "synthetic", eligibilityReceiptSha256, predecessorSha256 = (string?)null,
            instruments = new[] { btc.Entry, eth.Entry },
            pairSha256 = Convert.ToHexString(SHA256.HashData(Convert.FromHexString(
                btc.Floor.ProjectionSha256 + eth.Floor.ProjectionSha256)))
        });
        var approval = new Exporter.Approval(1, Now, Now.AddHours(1), producerSource, producerBuild, "synthetic",
            eligibilityReceiptSha256, Hash(manifest), null);
        var floor = new Exporter.Predecessor(1, Hash(manifest), btc.Floor, eth.Floor);
        var reader = new Reader(new Trust(new Reader.Head(approval, floor)), dataTime);
        reader.Activate(manifest, btc.Text, eth.Text);
        return reader;
    }

    private static X509Certificate2 Certificate()
    {
        using var rsa = RSA.Create(2048);
        var request = new CertificateRequest("CN=localhost", rsa, HashAlgorithmName.SHA256, RSASignaturePadding.Pkcs1);
        var san = new SubjectAlternativeNameBuilder();
        san.AddIpAddress(IPAddress.Loopback);
        request.CertificateExtensions.Add(san.Build());
        request.CertificateExtensions.Add(new X509BasicConstraintsExtension(true, false, 0, true));
        using var issued = request.CreateSelfSigned(DateTimeOffset.UtcNow.AddDays(-1), DateTimeOffset.UtcNow.AddDays(1));
        return X509CertificateLoader.LoadPkcs12(issued.Export(X509ContentType.Pfx), null);
    }

    private bool Trusted(X509Certificate2? peer, SslPolicyErrors errors)
    {
        if (peer is null || (errors & ~SslPolicyErrors.RemoteCertificateChainErrors) != SslPolicyErrors.None) return false;
        using var chain = new X509Chain();
        chain.ChainPolicy.TrustMode = X509ChainTrustMode.CustomRootTrust;
        chain.ChainPolicy.CustomTrustStore.Add(certificate);
        chain.ChainPolicy.RevocationMode = X509RevocationMode.NoCheck;
        return chain.Build(peer);
    }

    private WebApplication Rotate(bool pair, Clock clock, DateTimeOffset? cutoff,
        string? previous = Previous, string active = Active) =>
        pair ? ResearchSnapshotEndpoint.CreateTransformed(transformed, active, certificate, 0, null, null, previous, cutoff, clock)
             : ResearchSnapshotEndpoint.Create(original, active, certificate, 0, null, null, previous, cutoff, clock);

    private async Task Serve(WebApplication application, Func<HttpClient, Task> check)
    {
        await using var app = application;
        await app.StartAsync();
        try
        {
            var address = new Uri(app.Urls.Single());
            Assert.Equal("https", address.Scheme);
            Assert.Equal("127.0.0.1", address.Host);
            var handler = new HttpClientHandler { UseProxy = false, AllowAutoRedirect = false };
            handler.ServerCertificateCustomValidationCallback = (_, peer, _, errors) => Trusted(peer, errors);
            using var client = new HttpClient(handler) { BaseAddress = address, Timeout = TimeSpan.FromSeconds(5) };
            await check(client);
        }
        finally { await app.StopAsync(); }
    }

    private static void NoKeys(string text)
    {
        foreach (var key in new[] { Active, Previous, Other })
            Assert.False(text.Contains(key, StringComparison.Ordinal));
    }

    private async Task Read(HttpClient client, string? key, bool allowed, string symbol = "BTC/USD")
    {
        using var request = new HttpRequestMessage(HttpMethod.Post, Route);
        if (key is not null) request.Headers.Add("X-API-Key", key);
        var body = new { schemaVersion = "1.0", instrument = symbol, requestEpoch = "1", knownIdentity = (object?)null };
        request.Content = new StringContent(JsonSerializer.Serialize(body), Encoding.UTF8, "application/json");
        using var response = await client.SendAsync(request);
        Assert.Equal(allowed ? HttpStatusCode.OK : HttpStatusCode.Unauthorized, response.StatusCode);
        var bytes = await response.Content.ReadAsByteArrayAsync();
        NoKeys(response.Headers.ToString() + response.Content.Headers + Encoding.UTF8.GetString(bytes));
        using var doc = JsonDocument.Parse(bytes);
        var root = doc.RootElement;
        if (allowed)
        {
            Assert.Equal("full", root.GetProperty("type").GetString());
            Assert.Equal(original.Read(new("1.0", symbol, "1", null)), bytes);
            return;
        }
        Assert.Equal("error", root.GetProperty("type").GetString());
        Assert.Equal(JsonValueKind.Null, root.GetProperty("instrument").ValueKind);
        Assert.Equal(JsonValueKind.Null, root.GetProperty("requestEpoch").ValueKind);
        Assert.False(root.TryGetProperty("candles", out _));
        var error = root.GetProperty("error");
        Assert.Equal("UNAUTHORIZED", error.GetProperty("code").GetString());
        Assert.Equal("Request unavailable.", error.GetProperty("message").GetString());
    }

    private async Task DuplicateHeaders(Uri address)
    {
        // HttpClient can fold repeated fields. Exercise two actual HTTP/1.1 lines.
        using var deadline = new CancellationTokenSource(TimeSpan.FromSeconds(5));
        using var socket = new TcpClient();
        await socket.ConnectAsync(IPAddress.Loopback, address.Port, deadline.Token);
        using var tls = new SslStream(socket.GetStream(), false,
            (_, peer, _, errors) => Trusted(peer as X509Certificate2, errors));
        await tls.AuthenticateAsClientAsync(new SslClientAuthenticationOptions { TargetHost = address.Host }, deadline.Token);
        var request = $"POST {Route} HTTP/1.1\r\nHost: {address.Authority}\r\n" +
            $"X-API-Key: {Active}\r\nX-API-Key: {Previous}\r\nContent-Length: 0\r\nConnection: close\r\n\r\n";
        await tls.WriteAsync(Encoding.ASCII.GetBytes(request), deadline.Token);
        using var reader = new StreamReader(tls, Encoding.ASCII);
        var buffer = new char[4096];
        var count = await reader.ReadBlockAsync(buffer.AsMemory(), deadline.Token);
        Assert.InRange(count, 1, buffer.Length - 1);
        var response = new string(buffer, 0, count);
        NoKeys(response);
        Assert.StartsWith("HTTP/1.1 401 ", response);
        Assert.Contains("UNAUTHORIZED", response);
    }

    [Fact]
    public async Task OriginalFactoriesRemainSingleKeyWithPublicLiveness()
    {
        foreach (var pair in new[] { false, true })
        {
            var app = pair ? ResearchSnapshotEndpoint.CreateTransformed(transformed, Active, certificate)
                           : ResearchSnapshotEndpoint.Create(original, Active, certificate);
            await Serve(app, async client =>
            {
                Assert.Equal("Alive", await client.GetStringAsync("/health"));
                await Read(client, Active, true);
                await Read(client, Previous, false);
                await Read(client, null, false);
                await Read(client, "short", false);
                await Read(client, Other, false);
            });
        }
    }

    [Fact]
    public async Task BothFactoriesServeFullReadsOnlyWithinTheExplicitOverlap()
    {
        foreach (var pair in new[] { false, true })
        {
            var clock = new Clock();
            var cutoff = Now.AddSeconds(300);
            await Serve(Rotate(pair, clock, cutoff), async client =>
            {
                await Read(client, Previous, true);
                await Read(client, Active, true, "ETH/USD");
                await DuplicateHeaders(client.BaseAddress!);
                await Read(client, Other, false);
                clock.Utc = cutoff.AddTicks(-1);
                await Read(client, Previous, true, "ETH/USD");
                clock.Utc = cutoff;
                await Read(client, Previous, false);
                await Read(client, Active, true);
                clock.Utc = cutoff.AddTicks(1);
                await Read(client, Previous, false);
                clock.Utc = Now;
                await Read(client, Previous, false);
                await Read(client, Active, true);
            });
        }
    }

    [Fact]
    public async Task ActiveAndWrongAttemptsObserveExpiryBeforeRollback()
    {
        foreach (var pair in new[] { false, true })
        foreach (var observer in new[] { Active, Other })
        {
            var clock = new Clock();
            clock.Set(100, 0);
            await Serve(Rotate(pair, clock, Now.AddSeconds(300)), async client =>
            {
                clock.Set(250, 150);
                await Read(client, Previous, true);
                clock.Set(301, 160);
                await Read(client, observer, observer == Active);
                clock.Set(250, 170);
                await Read(client, Previous, false);
                await Read(client, Active, true);
            });
        }
    }

    [Fact]
    public async Task EitherClockRegressingBelowAnObservedHighPermanentlyRevokesPrevious()
    {
        foreach (var pair in new[] { false, true })
        foreach (var wallRegression in new[] { false, true })
        {
            var clock = new Clock();
            await Serve(Rotate(pair, clock, Now.AddSeconds(60)), async client =>
            {
                clock.Set(10, 10);
                await Read(client, Previous, true);
                clock.Set(30, 30);
                await Read(client, Other, false);
                clock.Set(wallRegression ? 29 : 31, wallRegression ? 31 : 29);
                await Read(client, Active, true);
                clock.Set(32, 32);
                await Read(client, Previous, false);
                await Read(client, Active, true);
            });
        }
    }

    [Fact]
    public async Task RecreatedEndpointsUseOnlyRemainingTimeAndNeverRefreshExpiredCutoff()
    {
        var cutoff = Now.AddSeconds(10);
        foreach (var pair in new[] { false, true })
        {
            await Serve(Rotate(pair, new Clock(), cutoff), client => Read(client, Previous, true));
            var clock = new Clock();
            clock.Set(9, 70);
            await Serve(Rotate(pair, clock, cutoff), async client =>
            {
                // Wall time stalls one second before the original cutoff.
                clock.Timestamp += TimeSpan.TicksPerSecond - 1;
                await Read(client, Previous, true);
                clock.Timestamp++;
                await Read(client, Previous, false);
                await Read(client, Active, true);
            });
            foreach (var start in new[] { cutoff, cutoff.AddTicks(1) })
            {
                var expired = new Clock { Utc = start };
                await Serve(Rotate(pair, expired, cutoff), async client =>
                {
                    await Read(client, Previous, false);
                    expired.Utc = Now;
                    await Read(client, Previous, false);
                    await Read(client, Active, true);
                });
            }
        }
    }

    [Fact]
    public async Task UnavailableOrNegativeTimeDisablesOnlyPrevious()
    {
        foreach (var pair in new[] { false, true })
        foreach (var unavailable in new[] { false, true })
        {
            var clock = new Clock();
            await Serve(Rotate(pair, clock, Now.AddMinutes(1)), async client =>
            {
                await Read(client, Previous, true);
                clock.Unavailable = unavailable;
                clock.Timestamp = unavailable ? 0 : -1;
                await Read(client, Active, true);
                clock.Unavailable = false;
                clock.Set(2, 2);
                await Read(client, Previous, false);
                await Read(client, Active, true);
            });
        }
    }

    [Fact]
    public void InvalidRotationConfigurationFailsBeforeListeningWithoutEcho()
    {
        foreach (var pair in new[] { false, true })
        {
            var cutoff = Now.AddSeconds(1);
            void Invalid(string? prior, DateTimeOffset? until, string active = Active)
            {
                var error = Assert.Throws<ArgumentException>(() => Rotate(pair, new Clock(), until, prior, active));
                Assert.Equal("Research configuration unavailable.", error.Message);
                Assert.Null(error.InnerException);
            }
            Invalid(null, cutoff);
            Invalid(Previous, null);
            Invalid(Active, cutoff);
            Invalid(Active, Now.AddSeconds(-1));
            Invalid(Previous, cutoff.ToOffset(TimeSpan.FromHours(1)));
            Invalid(Previous, Now.AddSeconds(300).AddTicks(1));
            foreach (var bad in new[] { "", new string('x', 15), new string('x', 257), Previous + " ", Active + "é" })
            {
                Invalid(bad, cutoff);
                Invalid(Previous, cutoff, bad);
            }
        }
    }
}
