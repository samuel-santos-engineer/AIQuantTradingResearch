using System.Diagnostics;
using System.Net;
using System.Net.Http.Headers;
using System.Net.Security;
using System.Reflection;
using System.Security.Cryptography;
using System.Security.Cryptography.X509Certificates;
using System.Text;
using System.Text.Json;
using AIQuantTradingResearch.Application.MarketData;
using AIQuantTradingResearch.Infrastructure.Persistence.Sqlite;
using AIQuantTradingResearch.Worker;
using Xunit;
using Microsoft.AspNetCore.Builder;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Http;
using Microsoft.Extensions.Logging;

namespace AIQuantTradingResearch.Infrastructure.Tests;

public sealed class ResearchSnapshotEndpointTests(Xunit.Abstractions.ITestOutputHelper evidence)
{
    [Theory]
    [InlineData("CONFIGURATION", null)]
    [InlineData("TRANSPORT", null)]
    [InlineData("TLS", null)]
    [InlineData("STORAGE", null)]
    [InlineData("LISTENER", null)]
    [InlineData("LISTENER", "0")]
    [InlineData("LISTENER", "65536")]
    [InlineData("LISTENER", "+52731")]
    public async Task StartupFailureReportsOnlyFixedStage(string stage, string? invalidLocalPort)
    {
        using var directory = new ResearchTestDirectory();
        var certificateFile = Path.Combine(Path.GetTempPath(), "aiq-startup-fake-" + Guid.NewGuid().ToString("N") + ".pfx");
        const string sensitive = "fake-sensitive-value-never-disclose";
        try
        {
            var settings = new Dictionary<string, string?>
            {
                ["AIQ_RESEARCH_PRIVATE_DIRECTORY"] = directory.Path,
                ["AIQ_RESEARCH_API_KEY"] = Key,
                ["AIQ_RESEARCH_TRANSPORT"] = "local-https",
                ["AIQ_RESEARCH_TLS_PFX"] = certificateFile
            };
            if (stage == "CONFIGURATION") settings.Remove("AIQ_RESEARCH_PRIVATE_DIRECTORY");
            if (stage == "TRANSPORT") settings["AIQ_RESEARCH_TRANSPORT"] = sensitive;
            if (stage == "TLS") settings["AIQ_RESEARCH_TLS_PFX"] = sensitive;
            if (stage is "STORAGE" or "LISTENER")
            {
                using var rsa = RSA.Create(2048);
                var request = new CertificateRequest("CN=offline-startup-test", rsa, HashAlgorithmName.SHA256, RSASignaturePadding.Pkcs1);
                using var certificate = request.CreateSelfSigned(DateTimeOffset.UtcNow.AddMinutes(-1), DateTimeOffset.UtcNow.AddMinutes(5));
                await File.WriteAllBytesAsync(certificateFile, certificate.Export(X509ContentType.Pfx));
                if (stage == "STORAGE") settings["AIQ_RESEARCH_PRIVATE_DIRECTORY"] = sensitive; // Relative path rejected before store access.
                else if (invalidLocalPort is not null) settings["AIQ_RESEARCH_LOCAL_PORT"] = invalidLocalPort;
                else settings["AIQ_RESEARCH_BIND_ADDRESS"] = sensitive; // Rejected before listener creation.
            }
            using var diagnostics = new StringWriter();
            Assert.Equal(1, await ResearchSnapshotEndpoint.RunAsync(name => settings.GetValueOrDefault(name), diagnostics));
            string[] stages = ["CONFIGURATION", "TRANSPORT", "TLS", "STORAGE", "LISTENER"];
            var expected = stages.Take(Array.IndexOf(stages, stage) + 1)
                .Select(value => "Research snapshot startup. stage=" + value)
                .Append("Research snapshot service unavailable. stage=" + stage);
            Assert.Equal(string.Join(Environment.NewLine, expected) + Environment.NewLine, diagnostics.ToString());
            Assert.DoesNotContain(sensitive, diagnostics.ToString());
            Assert.DoesNotContain(directory.Path, diagnostics.ToString());
            Assert.DoesNotContain(certificateFile, diagnostics.ToString());
            Assert.DoesNotContain(Key, diagnostics.ToString());
        }
        finally { File.Delete(certificateFile); }
    }

    [Fact]
    public async Task StartupConfigurationExceptionDoesNotExposeExceptionText()
    {
        using var diagnostics = new StringWriter();
        Assert.Equal(1, await ResearchSnapshotEndpoint.RunAsync(_ => throw new InvalidOperationException("fake-private-path fake-secret"), diagnostics));
        Assert.Equal("Research snapshot startup. stage=CONFIGURATION" + Environment.NewLine +
            "Research snapshot service unavailable. stage=CONFIGURATION" + Environment.NewLine, diagnostics.ToString());
    }

    [Theory]
    [InlineData(ResearchSnapshotJson.DiagnosticSchema)]
    [InlineData(ResearchSnapshotJson.PropagationDiagnosticSchema)]
    [InlineData(ResearchSnapshotJson.PropagationAggregateDiagnosticSchema)]
    public async Task OptInDiagnosticCorrelatesTheExecutingWorkerWithoutChangingNormalSnapshots(string schema)
    {
        using var cert = Certificate();
        await using var app = ResearchSnapshotEndpoint.Create(null, Key, cert);
        await app.StartAsync();
        using var client = Client(app.Urls.Single(), cert);
        const string challenge = "36d8b432f8be4e51a3944d9a34bba2e8";
        StringContent Diagnostic(string challenge) => new(JsonSerializer.Serialize(new
        {
            schemaVersion = schema, instrument = "ETH/USD", requestEpoch = "37", challenge
        }), Encoding.UTF8, "application/json");

        using var denied = await client.PostAsync("/v1/research/snapshot", Diagnostic(challenge));
        Assert.Equal(HttpStatusCode.Unauthorized, denied.StatusCode);
        var denial = await denied.Content.ReadAsStringAsync();
        Assert.DoesNotContain(challenge, denial);
        Assert.DoesNotContain("moduleVersionId", denial);

        client.DefaultRequestHeaders.Add("X-API-Key", Key);
        using var malformed = await client.PostAsync("/v1/research/snapshot", Diagnostic(challenge.ToUpperInvariant()));
        Assert.Equal(HttpStatusCode.BadRequest, malformed.StatusCode);
        Assert.DoesNotContain("moduleVersionId", await malformed.Content.ReadAsStringAsync());

        using var response = await client.PostAsync("/v1/research/snapshot", Diagnostic(challenge));
        var assembly = typeof(ResearchSnapshotEndpoint).Assembly;
        var revision = assembly.GetCustomAttribute<AssemblyInformationalVersionAttribute>()?.InformationalVersion
            .Split('+').LastOrDefault();
        if (revision is not { Length: 40 } || !revision.All(char.IsAsciiHexDigitLower))
        {
            Assert.Equal(HttpStatusCode.ServiceUnavailable, response.StatusCode);
            Assert.DoesNotContain("moduleVersionId", await response.Content.ReadAsStringAsync());
        }
        else
        {
            Assert.Equal(HttpStatusCode.OK, response.StatusCode);
            Assert.True(response.Headers.CacheControl?.NoStore);
            var payload = await response.Content.ReadAsByteArrayAsync();
            Assert.InRange(payload.Length, 1, 1024);
            using var doc = ResearchSnapshotJson.Parse(payload);
            var body = doc.RootElement;
            ResearchSnapshotJson.Exact(body, "schemaVersion", "type", "instrument", "requestEpoch", "challenge", "build", "storage");
            Assert.Equal(schema, body.GetProperty("schemaVersion").GetString());
            Assert.Equal("startupDiagnostic", body.GetProperty("type").GetString());
            Assert.Equal("ETH/USD", body.GetProperty("instrument").GetString());
            Assert.Equal("37", body.GetProperty("requestEpoch").GetString());
            Assert.Equal(challenge, body.GetProperty("challenge").GetString());
            var build = body.GetProperty("build");
            ResearchSnapshotJson.Exact(build, "revision", "moduleVersionId");
            Assert.Equal(revision, build.GetProperty("revision").GetString());
            var moduleId = assembly.ManifestModule.ModuleVersionId.ToString("D");
            Assert.Equal(moduleId, build.GetProperty("moduleVersionId").GetString());
            var storage = body.GetProperty("storage");
            if (schema is ResearchSnapshotJson.PropagationDiagnosticSchema or ResearchSnapshotJson.PropagationAggregateDiagnosticSchema)
            {
                ResearchSnapshotJson.Exact(storage, "outcome", "reason", "propagation");
                Assert.Equal(JsonValueKind.Null, storage.GetProperty("propagation").ValueKind);
            }
            else ResearchSnapshotJson.Exact(storage, "outcome", "reason");
            Assert.Equal("NOT_OBSERVED", storage.GetProperty("outcome").GetString());
            Assert.Equal(JsonValueKind.Null, storage.GetProperty("reason").ValueKind);
            await using var artifact = File.OpenRead(assembly.Location);
            var digest = Convert.ToHexStringLower(await SHA256.HashDataAsync(artifact));
            evidence.WriteLine($"QUALIFIED_WORKER_BUILD {revision} {moduleId} {digest}");
        }

        using var ordinary = await client.PostAsync("/v1/research/snapshot", Body("ETH/USD", "38"));
        Assert.Equal(HttpStatusCode.ServiceUnavailable, ordinary.StatusCode);
        using var normal = JsonDocument.Parse(await ordinary.Content.ReadAsByteArrayAsync());
        ResearchSnapshotJson.Exact(normal.RootElement, "schemaVersion", "type", "instrument", "requestEpoch", "observedAt", "error");
        Assert.Equal("DATASET_NOT_READY", normal.RootElement.GetProperty("error").GetProperty("code").GetString());
    }

    private const string Key = "offline-test-service-key-12345678";
    private static readonly DateTimeOffset Now = new(2026, 10, 23, 12, 1, 15, TimeSpan.Zero);
    private sealed class Clock : TimeProvider
    {
        public DateTimeOffset Now { get; set; } = ResearchSnapshotEndpointTests.Now;
        public bool Rollover { get; set; }
        public override DateTimeOffset GetUtcNow() { var result = Now; if (Rollover) Now = Now.AddDays(1); return result; }
    }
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
    private static void Provision(SqliteResearchStateStore store) => store.ActivateTransform(new(store.Read(ResearchInstrument.BtcUsd).Generation,
        Enumerable.Range(0, 32).Select(i => (byte)i).ToArray(), Guid.Parse("11111111-1111-4111-8111-111111111111"), 1), 0);
    private static void Seed(SqliteResearchStateStore store)
    {
        foreach (var instrument in Enum.GetValues<ResearchInstrument>())
        {
            var old = store.Read(instrument);
            store.Commit(new(instrument, Now, TimeSpan.Zero), new(Enumerable.Range(0, 401).Select(i => ResearchTestDirectory.Candle(i, instrument))), old.Generation, 0);
        }
    }
    private static Dictionary<string, string?> PlatformSettings() => new()
    {
        ["AIQ_RESEARCH_TRANSPORT"] = "azure-app-service-http",
        ["AIQ_RESEARCH_STORAGE_SCOPE"] = "azure-f1-staging-ephemeral",
        ["AIQ_RESEARCH_ALLOW_NON_DURABLE_STAGING"] = "1",
        ["WEBSITE_SITE_NAME"] = "aiqr115researchstagingwus27f5eabb5",
        ["WEBSITE_HOSTNAME"] = "aiqr115researchstagingwus27f5eabb5.azurewebsites.net",
        ["WEBSITE_INSTANCE_ID"] = "offline-instance",
        ["WEBSITE_ROLE_INSTANCE_ID"] = "0",
        ["AIQ_RESEARCH_PLATFORM_HTTPS_ONLY"] = "1", ["AIQ_RESEARCH_BIND_ADDRESS"] = "0.0.0.0"
    };
    [Theory]
    [InlineData("")]
    [InlineData(".")]
    public void MissingStateDoesNotPermitUnqualifiedDirectory(string directory) =>
        Assert.Throws<ArgumentException>(() => ResearchSnapshotEndpoint.OpenExistingStore(directory));

    [Fact]
    public void MissingDatabaseIsNotCreatedByServiceStartup()
    {
        using var dir = new ResearchTestDirectory();
        using var store = ResearchSnapshotEndpoint.OpenExistingStore(dir.Path);
        Assert.Null(store);
        Assert.False(File.Exists(Path.Combine(dir.Path, "research.sqlite")));
    }

    [Theory]
    [InlineData("BTC/USD")]
    [InlineData("ETH/USD")]
    public async Task MissingDatasetIsAuthenticatedNotReadyWhileHealthIsOnlyAlive(string instrument)
    {
        using var cert = Certificate();
        await using var app = ResearchSnapshotEndpoint.Create(null, Key, cert);
        await app.StartAsync();
        using var client = Client(app.Urls.Single(), cert);
        Assert.Equal("Alive", await client.GetStringAsync("/health"));
        foreach (var invalidKey in new string?[] { null, "fake-incorrect-service-key" })
        {
            if (invalidKey is not null) client.DefaultRequestHeaders.Add("X-API-Key", invalidKey);
            using var denied = await client.PostAsync("/v1/research/snapshot", Body(instrument));
            Assert.Equal(HttpStatusCode.Unauthorized, denied.StatusCode);
            using var denial = JsonDocument.Parse(await denied.Content.ReadAsByteArrayAsync());
            Assert.Equal("UNAUTHORIZED", denial.RootElement.GetProperty("error").GetProperty("code").GetString());
            Assert.Equal(JsonValueKind.Null, denial.RootElement.GetProperty("instrument").ValueKind);
            Assert.Equal(JsonValueKind.Null, denial.RootElement.GetProperty("requestEpoch").ValueKind);
        }
        client.DefaultRequestHeaders.Remove("X-API-Key");
        client.DefaultRequestHeaders.Add("X-API-Key", Key);
        using var missing = await client.PostAsync("/v1/research/snapshot", Body(instrument));
        Assert.Equal(HttpStatusCode.ServiceUnavailable, missing.StatusCode);
        using var error = JsonDocument.Parse(await missing.Content.ReadAsByteArrayAsync());
        Assert.Equal("DATASET_NOT_READY", error.RootElement.GetProperty("error").GetProperty("code").GetString());
        Assert.Equal(instrument, error.RootElement.GetProperty("instrument").GetString());
        Assert.False(error.RootElement.TryGetProperty("candles", out _));
        var ca = Path.Combine(Path.GetTempPath(), "aiq-wp14-ca-" + Guid.NewGuid().ToString("N") + ".pem");
        try
        {
            await File.WriteAllTextAsync(ca, cert.ExportCertificatePem(), new UTF8Encoding(false));
            var script = """
                import sys
                from python.presentation.research_snapshot_client import ResearchSnapshotClient, SnapshotUnavailable
                client = ResearchSnapshotClient(sys.argv[1], sys.argv[2], ca_file=sys.argv[3])
                try:
                    client.fetch(sys.argv[4])
                    raise AssertionError('Missing dataset unexpectedly succeeded')
                except SnapshotUnavailable:
                    pass
                assert client.availability(sys.argv[4]) == 'DatasetMissing'
                assert client.snapshot(sys.argv[4]) is None
                print('HTTPS missing-dataset client PASS')
                """;
            var start = new ProcessStartInfo("python") { UseShellExecute = false, RedirectStandardOutput = true, RedirectStandardError = true, CreateNoWindow = true, WorkingDirectory = FindRoot() };
            foreach (var argument in new[] { "-B", "-c", script, app.Urls.Single(), Key, ca, instrument }) start.ArgumentList.Add(argument);
            using var process = Process.Start(start)!;
            var stdout = process.StandardOutput.ReadToEndAsync(); var stderr = process.StandardError.ReadToEndAsync();
            using var deadline = new CancellationTokenSource(TimeSpan.FromSeconds(15));
            try { await process.WaitForExitAsync(deadline.Token); } catch { process.Kill(true); throw; }
            Assert.True(process.ExitCode == 0, await stderr);
            Assert.Contains("HTTPS missing-dataset client PASS", await stdout);
        }
        finally { File.Delete(ca); }
        using var invalid = await client.PostAsync("/v1/research/snapshot", Body("OTHER/USD"));
        Assert.Equal(HttpStatusCode.UnprocessableEntity, invalid.StatusCode);
        using var tooLarge = await client.PostAsync("/v1/research/snapshot", new StringContent(new string('x', 5000), Encoding.UTF8, "application/json"));
        Assert.Equal(HttpStatusCode.RequestEntityTooLarge, tooLarge.StatusCode);
        await app.StopAsync();
    }

    [Theory]
    [InlineData("AIQ_RESEARCH_TRANSPORT", "http")]
    [InlineData("AIQ_RESEARCH_STORAGE_SCOPE", "local-qualification")]
    [InlineData("AIQ_RESEARCH_ALLOW_NON_DURABLE_STAGING", "0")]
    [InlineData("WEBSITE_SITE_NAME", "other")]
    [InlineData("WEBSITE_HOSTNAME", "other.azurewebsites.net")]
    [InlineData("WEBSITE_INSTANCE_ID", "")]
    [InlineData("WEBSITE_ROLE_INSTANCE_ID", null)]
    [InlineData("WEBSITE_ROLE_INSTANCE_ID", "")]
    [InlineData("WEBSITE_ROLE_INSTANCE_ID", "1")]
    [InlineData("WEBSITE_ROLE_INSTANCE_ID", "opaque-platform-id")]
    [InlineData("AIQ_RESEARCH_PLATFORM_HTTPS_ONLY", "0")]
    [InlineData("AIQ_RESEARCH_BIND_ADDRESS", "127.0.0.1")]
    public void PlatformBackendRejectsUnknownOrIncompleteConfiguration(string name, string? value)
    {
        var settings = PlatformSettings();
        if (value is null)
            settings.Remove(name);
        else
            settings[name] = value;
        Assert.Throws<ArgumentException>(() => ResearchSnapshotTransport.FromSettings(k => settings.GetValueOrDefault(k)));
    }
    [Fact] public void DefaultTransportRequiresPrivateCertificateAndNeverEnablesHttpImplicitly()
    {
        Assert.False(ResearchSnapshotTransport.FromSettings(_ => null).PlatformHttp);
        using var dir = new ResearchTestDirectory(); using var store = dir.Open();
        Assert.Throws<ArgumentException>(() => ResearchSnapshotEndpoint.Create(new(store), Key, null));
    }
    [Theory]
    [InlineData("aiqr115researchstagingwus27f5eabb5", "aiqr115researchstagingwus27f5eabb5.azurewebsites.net", true)]
    [InlineData("aiqr115-parallel-lab-wus2-7f5eabb5", "aiqr115-parallel-lab-wus2-7f5eabb5.azurewebsites.net", false)]
    [InlineData("aiqr115researchstagingwus27f5eabb5", "aiqr115-parallel-lab-wus2-7f5eabb5.azurewebsites.net", false)]
    [InlineData("aiqr115-parallel-lab-wus2-7f5eabb5", "aiqr115researchstagingwus27f5eabb5.azurewebsites.net", false)]
    [InlineData("another-authorized-lab", "another-authorized-lab.azurewebsites.net", false)]
    [InlineData("bad.name", "bad.name.azurewebsites.net", false)]
    [InlineData("-invalid", "-invalid.azurewebsites.net", false)]
    [InlineData("another-authorized-lab", "another-authorized-lab.azurewebsites.net.example.test", false)]
    public void PlatformTransportRequiresExactStagingSiteAndHostname(string siteName, string hostname, bool accepted)
    {
        var settings = PlatformSettings();
        settings["WEBSITE_SITE_NAME"] = siteName;
        settings["WEBSITE_HOSTNAME"] = hostname;

        if (accepted)
            Assert.True(ResearchSnapshotTransport.FromSettings(k => settings.GetValueOrDefault(k)).PlatformHttp);
        else
            Assert.Throws<ArgumentException>(() => ResearchSnapshotTransport.FromSettings(k => settings.GetValueOrDefault(k)));
    }

    [Fact] public async Task ExplicitPlatformBackendPreservesAuthenticationRoutingAndBodyBounds()
    {
        var settings = PlatformSettings(); var mode = ResearchSnapshotTransport.FromSettings(k => settings.GetValueOrDefault(k));
        using var dir = new ResearchTestDirectory(); using var store = new SqliteResearchStateStore(dir.Path, true); Seed(store); Provision(store);
        await using var app = ResearchSnapshotEndpoint.Create(new(store, new Clock()), Key, null, 0, IPAddress.Parse("0.0.0.0"), mode);
        await app.StartAsync(); var port = new Uri(app.Urls.Single()).Port;
        using var client = new HttpClient(new HttpClientHandler { UseProxy = false }) { BaseAddress = new Uri($"http://127.0.0.1:{port}") };
        Assert.Equal("Alive", await client.GetStringAsync("/health"));
        using var denied = await client.PostAsync("/v1/research/snapshot", Body()); Assert.Equal(HttpStatusCode.Unauthorized, denied.StatusCode);
        client.DefaultRequestHeaders.Add("X-API-Key", "wrong-key-long-enough");
        using var wrong = await client.PostAsync("/v1/research/snapshot", Body()); Assert.Equal(HttpStatusCode.Unauthorized, wrong.StatusCode);
        client.DefaultRequestHeaders.Remove("X-API-Key"); client.DefaultRequestHeaders.Add("X-API-Key", Key);
        using var valid = await client.PostAsync("/v1/research/snapshot", Body()); Assert.Equal(HttpStatusCode.OK, valid.StatusCode);
        using var raw = await client.GetAsync("/raw"); Assert.Equal(HttpStatusCode.NotFound, raw.StatusCode);
        using var method = await client.GetAsync("/v1/research/snapshot"); Assert.Equal(HttpStatusCode.MethodNotAllowed, method.StatusCode);
        using var large = await client.PostAsync("/v1/research/snapshot", new StringContent(new string('x', 5000), Encoding.UTF8, "application/json"));
        Assert.Equal(HttpStatusCode.RequestEntityTooLarge, large.StatusCode);
        await app.StopAsync();
    }
    [Theory][InlineData(null)][InlineData("0")][InlineData("1.25")]
    public async Task NullAndNumericVolumeAndPriceAnalyticsReachTheStrictPythonConsumerOverTls(string? volume)
    {
        using var dir=new ResearchTestDirectory();using var store=new SqliteResearchStateStore(dir.Path,true);
        foreach(var instrument in Enum.GetValues<ResearchInstrument>())
        {
            var old=store.Read(instrument);
            var candles=Enumerable.Range(0,401).Select(i=>
            {
                var c=ResearchTestDirectory.Candle(i,instrument);
                return new CompletedResearchCandle(c.Instrument,c.OpenTimeUtc,c.Open,c.High,c.Low,c.Close,volume is null?null:decimal.Parse(volume,System.Globalization.CultureInfo.InvariantCulture));
            });
            store.Commit(new(instrument,Now,TimeSpan.Zero),new(candles),old.Generation,0);
        }
        Provision(store);using var cert=Certificate();
        await using var app=ResearchSnapshotEndpoint.Create(new(store,new Clock()),Key,cert);
        await app.StartAsync();using var client=Client(app.Urls.Single(),cert);client.DefaultRequestHeaders.Add("X-API-Key",Key);
        foreach(var symbol in new[]{"BTC/USD","ETH/USD"})
        {
            using var response=await client.PostAsync("/v1/research/snapshot",Body(symbol));
            Assert.Equal(HttpStatusCode.OK,response.StatusCode);var raw=await response.Content.ReadAsStringAsync();
            using var doc=JsonDocument.Parse(raw);
            var expected=volume is null?null:decimal.Parse(volume,System.Globalization.CultureInfo.InvariantCulture).ToString("F12",System.Globalization.CultureInfo.InvariantCulture);
            Assert.All(doc.RootElement.GetProperty("candles").EnumerateArray(),c=>Assert.Equal(expected,c.GetProperty("volume").GetString()));
            Assert.NotEqual(JsonValueKind.Null,doc.RootElement.GetProperty("analytics")[400].GetProperty("sma20").ValueKind);
            var start=new ProcessStartInfo("python"){UseShellExecute=false,RedirectStandardInput=true,RedirectStandardOutput=true,RedirectStandardError=true,CreateNoWindow=true,WorkingDirectory=FindRoot()};
            foreach(var arg in new[]{"-B","-c","import json,sys; from python.presentation.research_snapshot_client import validate; p=json.load(sys.stdin); validate(p,p['instrument'],1); assert all(r['volume'] == json.loads(sys.argv[1]) for r in p['candles'])"})start.ArgumentList.Add(arg);
            start.ArgumentList.Add(JsonSerializer.Serialize(expected));
            using var child=Process.Start(start)!;await child.StandardInput.WriteAsync(raw);child.StandardInput.Close();
            using var timeout=new CancellationTokenSource(TimeSpan.FromSeconds(10));
            try{await child.WaitForExitAsync(timeout.Token);}catch{if(!child.HasExited)child.Kill(true);throw;}
            Assert.Equal(0,child.ExitCode);Assert.Equal("",await child.StandardError.ReadToEndAsync());Assert.Equal("",await child.StandardOutput.ReadToEndAsync());
        }
        await app.StopAsync();
    }
    [Fact] public async Task RealCommittedCalculatedBtcAndEthFlowThroughTlsAndIndependentPythonClient()
    {
        using var dir = new ResearchTestDirectory(); using var store = new SqliteResearchStateStore(dir.Path, true); Seed(store); Provision(store);
        using var cert = Certificate(); await using var app = ResearchSnapshotEndpoint.Create(new(store, new Clock()), Key, cert);
        await app.StartAsync(); var url = app.Urls.Single(); using var client = Client(url, cert); client.DefaultRequestHeaders.Add("X-API-Key", Key);
        using var response = await client.PostAsync("/v1/research/snapshot", Body()); Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        var raw = await response.Content.ReadAsByteArrayAsync(); using var doc = JsonDocument.Parse(raw);
        Assert.Equal(401, doc.RootElement.GetProperty("candles").GetArrayLength());
        Assert.Equal("91.602434113300", doc.RootElement.GetProperty("analytics")[400].GetProperty("sma20").GetString());
        var text = Encoding.UTF8.GetString(raw);
        foreach (var canary in new[] { Key, Convert.ToBase64String(Enumerable.Range(0, 32).Select(i => (byte)i).ToArray()), "11111111-1111-4111-8111-111111111111", "Checkpoint", "100.000000000000", "keyEpoch", "factor", "\"Provider\"" }) Assert.DoesNotContain(canary, text);
        using var unchanged = await client.PostAsync("/v1/research/snapshot", Body(epoch: "2", identity: doc.RootElement.GetProperty("identity")));
        using var noArrays = JsonDocument.Parse(await unchanged.Content.ReadAsByteArrayAsync());
        Assert.Equal("unchanged", noArrays.RootElement.GetProperty("type").GetString());
        foreach (var name in ResearchSnapshotJson.Collections) Assert.False(noArrays.RootElement.TryGetProperty(name, out _));
        var ca = Path.Combine(Path.GetTempPath(), "aiq-wp05-ca-" + Guid.NewGuid().ToString("N") + ".pem");
        try
        {
            await File.WriteAllTextAsync(ca, cert.ExportCertificatePem(), new UTF8Encoding(false));
            var root = FindRoot(); var start = new ProcessStartInfo("python") { UseShellExecute = false, RedirectStandardOutput = true, RedirectStandardError = true, CreateNoWindow = true, WorkingDirectory = root };
            foreach (var argument in new[] { "-B", Path.Combine(AppContext.BaseDirectory, "PythonIntegrationFixtures", "research_snapshot_reference.py"), root, url, ca, Key }) start.ArgumentList.Add(argument);
            using var process = Process.Start(start)!; var stdout = process.StandardOutput.ReadToEndAsync(); var stderr = process.StandardError.ReadToEndAsync();
            using var deadline = new CancellationTokenSource(TimeSpan.FromSeconds(15));
            try { await process.WaitForExitAsync(deadline.Token); } catch { process.Kill(true); throw; }
            var output = await stdout; evidence.WriteLine(output); Assert.True(process.ExitCode == 0, await stderr); Assert.Contains("BTC/USD full401/unchanged/independent-D5 PASS", output); Assert.Contains("ETH/USD full401/unchanged/independent-D5 PASS", output);
        }
        finally { File.Delete(ca); }
        await app.StopAsync();
    }
    [Fact]
    public void ExportOwnedLinuxQualificationFixture()
    {
        var requested = Environment.GetEnvironmentVariable("AIQ_WP07_EXPORT");
        if (string.IsNullOrEmpty(requested)) return; // Explicit fixture export, never normal startup.
        var root = Path.GetFullPath(requested);
        Assert.StartsWith(Path.GetFullPath(Path.GetTempPath()), root);
        Assert.False(Directory.Exists(root));
        Directory.CreateDirectory(root);
        var privateDirectory = Path.Combine(root, "private");
        using (var store = new SqliteResearchStateStore(privateDirectory, true))
        {
            Provision(store);
            var source = new ResearchSnapshotSource(store, new Clock());
            foreach (var instrument in Enum.GetValues<ResearchInstrument>())
            {
                var state = store.Read(instrument);
                store.Commit(new(instrument, Now, TimeSpan.Zero), new(Enumerable.Range(0, 400).Select(n => ResearchTestDirectory.Candle(n, instrument))), state.Generation, state.Version);
                using var before = JsonDocument.Parse(source.Read(new("1.0", instrument == ResearchInstrument.BtcUsd ? "BTC/USD" : "ETH/USD", "1", null)));
                Assert.Equal("Unavailable", before.RootElement.GetProperty("status").GetProperty("classificationValidity").GetString());
                state = store.Read(instrument);
                store.Commit(new(instrument, Now, TimeSpan.Zero), new([ResearchTestDirectory.Candle(400, instrument)]), state.Generation, state.Version);
                using var after = JsonDocument.Parse(source.Read(new("1.0", instrument == ResearchInstrument.BtcUsd ? "BTC/USD" : "ETH/USD", "2", null)));
                Assert.Equal("Valid", after.RootElement.GetProperty("status").GetProperty("classificationValidity").GetString());
                state = store.Read(instrument);
                store.Commit(new(instrument, Now, TimeSpan.Zero), new(Enumerable.Range(401, 605).Where(n => n != 600).Select(n => ResearchTestDirectory.Candle(n, instrument))), state.Generation, state.Version);
                Assert.Equal(1000, store.Read(instrument).Candles.Count);
            }
        } // Close writer/WAL before exporting; the runtime validates its witness normally.
        // P1 needs the same generation at three real commit boundaries. Clone
        // only after disposal so the initial restart/rollback witness stays intact.
        if (Environment.GetEnvironmentVariable("AIQ_P1_TRANSITIONS") == "1")
        {
            foreach (var phase in new[] { "revised", "expired" })
            {
                var next = Path.Combine(root, phase);
                Directory.CreateDirectory(next);
                foreach (var file in Directory.GetFiles(privateDirectory))
                    File.Copy(file, Path.Combine(next, Path.GetFileName(file)));
                using var candidate = new SqliteResearchStateStore(next, true);
                foreach (var instrument in Enum.GetValues<ResearchInstrument>())
                {
                    var prior = candidate.Read(instrument);
                    var batch = phase == "revised"
                        // Reset from the start of the post-gap segment so all 405
                        // observations participate in the revised classification.
                        ? new[] { ResearchTestDirectory.Candle(601, instrument, 101),
                                  ResearchTestDirectory.Candle(1005, instrument, 104) }.AsEnumerable()
                        : Enumerable.Range(1006, 1001).Where(n => n != 1500)
                            .Select(n => ResearchTestDirectory.Candle(n, instrument, 102));
                    candidate.Commit(new(instrument, Now, TimeSpan.Zero), new(batch), prior.Generation, prior.Version);
                    var committed = candidate.Read(instrument);
                    Assert.Equal(prior.Generation, committed.Generation);
                    Assert.True(committed.Version > prior.Version);
                    Assert.Equal(1000, committed.Candles.Count);
                }
                privateDirectory = next;
            }
        }
        var tls = Path.Combine(root, "tls"); Directory.CreateDirectory(tls);
        using var rsa = RSA.Create(2048);
        var request = new CertificateRequest("CN=wp07-research", rsa, HashAlgorithmName.SHA256, RSASignaturePadding.Pkcs1);
        var san = new SubjectAlternativeNameBuilder(); san.AddDnsName("wp07-research");
        request.CertificateExtensions.Add(san.Build());
        request.CertificateExtensions.Add(new X509BasicConstraintsExtension(true, false, 0, true));
        using var cert = request.CreateSelfSigned(DateTimeOffset.UtcNow.AddMinutes(-5), DateTimeOffset.UtcNow.AddDays(1));
        File.WriteAllBytes(Path.Combine(tls, "server.pfx"), cert.Export(X509ContentType.Pfx));
        File.WriteAllText(Path.Combine(tls, "ca.pem"), cert.ExportCertificatePem() + "\n", new UTF8Encoding(false));
        File.WriteAllText(Path.Combine(root, "service.key"), Convert.ToBase64String(RandomNumberGenerator.GetBytes(32)) + "\n", new UTF8Encoding(false));
        File.WriteAllText(Path.Combine(root, "fixture.json"), "{\"testOnly\":true,\"rowsPerInstrument\":1000,\"readiness400\":false,\"readiness401\":true}\n", new UTF8Encoding(false));
        evidence.WriteLine("Closed offline Linux fixture: both instruments 1000 rows; readiness 400/401 verified; no provider calls.");
    }
    private sealed class BrowserReader(SqliteResearchStateStore initial) : IResearchTransformStateReader
    {
        public SqliteResearchStateStore Current { get; set; } = initial;
        public TResult UseTransformSnapshot<TResult>(ResearchInstrument instrument, Func<ResearchCommittedState, ResearchTransformConfiguration, TResult> callback) =>
            Current.UseTransformSnapshot(instrument, callback);
    }
    [Fact]
    public async Task OwnedBrowserQualificationAgainstRealHttpsSnapshot()
    {
        // Explicit opt-in: ordinary unit test runs never launch a browser.
        var python = Environment.GetEnvironmentVariable("AIQ_WP07_BROWSER_PYTHON");
        if (string.IsNullOrEmpty(python)) return;
        using var dir = new ResearchTestDirectory();
        using var store = new SqliteResearchStateStore(dir.Path, true);
        SeedBrowserStore(store);
        using var cert = Certificate();
        using var alternateDirectory = new ResearchTestDirectory();
        using var alternate = new SqliteResearchStateStore(alternateDirectory.Path, true);
        SeedBrowserStore(alternate);
        foreach (var instrument in Enum.GetValues<ResearchInstrument>())
        {
            var state = alternate.Read(instrument);
            alternate.Commit(new(instrument, Now, TimeSpan.Zero), new([BrowserCandle(400, instrument, close: 104)]), state.Generation, state.Version);
        }
        var reader = new BrowserReader(store);
        var clock = new Clock();
        var app = ResearchSnapshotEndpoint.Create(new(reader, clock), Key, cert);
        await app.StartAsync();
        var endpointPort = new Uri(app.Urls.Single()).Port;
        using var control = new ResearchTestDirectory();
        Directory.CreateDirectory(control.Path);
        var ca = Path.Combine(control.Path, "browser-ca.pem");
        await File.WriteAllTextAsync(ca, cert.ExportCertificatePem(), new UTF8Encoding(false));
        var start = new ProcessStartInfo(python) { UseShellExecute = false, CreateNoWindow = true,
            RedirectStandardOutput = true, RedirectStandardError = true, WorkingDirectory = FindRoot() };
        start.ArgumentList.Add("-B");
        start.ArgumentList.Add(Path.Combine(FindRoot(), "tests", "runtime", "release_1_15", "wp07_browser_qualification.py"));
        start.Environment["AIQ_RESEARCH_BASE_URL"] = app.Urls.Single();
        start.Environment["AIQ_RESEARCH_API_KEY"] = Key;
        start.Environment["AIQ_RESEARCH_CA_FILE"] = ca;
        start.Environment["AIQ_WP07_CONTROL"] = control.Path;
        using var process = Process.Start(start)!;
        var stdout = process.StandardOutput.ReadToEndAsync();
        var stderr = process.StandardError.ReadToEndAsync();
        using var deadline = new CancellationTokenSource(TimeSpan.FromMinutes(5));
        try
        {
            var commandPath = Path.Combine(control.Path, "command.json");
            var ackPath = Path.Combine(control.Path, "ack.json");
            var sequence = 0;
            while (!process.HasExited)
            {
                deadline.Token.ThrowIfCancellationRequested();
                if (File.Exists(commandPath))
                {
                    using var command = JsonDocument.Parse(await File.ReadAllTextAsync(commandPath, deadline.Token));
                    var next = command.RootElement.GetProperty("sequence").GetInt32();
                    if (next > sequence)
                    {
                        var action = command.RootElement.GetProperty("action").GetString();
                        if (action is "correction" or "gap")
                        {
                            foreach (var instrument in Enum.GetValues<ResearchInstrument>())
                            {
                                var state = store.Read(instrument);
                                var candle = BrowserCandle(action == "gap" ? 405 : 400, instrument, close: action == "gap" ? 100 : 101);
                                store.Commit(new(instrument, clock.Now, TimeSpan.Zero), new([candle]), state.Generation, state.Version);
                            }
                        }
                        else if (action == "generation") reader.Current = alternate;
                        else if (action == "day") clock.Now = clock.Now.AddDays(1);
                        else if (action == "epoch")
                            store.ActivateTransform(new(store.Read(ResearchInstrument.BtcUsd).Generation,
                                Enumerable.Repeat((byte)9, 32).ToArray(), Guid.Parse("55555555-5555-4555-8555-555555555555"), 2), 1);
                        else if (action is "offline" or "unauthorized" or "malformed" or "online")
                        {
                            await app.StopAsync();
                            if (action != "offline")
                            {
                                await app.DisposeAsync();
                                if (action == "malformed")
                                {
                                    // Same owned TLS fixture role/port, deliberately invalid transport body.
                                    // This is test fault injection, never an application/admin route.
                                    var builder = WebApplication.CreateSlimBuilder(); builder.Logging.ClearProviders();
                                    builder.WebHost.ConfigureKestrel(o => o.Listen(IPAddress.Loopback, endpointPort, listener => listener.UseHttps(cert)));
                                    app = builder.Build();
                                    app.Run(async context => { context.Response.ContentType = "application/json"; await context.Response.WriteAsync("{"); });
                                }
                                else app = ResearchSnapshotEndpoint.Create(new(reader, clock), action == "unauthorized" ? "wrong-test-service-key-12345678" : Key, cert, endpointPort);
                                await app.StartAsync();
                            }
                        }
                        else throw new InvalidOperationException("Unknown qualification command.");
                        sequence = next;
                        await File.WriteAllTextAsync(ackPath + ".pending", JsonSerializer.Serialize(new { sequence }), new UTF8Encoding(false), deadline.Token);
                        File.Move(ackPath + ".pending", ackPath, true);
                    }
                }
                await Task.Delay(50, deadline.Token);
            }
        }
        catch { if (!process.HasExited) process.Kill(true); throw; }
        finally { await app.DisposeAsync(); }
        evidence.WriteLine(await stdout);
        Assert.True(process.ExitCode == 0, await stderr);
    }
    private static void SeedBrowserStore(SqliteResearchStateStore store)
    {
        foreach (var instrument in Enum.GetValues<ResearchInstrument>())
        {
            var state = store.Read(instrument);
            var candles = Enumerable.Range(0, 401).Select(i => BrowserCandle(i, instrument));
            store.Commit(new(instrument, Now, TimeSpan.Zero), new(candles), state.Generation, state.Version);
        }
        Provision(store);
    }

    private static CompletedResearchCandle BrowserCandle(int minute, ResearchInstrument instrument, decimal close = 100)
    {
        var candle = ResearchTestDirectory.Candle(minute, instrument, close);
        return instrument == ResearchInstrument.BtcUsd ? candle : new(instrument, candle.OpenTimeUtc,
            candle.Open, candle.High, candle.Low, candle.Close, volume: null);
    }

    private static string FindRoot()
    {
        var dir = new DirectoryInfo(AppContext.BaseDirectory);
        while (dir is not null && !File.Exists(Path.Combine(dir.FullName, "AGENTS.md"))) dir = dir.Parent;
        return dir?.FullName ?? throw new InvalidOperationException();
    }
    [Theory] [InlineData(null)] [InlineData("wrong-offline-service-key")]
    public async Task AuthenticationFailsBeforePrivateStateAccess(string? key)
    {
        using var dir = new ResearchTestDirectory(); using var store = dir.Open(); using var cert = Certificate();
        await using var app = ResearchSnapshotEndpoint.Create(new(store, new Clock()), Key, cert); await app.StartAsync();
        using var client = Client(app.Urls.Single(), cert); if (key is not null) client.DefaultRequestHeaders.Add("X-API-Key", key);
        using var response = await client.PostAsync("/v1/research/snapshot", Body()); Assert.Equal(HttpStatusCode.Unauthorized, response.StatusCode);
        Assert.DoesNotContain(Key, await response.Content.ReadAsStringAsync()); await app.StopAsync();
    }
    [Fact] public async Task MalformedOversizeMethodEncodingAndUnconfiguredStateFailClosed()
    {
        using var dir = new ResearchTestDirectory(); using var store = dir.Open(); using var cert = Certificate();
        await using var app = ResearchSnapshotEndpoint.Create(new(store, new Clock()), Key, cert); await app.StartAsync();
        using var client = Client(app.Urls.Single(), cert); client.DefaultRequestHeaders.Add("X-API-Key", Key);
        using var absent = await client.PostAsync("/v1/research/snapshot", Body()); Assert.Equal(HttpStatusCode.ServiceUnavailable, absent.StatusCode);
        using var method = await client.GetAsync("/v1/research/snapshot"); Assert.Equal(HttpStatusCode.MethodNotAllowed, method.StatusCode);
        using var malformed = await client.PostAsync("/v1/research/snapshot", new StringContent("{}", Encoding.UTF8, "application/json")); Assert.Equal(HttpStatusCode.BadRequest, malformed.StatusCode);
        using var huge = await client.PostAsync("/v1/research/snapshot", new StringContent(new string('x', 4097), Encoding.UTF8, "application/json")); Assert.Equal(HttpStatusCode.RequestEntityTooLarge, huge.StatusCode);
        using var encodedBody = Body(); encodedBody.Headers.ContentEncoding.Add("gzip");
        using var encoded = await client.PostAsync("/v1/research/snapshot", encodedBody); Assert.Equal(HttpStatusCode.UnsupportedMediaType, encoded.StatusCode);
        using var wrongType = await client.PostAsync("/v1/research/snapshot", new StringContent("{}")); Assert.Equal(HttpStatusCode.UnsupportedMediaType, wrongType.StatusCode);
        using var badUtf = new ByteArrayContent([0xff]); badUtf.Headers.ContentType = new MediaTypeHeaderValue("application/json");
        using var utf = await client.PostAsync("/v1/research/snapshot", badUtf); Assert.Equal(HttpStatusCode.BadRequest, utf.StatusCode);
        using var dup = new HttpRequestMessage(HttpMethod.Post, "/v1/research/snapshot") { Content = Body() }; dup.Headers.Add("X-API-Key", new[] { Key, Key });
        using var duplicate = await client.SendAsync(dup); Assert.Equal(HttpStatusCode.Unauthorized, duplicate.StatusCode);
        await app.StopAsync();
    }
    private sealed class ChunkedContent : HttpContent
    {
        public ChunkedContent() { Headers.ContentType = new MediaTypeHeaderValue("application/json"); }
        protected override bool TryComputeLength(out long length) { length = 0; return false; }
        protected override async Task SerializeToStreamAsync(Stream stream, TransportContext? context)
        {
            for (var i = 0; i < 5; i++) await stream.WriteAsync(new byte[1024]);
        }
    }
    [Fact] public async Task ChunkedOversizeIsRejectedWithoutContentLength()
    {
        using var dir = new ResearchTestDirectory(); using var store = dir.Open(); using var cert = Certificate();
        await using var app = ResearchSnapshotEndpoint.Create(new(store, new Clock()), Key, cert); await app.StartAsync();
        using var client = Client(app.Urls.Single(), cert); client.DefaultRequestHeaders.Add("X-API-Key", Key);
        using var body = new ChunkedContent(); using var response = await client.PostAsync("/v1/research/snapshot", body);
        Assert.Equal(HttpStatusCode.RequestEntityTooLarge, response.StatusCode); await app.StopAsync();
    }
    [Fact] public void MaximumRetainedSnapshotFitsTheWireBudgetAndKeepsWarmupTruthful()
    {
        using var dir = new ResearchTestDirectory(); using var store = new SqliteResearchStateStore(dir.Path, true);
        var old = store.Read(ResearchInstrument.BtcUsd);
        store.Commit(new(ResearchInstrument.BtcUsd, Now, TimeSpan.Zero), new(Enumerable.Range(0, 1000).Select(i => ResearchTestDirectory.Candle(i))), old.Generation, 0);
        Provision(store); var bytes = new ResearchSnapshotSource(store, new Clock()).Read(new("1.0", "BTC/USD", "1", null));
        using var doc = JsonDocument.Parse(bytes);
        Assert.InRange(bytes.Length, 1, ResearchSnapshotJson.ResponseLimit);
        Assert.Equal(1000, doc.RootElement.GetProperty("candles").GetArrayLength());
        Assert.Equal("Unavailable", doc.RootElement.GetProperty("classifications")[399].GetProperty("validity").GetString());
        Assert.Equal("Valid", doc.RootElement.GetProperty("classifications")[400].GetProperty("validity").GetString());
        evidence.WriteLine("Maximum retained snapshot bytes=" + bytes.Length);
    }
    [Fact] public void RecoveryAndPostOpenTamperingNeverProduceSuccessfulSnapshot()
    {
        using var dir = new ResearchTestDirectory(); using var store = dir.Open(); Provision(store);
        using (var c = new Microsoft.Data.Sqlite.SqliteConnection("Pooling=False;Data Source=" + Path.Combine(dir.Path, "research.sqlite")))
        {
            c.Open(); using var command = c.CreateCommand(); command.CommandText = "UPDATE transform_configuration SET transform_epoch=2"; command.ExecuteNonQuery();
        }
        Assert.Throws<ResearchUnavailableException>(() => new ResearchSnapshotSource(store, new Clock()).Read(new("1.0", "BTC/USD", "1", null)));
    }
    [Fact] public void MidnightAndBackwardClockDiscardStagedBuffersAndRotationForcesFull()
    {
        using var dir = new ResearchTestDirectory(); using var store = dir.Open(); Provision(store);
        var clock = new Clock(); var source = new ResearchSnapshotSource(store, clock); var request = new ResearchSnapshotRequest("1.0", "BTC/USD", "1", null);
        using var first = JsonDocument.Parse(source.Read(request)); var id = ResearchSnapshotJson.Identity(first.RootElement.GetProperty("identity"));
        store.ActivateTransform(new(store.Read(ResearchInstrument.BtcUsd).Generation, new byte[32], Guid.NewGuid(), 2), 1);
        using var next = JsonDocument.Parse(source.Read(request with { KnownIdentity = id })); Assert.Equal("full", next.RootElement.GetProperty("type").GetString());
        clock.Now = Now.AddDays(-1); Assert.Equal("UNTRUSTED_TIME", Assert.Throws<ResearchSnapshotException>(() => source.Read(request)).Code);
        clock.Now = Now; clock.Rollover = true; Assert.Equal("DATA_UNAVAILABLE", Assert.Throws<ResearchSnapshotException>(() => source.Read(request)).Code);
    }
}
