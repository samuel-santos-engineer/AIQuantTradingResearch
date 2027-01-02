using System.Globalization;
using System.Net;
using System.Reflection;
using System.Security.Cryptography.X509Certificates;
using AIQuantTradingResearch.Application.MarketData;
using AIQuantTradingResearch.Infrastructure.Persistence.Sqlite;
using Microsoft.AspNetCore.Builder;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Http;
using Microsoft.Extensions.Hosting;
using Microsoft.Extensions.Logging;

namespace AIQuantTradingResearch.Worker;

/// <summary>Explicit platform opt-in, not attestation of Azure ingress configuration.</summary>
public sealed record ResearchSnapshotTransport
{
    public bool PlatformHttp { get; }
    private ResearchSnapshotTransport(bool platformHttp) => PlatformHttp = platformHttp;
    public static ResearchSnapshotTransport FromSettings(Func<string, string?> setting)
    {
        var mode = setting("AIQ_RESEARCH_TRANSPORT") ?? "local-https";
        if (mode == "local-https") return new(false);
        if (mode != "azure-app-service-http" ||
            !ResearchStorageBoundary.HasEphemeralStagingIdentity(setting) ||
            setting("AIQ_RESEARCH_PLATFORM_HTTPS_ONLY") != "1" ||
            setting("AIQ_RESEARCH_BIND_ADDRESS") != "0.0.0.0")
            throw new ArgumentException("Research configuration unavailable.");
        return new(true);
    }
}

public static class ResearchSnapshotEndpoint
{
    private enum StorageQualification { NotObserved, Qualified, Rejected }
    private const string StorageRejectionHeader = "X-AIQ-Storage-Rejection";
    private const int DiagnosticResponseLimit = 1024;

    public static WebApplication Create(ResearchSnapshotSource? source, string apiKey, X509Certificate2? certificate, int port = 0, IPAddress? listenAddress = null, ResearchSnapshotTransport? transport = null) =>
        Create(source, apiKey, certificate, port, listenAddress, transport, StorageQualification.NotObserved);

    public static WebApplication Create(ResearchSnapshotSource? source, string apiKey, X509Certificate2? certificate,
        int port, IPAddress? listenAddress, ResearchSnapshotTransport? transport, string? previousApiKey,
        DateTimeOffset? previousValidUntilUtc, TimeProvider? timeProvider = null) =>
        CreateHandler(source is null ? null : source.Read,
            new ResearchSnapshotKeyVerifier(apiKey, previousApiKey, previousValidUntilUtc, timeProvider),
            certificate, port, listenAddress, transport, StorageQualification.NotObserved, null, null);

    public static WebApplication CreateTransformed(ResearchTransformedPairSnapshotSource source, string apiKey,
        X509Certificate2? certificate, int port = 0, IPAddress? listenAddress = null, ResearchSnapshotTransport? transport = null) =>
        CreateTransformed(source, apiKey, certificate, port, listenAddress, transport, null, null);

    public static WebApplication CreateTransformed(ResearchTransformedPairSnapshotSource source, string apiKey,
        X509Certificate2? certificate, int port, IPAddress? listenAddress, ResearchSnapshotTransport? transport,
        string? previousApiKey, DateTimeOffset? previousValidUntilUtc, TimeProvider? timeProvider = null)
    {
        ArgumentNullException.ThrowIfNull(source);
        return CreateHandler(source.Read,
            new ResearchSnapshotKeyVerifier(apiKey, previousApiKey, previousValidUntilUtc, timeProvider),
            certificate, port, listenAddress, transport, StorageQualification.NotObserved, null, null);
    }

    private static WebApplication Create(ResearchSnapshotSource? source, string apiKey, X509Certificate2? certificate,
        int port, IPAddress? listenAddress, ResearchSnapshotTransport? transport, StorageQualification storageQualification,
        string? storageRejectionReason = null, ResearchStorageBoundary.PropagationObservation? propagation = null) =>
        CreateHandler(source is null ? null : source.Read, new ResearchSnapshotKeyVerifier(apiKey),
            certificate, port, listenAddress, transport, storageQualification, storageRejectionReason, propagation);

    private static WebApplication CreateHandler(Func<ResearchSnapshotRequest, CancellationToken, byte[]>? read,
        ResearchSnapshotKeyVerifier verifier, X509Certificate2? certificate, int port, IPAddress? listenAddress,
        ResearchSnapshotTransport? transport, StorageQualification storageQualification,
        string? storageRejectionReason, ResearchStorageBoundary.PropagationObservation? propagation)
    {
        var platformHttp = transport?.PlatformHttp == true;
        if (platformHttp && !IPAddress.Any.Equals(listenAddress)) throw new ArgumentException("Research configuration unavailable.");
        if ((!platformHttp && certificate?.HasPrivateKey != true) || (platformHttp && certificate is not null))
            throw new ArgumentException("Research configuration unavailable.");
        var builder = WebApplication.CreateSlimBuilder(); builder.Logging.ClearProviders();
        builder.WebHost.ConfigureKestrel(options =>
        {
            options.AddServerHeader = false;
            options.Limits.MaxRequestBodySize = ResearchSnapshotJson.RequestLimit;
            options.Limits.MaxRequestHeadersTotalSize = 8192;
            options.Limits.RequestHeadersTimeout = TimeSpan.FromSeconds(4);
            options.Listen(listenAddress ?? IPAddress.Loopback, port, listen => { if (!platformHttp) listen.UseHttps(certificate!); });
        });
        var app = builder.Build(); var admission = new SemaphoreSlim(1, 1);
        app.Lifetime.ApplicationStopped.Register(admission.Dispose);
        app.Run(async context =>
        {
            using var deadline = CancellationTokenSource.CreateLinkedTokenSource(context.RequestAborted);
            deadline.CancelAfter(TimeSpan.FromSeconds(4));
            var request = context.Request;
            if (request.Path == "/health" && request.Method == "GET") { context.Response.StatusCode = 200; await context.Response.WriteAsync("Alive", deadline.Token); return; }
            var key = request.Headers["X-API-Key"];
            if (key.Count != 1 || !verifier.Accepts(key[0]))
            { await Error(context, 401, "UNAUTHORIZED", deadline.Token); return; }
            if (request.Path != "/v1/research/snapshot") { await Error(context, 404, "NOT_FOUND", deadline.Token); return; }
            if (request.Method != "POST") { await Error(context, 405, "METHOD_NOT_ALLOWED", deadline.Token); return; }
            if (request.QueryString.HasValue) { await Error(context, 400, "MALFORMED_REQUEST", deadline.Token); return; }
            var content = request.ContentType?.Split(';', StringSplitOptions.TrimEntries);
            if (content is null || !content[0].Equals("application/json", StringComparison.OrdinalIgnoreCase) || content.Length > 2 ||
                content.Length == 2 && !content[1].Equals("charset=utf-8", StringComparison.OrdinalIgnoreCase) ||
                request.Headers.ContentEncoding.Count > 0 && !request.Headers.ContentEncoding.ToString().Equals("identity", StringComparison.OrdinalIgnoreCase))
            { await Error(context, 415, "UNSUPPORTED_MEDIA_TYPE", deadline.Token); return; }
            if (!admission.Wait(0)) { await Error(context, 429, "RATE_LIMITED", deadline.Token); return; }
            ResearchSnapshotRequest? parsed = null;
            try
            {
                if (request.ContentLength > ResearchSnapshotJson.RequestLimit) throw new ResearchSnapshotException("REQUEST_TOO_LARGE");
                using var buffer = new MemoryStream(); var chunk = new byte[1024];
                while (true)
                {
                    var count = await request.Body.ReadAsync(chunk, deadline.Token); if (count == 0) break;
                    if (buffer.Length + count > ResearchSnapshotJson.RequestLimit) throw new ResearchSnapshotException("REQUEST_TOO_LARGE");
                    buffer.Write(chunk, 0, count);
                }
                var requestDto = ResearchSnapshotJson.RequestWithDiagnostic(buffer.ToArray());
                parsed = requestDto.Snapshot;
                if (requestDto.Challenge is { } challenge)
                {
                    await WriteDiagnostic(context, parsed, challenge, storageQualification, read is not null,
                        storageRejectionReason, propagation, deadline.Token);
                    return;
                }
                if (storageQualification == StorageQualification.Rejected)
                {
                    await Error(context, 503, "STORAGE_UNAVAILABLE", context.RequestAborted, parsed, storageRejectionReason);
                    return;
                }
                var response = read?.Invoke(parsed, deadline.Token) ?? throw new ResearchSnapshotException("DATASET_NOT_READY");
                deadline.Token.ThrowIfCancellationRequested();
                context.Response.ContentType = "application/json; charset=utf-8"; context.Response.ContentLength = response.Length;
                await context.Response.Body.WriteAsync(response, deadline.Token);
            }
            catch (OperationCanceledException) { if (!context.Response.HasStarted) await Error(context, 504, "DEADLINE_EXCEEDED", context.RequestAborted, parsed); }
            catch (BadHttpRequestException e) { await Error(context, e.StatusCode == 413 ? 413 : 400, e.StatusCode == 413 ? "REQUEST_TOO_LARGE" : "MALFORMED_REQUEST", context.RequestAborted, parsed); }
            catch (ResearchSnapshotException e)
            {
                var code = e.Code; var status = code switch
                {
                    "REQUEST_TOO_LARGE" => 413, "MALFORMED_REQUEST" => 400,
                    "UNSUPPORTED_SCHEMA" or "UNSUPPORTED_INSTRUMENT" or "INVALID_IDENTITY" or "INVALID_EPOCH" => 422,
                    "RESPONSE_TOO_LARGE" => 500, _ => 503
                };
                await Error(context, status, code, context.RequestAborted, parsed);
            }
            catch (ResearchUnavailableException) { await Error(context, 503, "DATA_UNAVAILABLE", context.RequestAborted, parsed); }
            catch (Exception) { if (!context.Response.HasStarted) await Error(context, 500, "INTERNAL_ERROR", context.RequestAborted, parsed); }
            finally { admission.Release(); }
        });
        return app;
    }
    private static string FixedStorageReason(string? reason) => reason switch
    {
        "HostOptions" or "PrivatePath" or "KernelEvidence" or "MountPropagation" or "NestedPrivateMount" or
            "RootMountIdentity" or "RootMountReadOnly" or "PrivateDirectory" or "StateOpen" or "StateValidation" => reason,
        _ => "Unclassified"
    };

    private static async Task WriteDiagnostic(HttpContext context, ResearchSnapshotRequest request, string challenge,
        StorageQualification qualification, bool sourcePresent, string? rejectionReason,
        ResearchStorageBoundary.PropagationObservation? propagation, CancellationToken token)
    {
        var assembly = typeof(ResearchSnapshotEndpoint).Assembly;
        var info = assembly.GetCustomAttribute<AssemblyInformationalVersionAttribute>()?.InformationalVersion;
        var separator = info?.LastIndexOf('+') ?? -1;
        var revision = separator < 0 ? null : info![(separator + 1)..];
        var module = assembly.ManifestModule.ModuleVersionId;
        if (revision is not { Length: 40 } || !revision.All(char.IsAsciiHexDigitLower) || module == Guid.Empty)
            throw new ResearchSnapshotException("DATA_UNAVAILABLE");

        var outcome = qualification switch
        {
            StorageQualification.Rejected => "STORAGE_UNAVAILABLE",
            StorageQualification.Qualified => sourcePresent ? "SOURCE_PRESENT" : "DATASET_NOT_READY",
            _ => "NOT_OBSERVED"
        };
        var reason = qualification == StorageQualification.Rejected ? FixedStorageReason(rejectionReason) : null;
        var storage = ResearchSnapshotTransformer.Map(("outcome", outcome), ("reason", reason));
        if (request.SchemaVersion is ResearchSnapshotJson.PropagationDiagnosticSchema or ResearchSnapshotJson.PropagationAggregateDiagnosticSchema)
        {
            storage["propagation"] = null;
            if (reason == "MountPropagation" && propagation is not null)
            {
                var details = ResearchSnapshotTransformer.Map(("kind", propagation.Kind.ToString()), ("relationship", propagation.Relationship.ToString()));
                if (request.SchemaVersion == ResearchSnapshotJson.PropagationAggregateDiagnosticSchema)
                    details["aggregate"] = propagation.Aggregate.ToString();
                storage["propagation"] = details;
            }
        }
        var body = ResearchSnapshotJson.Serialize(ResearchSnapshotTransformer.Map(
            ("schemaVersion", request.SchemaVersion), ("type", "startupDiagnostic"),
            ("instrument", request.Instrument), ("requestEpoch", request.RequestEpoch), ("challenge", challenge),
            ("build", ResearchSnapshotTransformer.Map(("revision", revision), ("moduleVersionId", module.ToString("D")))),
            ("storage", storage)));
        if (body.Length > DiagnosticResponseLimit) throw new ResearchSnapshotException("RESPONSE_TOO_LARGE");

        token.ThrowIfCancellationRequested();
        context.Response.Headers.CacheControl = "no-store";
        context.Response.StatusCode = 200;
        context.Response.ContentType = "application/json; charset=utf-8";
        context.Response.ContentLength = body.Length;
        await context.Response.Body.WriteAsync(body, token);
    }

    private static async Task Error(HttpContext context, int status, string code, CancellationToken token,
        ResearchSnapshotRequest? request = null, string? storageRejectionReason = null)
    {
        if (context.Response.HasStarted) { context.Abort(); return; }
        var bytes = ResearchSnapshotJson.Serialize(ResearchSnapshotTransformer.Map(("schemaVersion", "1.0"), ("type", "error"),
            ("instrument", request?.Instrument), ("requestEpoch", request?.RequestEpoch), ("observedAt", ResearchSnapshotTransformer.Observation(DateTimeOffset.UtcNow)),
            ("error", ResearchSnapshotTransformer.Map(("code", code), ("message", "Request unavailable."), ("retryAfterSeconds", status is 429 or 503 ? 1 : null)))));
        if (status == 503 && code == "STORAGE_UNAVAILABLE" && request is not null)
        {
            context.Response.Headers[StorageRejectionHeader] = FixedStorageReason(storageRejectionReason);
            context.Response.Headers.CacheControl = "no-store";
        }
        else
        {
            context.Response.Headers.Remove(StorageRejectionHeader);
        }
        context.Response.Headers.Connection = "close";
        context.Response.StatusCode = status; context.Response.ContentType = "application/json; charset=utf-8"; context.Response.ContentLength = bytes.Length;
        await context.Response.Body.WriteAsync(bytes, token);
    }
    /// <summary>Missing state stays missing; operator initialization/restart is separate.</summary>
    public static SqliteResearchStateStore? OpenExistingStore(string directory) => OpenExistingStore(directory, null);

    private static SqliteResearchStateStore? OpenExistingStore(string directory, Action<string>? report,
        Action<ResearchStorageBoundary.PropagationObservation>? reportPropagation = null)
    {
        if (string.IsNullOrWhiteSpace(directory) || !Path.IsPathFullyQualified(directory)) throw new ArgumentException("Research configuration unavailable.");
        if (report is null) ResearchStorageBoundary.ValidateServiceDirectory(directory);
        else ResearchStorageBoundary.ValidateServiceDirectory(directory, reason => report(reason.ToString()), reportPropagation);
        report?.Invoke("StateOpen");
        try { _ = File.GetAttributes(Path.Combine(directory, "research.sqlite")); }
        catch (FileNotFoundException) { return null; }
        catch (DirectoryNotFoundException) { return null; }
        return new SqliteResearchStateStore(directory, true);
    }
    private static SqliteResearchStateStore? OpenValidatedServingStore(string directory, Action<string> report,
        Action<ResearchStorageBoundary.PropagationObservation> reportPropagation)
    {
        var store = OpenExistingStore(directory, report, reportPropagation);
        report("StateValidation");
        try
        {
            store?.UseTransformSnapshot(ResearchInstrument.BtcUsd, (_, _) => true);
            return store;
        }
        catch
        {
            store?.Dispose();
            throw;
        }
    }

    public static Task<int> RunAsync() => RunAsync(Environment.GetEnvironmentVariable, Console.Error);

    /// <summary>Explicit configuration and diagnostic sinks; diagnostics never include supplied values.</summary>
    public static async Task<int> RunAsync(Func<string, string?> setting, TextWriter diagnostics)
    {
        var stage = "CONFIGURATION";

        async Task BeginStage(string value)
        {
            stage = value;
            await diagnostics.WriteLineAsync("Research snapshot startup. stage=" + value);
            await diagnostics.FlushAsync();
        }

        try
        {
            await BeginStage("CONFIGURATION");
            var directory = setting("AIQ_RESEARCH_PRIVATE_DIRECTORY") ?? throw new ArgumentException("Research configuration unavailable.");
            var key = setting("AIQ_RESEARCH_API_KEY") ?? throw new ArgumentException("Research configuration unavailable.");
            await BeginStage("TRANSPORT");
            var transport = ResearchSnapshotTransport.FromSettings(setting);
            await BeginStage("TLS");
            using var certificate = transport.PlatformHttp ? null : X509CertificateLoader.LoadPkcs12FromFile(
                setting("AIQ_RESEARCH_TLS_PFX") ?? throw new ArgumentException("Research configuration unavailable."),
                setting("AIQ_RESEARCH_TLS_PASSWORD"));
            await BeginStage("STORAGE");
            SqliteResearchStateStore? servingStore;
            StorageQualification storageQualification;
            var rejectionReason = "Unclassified";
            ResearchStorageBoundary.PropagationObservation? propagation = null;
            try
            {
                servingStore = OpenValidatedServingStore(directory, reason => rejectionReason = reason,
                    observation => propagation = observation);
                storageQualification = StorageQualification.Qualified;
            }
            catch (Exception error) when (transport.PlatformHttp &&
                error is ResearchUnavailableException or IOException or UnauthorizedAccessException)
            {
                ResearchStorageBoundary.ValidateServiceProcessIdentity();
                await diagnostics.WriteLineAsync("Research snapshot storage unavailable. stage=STORAGE");
                await diagnostics.WriteLineAsync("Research snapshot storage rejection. stage=STORAGE reason=" + rejectionReason);
                await diagnostics.FlushAsync();
                servingStore = null;
                storageQualification = StorageQualification.Rejected;
            }
            using var store = servingStore;
            await BeginStage("LISTENER");
            var addressText = setting("AIQ_RESEARCH_BIND_ADDRESS") ?? "127.0.0.1";
            if (addressText is not ("127.0.0.1" or "0.0.0.0")) throw new ArgumentException("Research configuration unavailable.");
            const int researchPort = 52731;
            var port = researchPort;
            // Local Windows ports can be reserved by the host. Azure routing stays fixed.
            if (!transport.PlatformHttp && setting("AIQ_RESEARCH_LOCAL_PORT") is { } localPort &&
                (!int.TryParse(localPort, NumberStyles.None, CultureInfo.InvariantCulture, out port) ||
                    port is < 1 or > 65535))
                throw new ArgumentException("Research configuration unavailable.");
            await using var app = Create(store is null ? null : new ResearchSnapshotSource(store), key, certificate, port, IPAddress.Parse(addressText),
                transport, storageQualification, rejectionReason, propagation);
            await app.StartAsync();
            await BeginStage("SERVING");
            await diagnostics.WriteLineAsync("Research snapshot listener started.");
            await diagnostics.FlushAsync();
            await app.WaitForShutdownAsync();
            return 0;
        }
        catch
        {
            // Only fixed control-flow labels: never exception text, paths, settings or credentials.
            await diagnostics.WriteLineAsync("Research snapshot service unavailable. stage=" + stage);
            await diagnostics.FlushAsync();
            return 1;
        }
    }
}
