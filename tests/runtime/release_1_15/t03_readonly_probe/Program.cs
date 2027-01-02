using System.Diagnostics;
using System.Globalization;
using System.Net;
using System.Net.Sockets;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Security.Cryptography.X509Certificates;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;

internal static class Probe
{
    // The UTF-8 JSON body and total HTTP headers have separate byte budgets.
    // HTTP framing and TLS overhead are outside the JSON body count.
    private const int RequestBodyLimit = 4_096;
    private const int RequestHeaderLimit = 8_192;
    private const int ResponseLimit = 4 * 1024 * 1024;
    private const int ManifestLimit = 16 * 1024;
    private const int ArtifactLimit = 2 * 1024 * 1024;
    private const int RowLimit = 120;
    private static readonly TimeSpan ColdLimit = TimeSpan.FromSeconds(15);
    private static readonly TimeSpan StaleLimit = TimeSpan.FromMinutes(5);
    private const string Research = "aiq-r115-research-v1";
    private const string Transform = "aiq-r115-transform-v1";
    private const string Generation = "6ac5934e-fbf4-47e1-8502-14a5fe7fa733";
    private const string MinuteFormat = "yyyy-MM-dd'T'HH:mm':00Z'";
    private const string ObservationFormat = "yyyy-MM-dd'T'HH:mm:ss.ffffff'Z'";
    private const string CsvHeader = "instrument,time,open,high,low,close,volume";
    private const string Table = "CREATE TABLE projection(instrument TEXT NOT NULL, time TEXT NOT NULL, open TEXT NOT NULL, high TEXT NOT NULL, low TEXT NOT NULL, close TEXT NOT NULL, volume TEXT, PRIMARY KEY(instrument,time)) STRICT";
    private static readonly string[] Instruments = ["BTC/USD", "ETH/USD"];
    private static readonly string[] Indicators = ["sma20", "ema20", "bollingerLower", "bollingerMiddle",
        "bollingerUpper", "rsi14", "macd", "macdSignal", "macdHistogram", "atr14", "normalizedAtr14", "bollingerWidth", "emaSlope5"];
    private static readonly UTF8Encoding Utf8 = new(false, true);
    private static readonly JsonSerializerOptions Wire = new(JsonSerializerDefaults.Web);
    private static readonly Regex Counter = new(@"\A(?:0|[1-9][0-9]{0,18})\z", RegexOptions.CultureInvariant);
    private static readonly Regex Quantity = new(@"\A(?:0|[1-9][0-9]{0,12})\.[0-9]{12}\z", RegexOptions.CultureInvariant);
    private static readonly Regex Sha = new(@"\A[0-9a-f]{64}\z", RegexOptions.CultureInvariant);
    private static readonly Regex Fixture = new(@"\A[a-z0-9-]{1,32}\z", RegexOptions.CultureInvariant);
    private static readonly DateTimeOffset FixtureTime = new(2030, 1, 1, 12, 0, 0, TimeSpan.Zero);
    private static readonly Stopwatch Uptime = Stopwatch.StartNew();
    private static readonly SemaphoreSlim Gate = new(1, 1);
    private static readonly byte[] KeyHash = SHA256.HashData("t03-dummy-key-only-never-deploy"u8);
    private static Active? active;
    private static int versionFloor;
    private static TimeSpan clockOffset;
    private static DateTimeOffset Now => FixtureTime + Uptime.Elapsed + clockOffset;

    private sealed record Identity(string Generation, string Version, string DisplayDate, string TransformEpoch);
    private sealed record Query(string Instrument, string Epoch, Identity? Known);
    private sealed record Artifact(string Name, int Bytes, string Digest);
    private sealed record Manifest(int Version, string Projection, Artifact Sqlite, Artifact Csv);
    private sealed record Active(string Id, Manifest Manifest, Artifact Artifact, string Backend,
        DateTimeOffset Validated, bool Stale);
    private sealed record Row(string Instrument, string Time, DateTimeOffset OpenAt,
        string Open, string High, string Low, string Close, string? Volume);
    private sealed class Rejected(string code) : Exception { public string Code { get; } = code; }
    private enum SqliteFault { None, QueryOnlySetup, QueryOnlyReadback, ProjectionRead }

    public static async Task<int> Main(string[] args)
    {
        if (args.Length != 2 || args[0] is not ("1" or "2") ||
            !int.TryParse(args[1], NumberStyles.None, CultureInfo.InvariantCulture, out var milliseconds) ||
            milliseconds is < 0 or > 90_000 || !OperatingSystem.IsLinux() ||
            RuntimeInformation.ProcessArchitecture != Architecture.X64 || geteuid() != 1654)
            return 1;
        versionFloor = int.Parse(args[0], CultureInfo.InvariantCulture);
        clockOffset = TimeSpan.FromMilliseconds(milliseconds);
        RequireInputMount();
        using var cert = X509Certificate2.CreateFromPemFile("/trust/tls.crt", "/trust/tls.key");
        var builder = WebApplication.CreateSlimBuilder();
        builder.Logging.ClearProviders();
        builder.WebHost.ConfigureKestrel(k =>
        {
            k.AddServerHeader = false;
            k.Limits.MaxRequestBodySize = RequestBodyLimit;
            k.Limits.MaxRequestHeadersTotalSize = RequestHeaderLimit;
            k.Limits.RequestHeadersTimeout = TimeSpan.FromSeconds(4);
            k.Listen(IPAddress.Loopback, 52731, endpoint => endpoint.UseHttps(cert));
        });
        await using var app = builder.Build();
        app.Run(Handle);
        await app.StartAsync();
        Report(new { stage = "listener" });

        // Only the harness can write stdin. There is no HTTP activation or clock endpoint.
        while (await Console.In.ReadLineAsync() is { } line)
        {
            var argsIn = line.Split(' ');
            if (line == "quit") break;
            if (line == "expire")
            {
                await Gate.WaitAsync();
                try { clockOffset += StaleLimit + TimeSpan.FromSeconds(1); }
                finally { Gate.Release(); }
                Report(new { stage = "clock", result = "expired" });
            }
            else if (argsIn is [var id, "auto" or "sqlite" or "csv"] && Fixture.IsMatch(id))
            {
                var started = Stopwatch.StartNew();
                using var cold = new CancellationTokenSource(ColdLimit);
                await Activate(id, argsIn[1], started, cold.Token);
            }
            else
                throw new InvalidDataException("Invalid harness command.");
        }
        using var stop = new CancellationTokenSource(TimeSpan.FromSeconds(2));
        await app.StopAsync(stop.Token);
        return 0;
    }

    private static async Task Activate(string id, string mode, Stopwatch timer, CancellationToken token)
    {
        var attempts = new List<object>();
        var result = "rejected";
        var reason = "NONE";
        string? selected = null;
        var entered = false;
        try
        {
            await Gate.WaitAsync(token);
            entered = true;
            var pinPath = "/trust/" + id + ".sha256";
            Require(File.Exists(pinPath), "PIN_MISSING");
            var pin = ReadBounded(pinPath, 65, token);
            var pinText = Utf8.GetString(pin);
            Require(pinText.Length == 65 && pinText[^1] == '\n' && Sha.IsMatch(pinText[..64]), "PIN");
            using var staging = new Staging();
            var path = await Download(id, "manifest.json", ManifestLimit, null, staging, attempts, token);
            var bytes = ReadBounded(path, ManifestLimit, token);
            VerifyHash(bytes, pinText[..64], "MANIFEST_HASH");
            var manifest = ParseManifest(bytes);
            Require(manifest.Version >= versionFloor, "VERSION");
            if (active is { } prior && manifest.Version == prior.Manifest.Version)
                Require(manifest.Projection == prior.Manifest.Projection, "VERSION_COLLISION");

            // Only the SQLite query failure is eligible for fallback. Sidecar and other
            // validation failures reject activation. CSV must still qualify independently.
            if (mode != "csv")
            {
                try
                {
                    await VerifyBackend(id, manifest, manifest.Sqlite, "sqlite", staging, attempts, token);
                    selected = "sqlite";
                }
                catch (Rejected e) when (mode == "auto" && e.Code == "SQLITE_QUERY")
                {
                    reason = e.Code;
                }
            }
            if (mode != "sqlite")
            {
                await VerifyBackend(id, manifest, manifest.Csv, "csv", staging, attempts, token);
                selected ??= "csv";
            }

            var candidate = new Active(id, manifest, selected == "sqlite" ? manifest.Sqlite : manifest.Csv,
                selected!, Now, false);
            staging.Dispose();
            token.ThrowIfCancellationRequested();
            Require(timer.Elapsed < ColdLimit, "COLD_LIMIT");
            active = candidate;
            versionFloor = manifest.Version;
            result = "ready";
        }
        catch (Rejected e) when (e.Code == "DELIVERY" && entered)
        {
            reason = e.Code;
            if (active is { } previous && Now - previous.Validated <= StaleLimit)
            {
                active = previous with { Stale = true };
                result = "stale";
            }
            else
            {
                active = null;
                result = "unavailable";
            }
        }
        catch (Rejected e)
        {
            // Preserve the previous activation, including its validation time and stale state.
            reason = e.Code;
        }
        catch (Exception e) when (e is JsonException or DecoderFallbackException or FileNotFoundException)
        { reason = "FORMAT"; }
        catch (OperationCanceledException) { reason = "COLD_LIMIT"; }
        finally
        {
            if (entered) Gate.Release();
        }
        Report(new { stage = "activation", id, result, reason, backend = result == "ready" ? selected : null,
            version = active?.Manifest.Version, validatedAt = active?.Validated, wallMs = timer.Elapsed.TotalMilliseconds, attempts });
    }

    private static Manifest ParseManifest(byte[] bytes)
    {
        using var document = ParseJson(bytes);
        var root = document.RootElement;
        Exact(root, "schema", "provenance", "generation", "version", "displayDate", "transformEpoch",
            "researchAlgorithm", "transformAlgorithm", "projectionSha256", "artifacts");
        Require(Str(root, "schema") == "t03-transformed/1", "MANIFEST_SCHEMA");
        Require(Str(root, "provenance") == "t03-synthetic-transformed" && Str(root, "generation") == Generation &&
            Str(root, "displayDate") == "2030-01-01" && Str(root, "transformEpoch") == "1" &&
            Str(root, "researchAlgorithm") == Research && Str(root, "transformAlgorithm") == Transform, "PROVENANCE");
        var version = Str(root, "version");
        Require(version is "1" or "2", "VERSION");
        var projection = Str(root, "projectionSha256");
        Require(Sha.IsMatch(projection), "MANIFEST_SCHEMA");
        var artifacts = root.GetProperty("artifacts");
        Exact(artifacts, "sqlite", "csv");
        return new(int.Parse(version, CultureInfo.InvariantCulture), projection,
            ParseArtifact(artifacts.GetProperty("sqlite"), "projection.sqlite"),
            ParseArtifact(artifacts.GetProperty("csv"), "projection.csv"));
    }

    private static Artifact ParseArtifact(JsonElement entry, string expectedName)
    {
        Exact(entry, "name", "bytes", "sha256");
        Require(Str(entry, "name") == expectedName, "ARTIFACT_PATH");
        var size = entry.GetProperty("bytes");
        Require(size.ValueKind == JsonValueKind.Number && size.TryGetInt32(out var n) && n is > 0 and <= ArtifactLimit,
            "ARTIFACT_SIZE");
        var digest = Str(entry, "sha256");
        Require(Sha.IsMatch(digest), "MANIFEST_SCHEMA");
        return new(expectedName, size.GetInt32(), digest);
    }

    private static async Task VerifyBackend(string id, Manifest manifest, Artifact artifact, string backend,
        Staging staging, List<object> attempts, CancellationToken token)
    {
        var downloaded = await Download(id, artifact.Name, ArtifactLimit, artifact.Bytes, staging, attempts, token);
        VerifyArtifact(downloaded, artifact, token);
        // The runtime cannot remount staging. Activate only the separately mounted, read-only
        // byte-identical copy once the download has passed its own length and digest checks.
        var mounted = Mounted(id, artifact);
        RequireInputMount();
        Require(new DirectoryInfo(Path.GetDirectoryName(mounted)!).LinkTarget is null, "ARTIFACT_PATH");
        VerifyArtifact(mounted, artifact, token);
        // These pinned fixture names exercise native failures during harness activation.
        var fault = id switch
        {
            "query-only-setup" => SqliteFault.QueryOnlySetup,
            "query-only-readback" => SqliteFault.QueryOnlyReadback,
            "fallback" => SqliteFault.ProjectionRead,
            _ => SqliteFault.None
        };
        _ = ReadProjection(mounted, backend, manifest, token, fault);
        File.Delete(downloaded);
    }

    private static string Mounted(string id, Artifact artifact) => "/inputs/" + id + "/" + artifact.Name;

    private static void RequireInputMount()
    {
        var rows = File.ReadLines("/proc/self/mountinfo").Take(4097).ToArray();
        Require(rows.Length <= 4096, "MOUNT");
        foreach (var mount in new[] { "/inputs", "/trust" })
        {
            var matching = rows.Select(row => row.Split(' ')).Where(row => row.Length > 6 &&
                (row[4] == mount || row[4].StartsWith(mount + "/", StringComparison.Ordinal))).ToArray();
            Require(matching.Length == 1 && matching[0][4] == mount &&
                matching[0][5].Split(',').Contains("ro") && new DirectoryInfo(mount).LinkTarget is null, "MOUNT");
        }
    }

    private sealed class Staging : IDisposable
    {
        public string DirectoryPath { get; } = Directory.CreateTempSubdirectory("t03-").FullName;
        public void Dispose()
        {
            if (Directory.Exists(DirectoryPath)) Directory.Delete(DirectoryPath, recursive: true);
        }
    }

    private static async Task<string> Download(string id, string name, int cap, int? size, Staging staging,
        List<object> attempts, CancellationToken cold)
    {
        var path = Path.Combine(staging.DirectoryPath, name);
        for (var attempt = 1; attempt <= 2; attempt++)
        {
            var timer = Stopwatch.StartNew();
            var delivered = false;
            var received = 0;
            var outcome = "transport";
            using var deadline = CancellationTokenSource.CreateLinkedTokenSource(cold);
            // Leave 50 ms for cancellation and staging cleanup within the 3 s ceiling.
            deadline.CancelAfter(TimeSpan.FromMilliseconds(2950));
            try
            {
                // One socket and one GET per attempt, including faults before headers.
                using var socket = new TcpClient(AddressFamily.InterNetwork);
                await socket.ConnectAsync(IPAddress.Loopback, 52730, deadline.Token);
                await using var network = socket.GetStream();
                await network.WriteAsync(Encoding.ASCII.GetBytes(
                    $"GET /{id}/{name} HTTP/1.0\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n"), deadline.Token);
                var input = new DeliveryReader(network);
                var length = await ReadDeliveryLength(input, deadline.Token);
                Require(length is > 0 && length <= cap && (size is null || length == size), "DELIVERY_SIZE");
                await using var file = new FileStream(path, FileMode.CreateNew, FileAccess.Write, FileShare.None, 8192, useAsync: true);
                var buffer = new byte[8192];
                while (received < length)
                {
                    var count = await input.ReadAsync(buffer.AsMemory(0, Math.Min(buffer.Length, length - received)), deadline.Token);
                    if (count == 0) throw new EndOfStreamException();
                    received += count;
                    await file.WriteAsync(buffer.AsMemory(0, count), deadline.Token);
                }
                Require(await input.ReadAsync(buffer.AsMemory(0, 1), deadline.Token) == 0, "DELIVERY_SIZE");
                await file.FlushAsync(deadline.Token);
                deadline.Token.ThrowIfCancellationRequested();
                if (timer.Elapsed >= TimeSpan.FromSeconds(3)) throw new OperationCanceledException();
                outcome = "ok";
                delivered = true;
                return path;
            }
            catch (OperationCanceledException) when (!cold.IsCancellationRequested) { outcome = "deadline"; }
            catch (SocketException) { }
            catch (IOException e) when (e is EndOfStreamException || e.InnerException is SocketException) { }
            catch (Rejected e) { outcome = e.Code; throw; }
            finally
            {
                var stagedBytes = Directory.EnumerateFiles(staging.DirectoryPath).Sum(file => new FileInfo(file).Length);
                if (!delivered) File.Delete(path);
                attempts.Add(new { name, attempt, received, outcome, stagedBytes, wallMs = timer.Elapsed.TotalMilliseconds });
            }
            cold.ThrowIfCancellationRequested();
            if (attempt == 1)
            {
                var wait = Stopwatch.StartNew();
                var backoff = TimeSpan.FromMilliseconds(250);
                while (wait.Elapsed < backoff)
                {
                    var delay = backoff - wait.Elapsed;
                    if (delay > TimeSpan.Zero) await Task.Delay(delay, cold);
                }
            }
        }
        throw new Rejected("DELIVERY");
    }

    private sealed class DeliveryReader(NetworkStream input)
    {
        private readonly byte[] buffer = new byte[8192];
        private int offset;
        private int available;

        public async ValueTask<int> ReadAsync(Memory<byte> destination, CancellationToken token)
        {
            token.ThrowIfCancellationRequested();
            if (available == 0)
            {
                available = await input.ReadAsync(buffer, token);
                offset = 0;
            }
            var count = Math.Min(available, destination.Length);
            buffer.AsMemory(offset, count).CopyTo(destination);
            offset += count;
            available -= count;
            return count;
        }
    }

    private static async Task<int> ReadDeliveryLength(DeliveryReader stream, CancellationToken token)
    {
        const int headerLimit = 8192;
        var buffer = new byte[headerLimit];
        var length = 0;
        do
        {
            Require(length < headerLimit, "DELIVERY_PROTOCOL");
            if (await stream.ReadAsync(buffer.AsMemory(length, 1), token) == 0) throw new EndOfStreamException();
            length++;
        }
        while (length < 4 || buffer[length - 4] != '\r' || buffer[length - 3] != '\n' ||
            buffer[length - 2] != '\r' || buffer[length - 1] != '\n');

        var headers = Encoding.ASCII.GetString(buffer, 0, length - 4).Split("\r\n");
        var status = headers[0].Split(' ', 3);
        Require(status.Length == 3 && status[0] == "HTTP/1.0" &&
            int.TryParse(status[1], NumberStyles.None, CultureInfo.InvariantCulture, out _), "DELIVERY_PROTOCOL");
        var code = int.Parse(status[1], CultureInfo.InvariantCulture);
        if (code is >= 500 and <= 599) throw new EndOfStreamException();
        Require(code == 200 && headers.Length <= 32, "DELIVERY_PROTOCOL");
        int? declared = null;
        foreach (var header in headers.Skip(1))
        {
            var separator = header.IndexOf(':');
            Require(separator > 0, "DELIVERY_PROTOCOL");
            var key = header[..separator];
            Require(!key.Equals("Transfer-Encoding", StringComparison.OrdinalIgnoreCase) &&
                !key.Equals("Content-Encoding", StringComparison.OrdinalIgnoreCase), "DELIVERY_PROTOCOL");
            if (!key.Equals("Content-Length", StringComparison.OrdinalIgnoreCase)) continue;
            Require(declared is null &&
                int.TryParse(header[(separator + 1)..].Trim(), NumberStyles.None, CultureInfo.InvariantCulture, out _),
                "DELIVERY_PROTOCOL");
            declared = int.Parse(header[(separator + 1)..].Trim(), CultureInfo.InvariantCulture);
        }
        return declared ?? throw new Rejected("DELIVERY_PROTOCOL");
    }

    private static byte[] ReadBounded(string path, int cap, CancellationToken token)
    {
        token.ThrowIfCancellationRequested();
        var info = new FileInfo(path);
        Require(info.LinkTarget is null, "ARTIFACT_PATH");
        using var stream = File.OpenRead(path);
        Require(stream.Length is > 0 && stream.Length <= cap, "ARTIFACT_SIZE");
        var bytes = new byte[(int)stream.Length];
        stream.ReadExactly(bytes);
        Require(stream.ReadByte() == -1, "ARTIFACT_SIZE");
        token.ThrowIfCancellationRequested();
        return bytes;
    }

    private static void VerifyArtifact(string path, Artifact artifact, CancellationToken token)
    {
        var bytes = ReadBounded(path, ArtifactLimit, token);
        Require(bytes.Length == artifact.Bytes, "ARTIFACT_SIZE");
        VerifyHash(bytes, artifact.Digest, "ARTIFACT_HASH");
    }

    private static void VerifyHash(byte[] bytes, string hex, string reason) =>
        Require(CryptographicOperations.FixedTimeEquals(SHA256.HashData(bytes), Convert.FromHexString(hex)), reason);

    private static List<Row> ReadProjection(string path, string backend, Manifest manifest, CancellationToken token,
        SqliteFault fault = SqliteFault.None)
    {
        List<string?[]> values;
        if (backend == "csv")
        {
            var csv = Utf8.GetString(ReadBounded(path, ArtifactLimit, token));
            var lines = csv.Split('\n', 2 * RowLimit + 3);
            Require(lines.Length is >= 4 and <= 2 * RowLimit + 2 && lines[0] == CsvHeader && lines[^1] == "", "CSV_FORMAT");
            values = lines[1..^1].Select(line =>
            {
                var cells = line.Split(',', 8);
                Require(cells.Length == 7, "CSV_FORMAT");
                return cells.Select((cell, index) => index == 6 && cell.Length == 0 ? null : cell).ToArray();
            }).ToList();
        }
        else
        {
            RequireNoSidecars(path);
            try
            {
                using var db = new Sqlite(path, token, fault);
                db.RequireQueryOnly();
                var schema = db.Read("SELECT type,name,tbl_name,sql FROM sqlite_schema WHERE name <> 'sqlite_autoindex_projection_1'",
                    4, 1, "SQLITE_SCHEMA", overflowReason: "SQLITE_SCHEMA");
                Require(schema.Count == 1 && schema[0].SequenceEqual(new[] { "table", "projection", "projection", Table }), "SQLITE_SCHEMA");
                Require(db.TryExecute("CREATE TABLE forbidden (value TEXT)") == 8, "SQLITE_WRITE");
                values = db.Read("SELECT instrument,time,open,high,low,close,volume FROM projection ORDER BY instrument COLLATE BINARY, time COLLATE BINARY LIMIT 241",
                    7, 2 * RowLimit, "SQLITE_QUERY", strictText: true);
            }
            finally
            {
                // Check for sidecars even when a native query fails.
                RequireNoSidecars(path);
            }
        }

        var rows = new List<Row>();
        var canonical = new StringBuilder(CsvHeader).Append('\n');
        var counts = new int[Instruments.Length];
        DateTimeOffset? previous = null;
        var current = -1;
        foreach (var v in values)
        {
            token.ThrowIfCancellationRequested();
            var index = Array.IndexOf(Instruments, v[0]);
            Require(index >= 0 && index >= current && ++counts[index] <= RowLimit, "ROW_ORDER");
            if (index != current) previous = null;
            var time = v[1] ?? "";
            Require(DateTimeOffset.TryParseExact(time, MinuteFormat, CultureInfo.InvariantCulture,
                DateTimeStyles.AssumeUniversal | DateTimeStyles.AdjustToUniversal, out var utc) &&
                Minute(utc) == time && utc.Date == FixtureTime.Date && utc.AddMinutes(1) <= FixtureTime &&
                (previous is null || previous < utc), "ROW_TIME");
            var open = Decimal(v[2], 4_000_000_000m, true);
            var high = Decimal(v[3], 4_000_000_000m, true);
            var low = Decimal(v[4], 4_000_000_000m, true);
            var close = Decimal(v[5], 4_000_000_000m, true);
            Require(low <= Math.Min(open, close) && high >= Math.Max(open, close), "ROW_OHLC");
            if (v[6] is { } volume) _ = Decimal(volume, 1_000_000_000_000m, false);
            rows.Add(new(v[0]!, time, utc, v[2]!, v[3]!, v[4]!, v[5]!, v[6]));
            canonical.AppendJoin(',', v).Append('\n');
            current = index;
            previous = utc;
        }
        Require(counts.All(count => count > 0), "ROW_COUNT");
        VerifyHash(Utf8.GetBytes(canonical.ToString()), manifest.Projection, "PROJECTION");
        return rows;
    }

    private static void RequireNoSidecars(string path)
    {
        var prefix = Path.GetFileName(path) + "-";
        Require(!Directory.EnumerateFileSystemEntries(Path.GetDirectoryName(path)!).Any(file =>
            Path.GetFileName(file).StartsWith(prefix, StringComparison.Ordinal)), "SQLITE_SIDECAR");
    }

    private static decimal Decimal(string? value, decimal max, bool positive)
    {
        Require(value is not null && Quantity.IsMatch(value) && decimal.TryParse(value, NumberStyles.AllowDecimalPoint,
            CultureInfo.InvariantCulture, out var n) && n <= max && (!positive || n > 0), "ROW_DECIMAL");
        return decimal.Parse(value!, CultureInfo.InvariantCulture);
    }

    private static async Task Handle(HttpContext context)
    {
        using var deadline = CancellationTokenSource.CreateLinkedTokenSource(context.RequestAborted);
        // Reserve 100 ms of the 4 s ceiling to observe cancellation and close TLS.
        deadline.CancelAfter(TimeSpan.FromMilliseconds(3900));
        var token = deadline.Token;
        var request = context.Request;
        if (request.Path == "/health" && request.Method == "GET" && !request.QueryString.HasValue)
        {
            await context.Response.WriteAsync("Alive", token);
            return;
        }
        var keys = request.Headers["X-API-Key"];
        if (keys.Count != 1 || keys[0] is not { Length: >= 16 and <= 256 } key ||
            key.Any(c => c is < '!' or > '~') ||
            !CryptographicOperations.FixedTimeEquals(KeyHash, SHA256.HashData(Encoding.ASCII.GetBytes(key))))
        {
            await Error(context, 401, "UNAUTHORIZED", null, token);
            return;
        }
        if (request.Path != "/v1/research/snapshot" || request.Method != "POST" || request.QueryString.HasValue)
        {
            var (status, code) = request.Path != "/v1/research/snapshot" ? (404, "NOT_FOUND")
                : request.Method != "POST" ? (405, "METHOD_NOT_ALLOWED") : (400, "MALFORMED_REQUEST");
            await Error(context, status, code, null, token);
            return;
        }
        var media = request.ContentType?.Split(';', StringSplitOptions.TrimEntries);
        if (media is null || !media[0].Equals("application/json", StringComparison.OrdinalIgnoreCase) ||
            media.Length > 2 || media.Length == 2 && !media[1].Equals("charset=utf-8", StringComparison.OrdinalIgnoreCase) ||
            request.Headers.ContentEncoding.Count > 0 &&
            !request.Headers.ContentEncoding.ToString().Equals("identity", StringComparison.OrdinalIgnoreCase))
        {
            await Error(context, 415, "UNSUPPORTED_MEDIA_TYPE", null, token);
            return;
        }
        if (!Gate.Wait(0))
        {
            await Error(context, 429, "RATE_LIMITED", null, token);
            return;
        }

        Query? query = null;
        try
        {
            Require(request.ContentLength is null or <= RequestBodyLimit, "REQUEST_TOO_LARGE");
            var body = new byte[RequestBodyLimit + 1];
            var length = 0;
            while (length < body.Length)
            {
                var count = await request.Body.ReadAsync(body.AsMemory(length), token);
                if (count == 0) break;
                length += count;
            }
            Require(length <= RequestBodyLimit, "REQUEST_TOO_LARGE");
            query = ParseQuery(body.AsMemory(0, length));
            var now = Now;
            var snapshot = active;
            if (snapshot is null || snapshot.Stale && now - snapshot.Validated > StaleLimit)
            {
                await Error(context, 503, "DATA_UNAVAILABLE", query, token);
                return;
            }
            var rows = ReadProjection(Mounted(snapshot.Id, snapshot.Artifact), snapshot.Backend, snapshot.Manifest, token)
                .Where(row => row.Instrument == query.Instrument).ToArray();
            var response = Success(snapshot, query, rows, now);
            token.ThrowIfCancellationRequested();
            context.Response.Headers["X-T03-Activation"] = snapshot.Stale ? "stale" : "ready";
            context.Response.Headers["X-T03-Backend"] = snapshot.Backend;
            await Write(context, 200, response, token);
        }
        catch (OperationCanceledException)
        {
            // A client that consumes the whole time budget gets a closed connection.
            context.Abort();
        }
        catch (BadHttpRequestException e)
        {
            await Error(context, e.StatusCode == 413 ? 413 : 400,
                e.StatusCode == 413 ? "REQUEST_TOO_LARGE" : "MALFORMED_REQUEST", query, token);
        }
        catch (Exception e) when (query is null && e is (JsonException or DecoderFallbackException))
        {
            await Error(context, 400, "MALFORMED_REQUEST", null, token);
        }
        catch (Rejected e)
        {
            var (status, code) = e.Code switch
            {
                "REQUEST_TOO_LARGE" => (413, e.Code),
                "UNSUPPORTED_INSTRUMENT" or "UNSUPPORTED_SCHEMA" or "INVALID_EPOCH" or "INVALID_IDENTITY" => (422, e.Code),
                "RESPONSE_TOO_LARGE" => (500, e.Code),
                _ => (503, "STORAGE_UNAVAILABLE")
            };
            await Error(context, status, code, query, token);
        }
        finally { Gate.Release(); }
    }

    private static Query ParseQuery(ReadOnlyMemory<byte> bytes)
    {
        using var json = ParseJson(bytes);
        var root = json.RootElement;
        Exact(root, "schemaVersion", "instrument", "requestEpoch", "knownIdentity");
        Require(Regex.IsMatch(Str(root, "schemaVersion"), @"\A1\.(?:0|[1-9][0-9]?)\z"), "UNSUPPORTED_SCHEMA");
        var instrument = Str(root, "instrument");
        Require(Instruments.Contains(instrument), "UNSUPPORTED_INSTRUMENT");
        var epoch = Str(root, "requestEpoch");
        Require(IsCounter(epoch), "INVALID_EPOCH");
        var known = root.GetProperty("knownIdentity");
        if (known.ValueKind == JsonValueKind.Null) return new(instrument, epoch, null);
        try
        {
            Exact(known, "generation", "version", "displayDate", "transformEpoch");
            var id = new Identity(Str(known, "generation"), Str(known, "version"),
                Str(known, "displayDate"), Str(known, "transformEpoch"));
            Require(Guid.TryParseExact(id.Generation, "D", out var generation) && generation != Guid.Empty &&
                generation.ToString("D") == id.Generation && IsCounter(id.Version) &&
                DateOnly.TryParseExact(id.DisplayDate, "yyyy-MM-dd", CultureInfo.InvariantCulture, DateTimeStyles.None, out var date) &&
                date.Year is >= 2000 and <= 2099 && IsCounter(id.TransformEpoch) && id.TransformEpoch != "0", "INVALID_IDENTITY");
            return new(instrument, epoch, id);
        }
        catch (JsonException) { throw new Rejected("INVALID_IDENTITY"); }
    }

    private static bool IsCounter(string value) => Counter.IsMatch(value) &&
        long.TryParse(value, NumberStyles.None, CultureInfo.InvariantCulture, out _);

    private static Dictionary<string, object?> Success(Active snapshot, Query query, Row[] rows, DateTimeOffset now)
    {
        var observed = Observation(now);
        var final = rows[^1];
        var id = new Identity(Generation, snapshot.Manifest.Version.ToString(CultureInfo.InvariantCulture), "2030-01-01", "1");
        var unchanged = query.Known == id;
        var body = new Dictionary<string, object?>
        {
            ["schemaVersion"] = "1.0", ["type"] = unchanged ? "unchanged" : "full",
            ["instrument"] = query.Instrument, ["requestEpoch"] = query.Epoch, ["observedAt"] = observed,
            ["identity"] = id, ["contract"] = new { researchAlgorithm = Research, transformAlgorithm = Transform, intervalSeconds = 60 },
            ["status"] = new
            {
                observedAt = observed, research = "Unavailable",
                freshness = now - final.OpenAt.AddMinutes(1) <= TimeSpan.FromSeconds(120) ? "Current" : "Stale",
                integrity = "Protected", classificationValidity = "Unavailable",
                lastCompletedCandleAt = final.Time, lastSuccessfulProviderPollAt = Observation(FixtureTime),
                lastCommitAt = Observation(FixtureTime), researchAsOfCandleAt = (string?)null
            }
        };
        if (unchanged) return body;

        var candles = new List<object>();
        var analytics = new List<object>();
        var classifications = new List<object>();
        var events = new List<object>();
        var unavailable = new List<object>();
        var gaps = new List<object>();
        var segment = "";
        var segmentIndex = 0;
        var segmentStart = rows[0].Time;
        DateTimeOffset? previousEnd = null;
        foreach (var row in rows)
        {
            if (previousEnd != row.OpenAt)
            {
                if (previousEnd is { } end)
                {
                    unavailable.Add(new { start = segmentStart, end = Minute(end) });
                    gaps.Add(new { start = Minute(end), end = row.Time });
                }
                segmentStart = row.Time;
                segmentIndex = 0;
                segment = Segment(query.Instrument, row.Time);
                events.Add(new { time = row.Time, segment, type = "SegmentStart", previousTrend = (string?)null,
                    trend = (string?)null, regime = (string?)null });
            }
            candles.Add(new { time = row.Time, segment, segmentIndex = (++segmentIndex).ToString(CultureInfo.InvariantCulture),
                open = row.Open, high = row.High, low = row.Low, close = row.Close, volume = row.Volume });
            var indicators = Indicators.ToDictionary(name => name, _ => (string?)null);
            indicators.Add("time", row.Time);
            analytics.Add(indicators);
            classifications.Add(new { time = row.Time, segment, validity = "Unavailable",
                trendScore = (int?)null, trend = (string?)null, regime = (string?)null });
            previousEnd = row.OpenAt.AddMinutes(1);
        }
        unavailable.Add(new { start = segmentStart, end = Minute(previousEnd!.Value) });
        body["candles"] = candles;
        body["analytics"] = analytics;
        body["classifications"] = classifications;
        body["events"] = events;
        body["researchUnavailableIntervals"] = unavailable;
        body["marketDataGapIntervals"] = gaps;
        return body;
    }

    private static string Segment(string instrument, string start) =>
        new Guid(SHA256.HashData(Encoding.ASCII.GetBytes(instrument + "|" + start)).AsSpan(0, 16)).ToString("D");

    private static Task Error(HttpContext context, int status, string code, Query? query, CancellationToken token)
    {
        if (context.Response.HasStarted || token.IsCancellationRequested)
        {
            context.Abort();
            return Task.CompletedTask;
        }
        return Write(context, status, new
        {
            schemaVersion = "1.0", type = "error", instrument = query?.Instrument, requestEpoch = query?.Epoch,
            observedAt = Observation(Now),
            error = new { code, message = "Request unavailable.", retryAfterSeconds = status is 429 or 503 ? (int?)1 : null }
        }, token);
    }

    private static async Task Write(HttpContext context, int status, object value, CancellationToken token)
    {
        var bytes = JsonSerializer.SerializeToUtf8Bytes(value, Wire);
        Require(bytes.Length <= ResponseLimit, "RESPONSE_TOO_LARGE");
        token.ThrowIfCancellationRequested();
        context.Response.StatusCode = status;
        context.Response.ContentType = "application/json; charset=utf-8";
        context.Response.ContentLength = bytes.Length;
        context.Response.Headers.CacheControl = "no-store";
        await context.Response.Body.WriteAsync(bytes, token);
    }

    private static JsonDocument ParseJson(ReadOnlyMemory<byte> bytes)
    {
        _ = Utf8.GetCharCount(bytes.Span);
        if (bytes.Span.StartsWith("\uFEFF"u8)) throw new JsonException();
        return JsonDocument.Parse(bytes, new JsonDocumentOptions { MaxDepth = 8 });
    }

    private static void Exact(JsonElement element, params string[] fields)
    {
        if (element.ValueKind != JsonValueKind.Object || !element.EnumerateObject().Select(p => p.Name)
                .Order(StringComparer.Ordinal).SequenceEqual(fields.Order(StringComparer.Ordinal)))
            throw new JsonException();
    }

    private static string Str(JsonElement e, string field)
    {
        var value = e.GetProperty(field);
        return value.ValueKind == JsonValueKind.String ? value.GetString()! : throw new JsonException();
    }

    private static string Minute(DateTimeOffset time) => time.ToString(MinuteFormat, CultureInfo.InvariantCulture);
    private static string Observation(DateTimeOffset time) => time.ToString(ObservationFormat, CultureInfo.InvariantCulture);
    private static void Report(object evidence) => Console.WriteLine(JsonSerializer.Serialize(evidence, Wire));
    private static void Require(bool condition, string code)
    {
        if (!condition) throw new Rejected(code);
    }

    [DllImport("libc")]
    private static extern uint geteuid();

    private sealed class Sqlite : IDisposable
    {
        private IntPtr db;
        private readonly CancellationToken token;
        private readonly Progress progress;
        private readonly Authorizer? authorizer;

        public Sqlite(string path, CancellationToken cancellation, SqliteFault fault)
        {
            token = cancellation;
            progress = _ => token.IsCancellationRequested ? 1 : 0;
            const int readOnlyAndUri = 0x00000001 | 0x00000040;
            if (sqlite3_open_v2("file:" + path + "?mode=ro&immutable=1", out db, readOnlyAndUri, IntPtr.Zero) != 0 ||
                sqlite3_db_readonly(db, "main") != 1)
            {
                Dispose();
                throw new Rejected("SQLITE_OPEN");
            }
            sqlite3_progress_handler(db, 100, progress, IntPtr.Zero);
            if (fault != SqliteFault.None)
            {
                authorizer = (_, action, name, arg, _, _) => AuthorizeFixture(fault, action, name, arg);
                if (sqlite3_set_authorizer(db, authorizer, IntPtr.Zero) != 0)
                {
                    Dispose();
                    throw new Rejected("SQLITE_AUTHORIZER");
                }
            }
        }

        private static int AuthorizeFixture(SqliteFault fault, int action, IntPtr name, IntPtr arg)
        {
            const int pragma = 19; // SQLITE_PRAGMA
            const int read = 20;   // SQLITE_READ
            const int deny = 1;    // SQLITE_DENY
            if (action == pragma && Marshal.PtrToStringUTF8(name) == "query_only")
            {
                if (fault == SqliteFault.QueryOnlySetup && arg != IntPtr.Zero ||
                    fault == SqliteFault.QueryOnlyReadback && arg == IntPtr.Zero)
                    return deny;
            }
            if (fault == SqliteFault.ProjectionRead && action == read && Marshal.PtrToStringUTF8(name) == "projection")
                return deny;
            return 0;
        }

        public void RequireQueryOnly()
        {
            const string failure = "SQLITE_QUERY_ONLY";
            Check(TryExecute("PRAGMA trusted_schema=OFF; PRAGMA temp_store=MEMORY; PRAGMA query_only=ON"), failure);
            var rc = sqlite3_prepare_v2(db, "PRAGMA query_only", -1, out var stmt, IntPtr.Zero);
            try
            {
                Check(rc, failure);
                rc = sqlite3_step(stmt);
                token.ThrowIfCancellationRequested();
                Require(rc == 100 && sqlite3_column_count(stmt) == 1 && sqlite3_column_type(stmt, 0) == 1 &&
                    sqlite3_column_int64(stmt, 0) == 1, failure);
                rc = sqlite3_step(stmt);
                token.ThrowIfCancellationRequested();
                Require(rc == 101, failure);
            }
            finally { if (stmt != IntPtr.Zero) _ = sqlite3_finalize(stmt); }
        }

        public int TryExecute(string sql)
        {
            token.ThrowIfCancellationRequested();
            var result = sqlite3_exec(db, sql, IntPtr.Zero, IntPtr.Zero, IntPtr.Zero);
            token.ThrowIfCancellationRequested();
            return result;
        }

        public List<string?[]> Read(string sql, int columns, int limit, string nativeFailure, bool strictText = false,
            string overflowReason = "ROW_COUNT")
        {
            var rows = new List<string?[]>();
            var rc = sqlite3_prepare_v2(db, sql, -1, out var stmt, IntPtr.Zero);
            try
            {
                Check(rc, nativeFailure);
                Require(sqlite3_column_count(stmt) == columns, "SQLITE_SCHEMA");
                while ((rc = sqlite3_step(stmt)) == 100)
                {
                    token.ThrowIfCancellationRequested();
                    Require(rows.Count < limit, overflowReason);
                    var row = new string?[columns];
                    for (var i = 0; i < columns; i++)
                    {
                        var type = sqlite3_column_type(stmt, i);
                        if (type == 5 && strictText && i == 6) continue;
                        Require(type == 3 || !strictText && type == 1, "SQLITE_TYPE");
                        var pointer = sqlite3_column_text(stmt, i);
                        var length = sqlite3_column_bytes(stmt, i);
                        Require(pointer != IntPtr.Zero && length is > 0 and <= 512, "SQLITE_TYPE");
                        var bytes = new byte[length];
                        Marshal.Copy(pointer, bytes, 0, length);
                        row[i] = Utf8.GetString(bytes);
                    }
                    rows.Add(row);
                }
                Check(rc == 101 ? 0 : rc, nativeFailure);
                return rows;
            }
            finally { if (stmt != IntPtr.Zero) _ = sqlite3_finalize(stmt); }
        }

        private void Check(int rc, string failure)
        {
            token.ThrowIfCancellationRequested();
            Require(rc == 0, failure);
        }

        public void Dispose()
        {
            if (db != IntPtr.Zero) _ = sqlite3_close_v2(db);
            db = IntPtr.Zero;
            GC.KeepAlive(progress);
            GC.KeepAlive(authorizer);
        }

        [UnmanagedFunctionPointer(CallingConvention.Cdecl)]
        private delegate int Progress(IntPtr arg);
        [UnmanagedFunctionPointer(CallingConvention.Cdecl)]
        private delegate int Authorizer(IntPtr context, int action, IntPtr name, IntPtr arg, IntPtr database, IntPtr source);
        [DllImport("libsqlite3.so.0")]
        private static extern int sqlite3_open_v2([MarshalAs(UnmanagedType.LPUTF8Str)] string name, out IntPtr db, int flags, IntPtr vfs);
        [DllImport("libsqlite3.so.0")]
        private static extern int sqlite3_db_readonly(IntPtr db, [MarshalAs(UnmanagedType.LPUTF8Str)] string name);
        [DllImport("libsqlite3.so.0")]
        private static extern void sqlite3_progress_handler(IntPtr db, int steps, Progress progress, IntPtr arg);
        [DllImport("libsqlite3.so.0")]
        private static extern int sqlite3_set_authorizer(IntPtr db, Authorizer authorize, IntPtr context);
        [DllImport("libsqlite3.so.0")]
        private static extern int sqlite3_exec(IntPtr db, [MarshalAs(UnmanagedType.LPUTF8Str)] string sql, IntPtr callback, IntPtr arg, IntPtr error);
        [DllImport("libsqlite3.so.0")]
        private static extern int sqlite3_prepare_v2(IntPtr db, [MarshalAs(UnmanagedType.LPUTF8Str)] string sql, int length, out IntPtr stmt, IntPtr tail);
        [DllImport("libsqlite3.so.0")]
        private static extern int sqlite3_column_count(IntPtr stmt);
        [DllImport("libsqlite3.so.0")]
        private static extern int sqlite3_step(IntPtr stmt);
        [DllImport("libsqlite3.so.0")]
        private static extern int sqlite3_column_type(IntPtr stmt, int column);
        [DllImport("libsqlite3.so.0")]
        private static extern long sqlite3_column_int64(IntPtr stmt, int column);
        [DllImport("libsqlite3.so.0")]
        private static extern IntPtr sqlite3_column_text(IntPtr stmt, int column);
        [DllImport("libsqlite3.so.0")]
        private static extern int sqlite3_column_bytes(IntPtr stmt, int column);
        [DllImport("libsqlite3.so.0")]
        private static extern int sqlite3_finalize(IntPtr stmt);
        [DllImport("libsqlite3.so.0")]
        private static extern int sqlite3_close_v2(IntPtr db);
    }
}
