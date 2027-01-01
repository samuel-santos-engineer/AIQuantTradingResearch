using System.Diagnostics;
using System.Globalization;
using System.Net;
using System.Net.Security;
using System.Numerics;
using System.Security.Cryptography;
using System.Security.Cryptography.X509Certificates;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;
using Microsoft.Data.Sqlite;

// Synthetic screen only. One independently pinned revision per process, no stale fallback.
// An external supervisor starts this published assembly inside the serving limits
// before relaying a single trusted control line. No command or path is accepted.
internal static class Program
{
    private static readonly CultureInfo Inv = CultureInfo.InvariantCulture;
    private static readonly UTF8Encoding Utf8 = new(false, true);
    private const string Minute = "yyyy-MM-dd'T'HH:mm':00Z'";
    private const string Instant = "yyyy-MM-dd'T'HH:mm:ss.ffffff'Z'";
    private const int Limit = 16 << 20;
    private static readonly string[] Symbols = ["BTC/USD", "ETH/USD"];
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

    private static void Require(bool ok)
    {
        if (!ok) throw new InvalidDataException();
    }

    private static string Hash(byte[] bytes) => Convert.ToHexString(SHA256.HashData(bytes));
    private static string Stamp(DateTimeOffset value) => value.UtcDateTime.ToString(Instant, Inv);
    private static DateTimeOffset Parse(string value, string format) =>
        DateTimeOffset.ParseExact(value, format, Inv, DateTimeStyles.AssumeUniversal | DateTimeStyles.AdjustToUniversal);

    private static bool Counter(string value) =>
        long.TryParse(value, NumberStyles.None, Inv, out var n) && n.ToString(Inv) == value;

    private static bool Uuid(string value) =>
        Guid.TryParseExact(value, "D", out var id) && id != Guid.Empty && value == id.ToString("D");

    private static object? Decode(string column, string? text)
    {
        if (text is null)
        {
            Require(column.EndsWith('?'));
            return null;
        }
        Require(text.Length is > 0 and <= 64);
        switch (column.TrimEnd('?'))
        {
            case "generation": case "segment": Require(Uuid(text)); break;
            case "version": case "segmentIndex": case "transformEpoch": Require(Counter(text) && text != "0"); break;
            case "displayDate": _ = DateOnly.ParseExact(text, "yyyy-MM-dd", Inv); break;
            case "time": case "start": case "end": case "lastCompletedCandleAt": case "researchAsOfCandleAt":
                _ = Parse(text, Minute); break;
            case "lastSuccessfulProviderPollAt": case "lastCommitAt": _ = Parse(text, Instant); break;
            case "research": Require(text == "Ready"); break;
            case "integrity": Require(text == "Protected"); break;
            case "classificationValidity": Require(text == "Valid"); break;
            case "validity": Require(text is "Valid" or "Unavailable"); break;
            case "type": Require(text is "SegmentStart" or "TrendTransition"); break;
            case "trendScore":
                var score = int.Parse(text, Inv);
                Require(score is >= -3 and <= 3 && text == score.ToString(Inv));
                return score;
            case "previousTrend": case "trend": Require(text is "Neutral" or "Bullish" or "Bearish"); break;
            case "regime": Require(text is "Ranging" or "Volatile" or "Trending" or "Undetermined"); break;
            default:
                Require(Regex.IsMatch(text, @"\A-?(0|[1-9][0-9]{0,24})\.[0-9]{12}\z") && text != "-0.000000000000");
                break;
        }
        return text;
    }

    private sealed class Projection
    {
        public Dictionary<string, object?> Meta { get; } = new();
        public List<Dictionary<string, object?>>[] Rows { get; } =
            Enumerable.Range(0, 6).Select(_ => new List<Dictionary<string, object?>>()).ToArray();

        public void Append(int table, long pos, string?[] cells)
        {
            Require(cells.Length == Columns[table].Length && pos >= 0 && pos < 2000);
            var row = new Dictionary<string, object?>();
            for (int i = 0; i < cells.Length; i++)
            {
                var column = Columns[table][i];
                row.Add(column.TrimEnd('?'), Decode(column, cells[i]));
            }
            if (table == 0)
            {
                Require(pos == 0 && Meta.Count == 0);
                foreach (var item in row) Meta.Add(item.Key, item.Value);
            }
            else
            {
                Require(pos == Rows[table - 1].Count);
                Rows[table - 1].Add(row);
            }
        }

        public string Field(string name) => (string)Meta[name]!;
        public Dictionary<string, object?> Response(string symbol, string epoch, DateTimeOffset now, bool unchanged)
        {
            Require(Field("displayDate") == Stamp(now)[..10]);
            var status = new Dictionary<string, object?>
            {
                ["observedAt"] = Stamp(now), ["research"] = Field("research"),
                ["freshness"] = now - Parse(Field("lastCompletedCandleAt"), Minute).AddMinutes(1)
                    <= TimeSpan.FromSeconds(120) ? "Current" : "Stale"
            };
            foreach (var field in Columns[0].Skip(5)) status.Add(field, Field(field));
            var response = new Dictionary<string, object?>
            {
                ["schemaVersion"] = "1.0", ["type"] = unchanged ? "unchanged" : "full",
                ["instrument"] = symbol, ["requestEpoch"] = epoch, ["observedAt"] = Stamp(now),
                ["identity"] = Columns[0].Take(4).ToDictionary(k => k, Field),
                ["contract"] = new { researchAlgorithm = "aiq-r115-research-v1", transformAlgorithm = "aiq-r115-transform-v1", intervalSeconds = 60 },
                ["status"] = status
            };
            if (!unchanged)
                for (int i = 0; i < Rows.Length; i++) response.Add(Tables[i + 1], Rows[i]);
            return response;
        }
    }

    private sealed record Artifact(string File, string Backend, DateTimeOffset Issued, DateTimeOffset Expires,
        string BodyHash, string[] Expected)
    {
        public bool Current(DateTimeOffset now) => Issued <= now && now < Expires && Stamp(now)[..10] == Stamp(Issued)[..10];

        public void Stable()
        {
            var only = Directory.EnumerateFileSystemEntries(Path.GetDirectoryName(File)!).Single();
            var info = new FileInfo(File);
            Require(only == File && info.LinkTarget is null && info.Length is > 0 and <= Limit);
            Require(Hash(System.IO.File.ReadAllBytes(File)) == BodyHash);
        }

        public Projection[] Read()
        {
            Stable();
            Projection[] pair = [new(), new()];
            if (Backend == "sqlite") ReadSqlite(pair); else ReadCsv(pair);
            Stable();
            for (int i = 0; i < pair.Length; i++)
            {
                var p = pair[i];
                Require(p.Rows.Take(3).All(r => r.Count == 1000) && p.Rows.Skip(3).All(r => r.Count > 0));
                // The trusted digests come from separate Worker reads, never the downloaded rows.
                if (Hash(JsonSerializer.SerializeToUtf8Bytes(p.Response(Symbols[i], "1", Issued, false))) != Expected[i])
                    throw new Rejected("projection");
            }
            foreach (var key in new[] { "generation", "displayDate", "transformEpoch" })
                Require(pair[0].Field(key) == pair[1].Field(key));
            return pair;
        }

        private void ReadSqlite(Projection[] pair)
        {
            using var db = new SqliteConnection(new SqliteConnectionStringBuilder
            {
                DataSource = new Uri(File).AbsoluteUri + "?immutable=1", Mode = SqliteOpenMode.ReadOnly,
                Pooling = false, Cache = SqliteCacheMode.Private
            }.ToString());
            db.Open();
            using var cmd = db.CreateCommand();
            cmd.CommandTimeout = 1;
            cmd.CommandText = "PRAGMA query_only=ON; PRAGMA trusted_schema=OFF; PRAGMA temp_store=MEMORY";
            cmd.ExecuteNonQuery();
            cmd.CommandText = "PRAGMA query_only";
            Require(cmd.ExecuteScalar() is 1L);
            cmd.CommandText = "SELECT type,name,sql FROM sqlite_schema ORDER BY rowid";
            using (var schema = cmd.ExecuteReader())
            {
                for (int i = 0; i < Tables.Length; i++)
                    Require(schema.Read() && schema.GetString(0) == "table" && schema.GetString(1) == Tables[i] && schema.GetString(2) == Ddl(i));
                Require(!schema.Read());
            }
            for (int i = 0; i < Tables.Length; i++)
            {
                cmd.CommandText = $"SELECT * FROM {Tables[i]} ORDER BY symbol,pos";
                using var reader = cmd.ExecuteReader();
                while (reader.Read())
                {
                    int index = Array.IndexOf(Symbols, reader.GetString(0));
                    Require(index >= 0);
                    var cells = new string?[Columns[i].Length];
                    for (int j = 0; j < cells.Length; j++)
                    {
                        var value = reader.GetValue(j + 2);
                        Require(value is DBNull || (Columns[i][j] == "trendScore?" ? value is long : value is string));
                        cells[j] = value is DBNull ? null : Convert.ToString(value, Inv);
                    }
                    pair[index].Append(i, reader.GetInt64(1), cells);
                }
            }
        }

        private void ReadCsv(Projection[] pair)
        {
            // Seven canonical UTF-8 LF sections, each with its own exact header.
            var lines = Utf8.GetString(System.IO.File.ReadAllBytes(File)).Split('\n');
            int cursor = 0;
            for (int i = 0; i < Tables.Length; i++)
            {
                if (lines[cursor++] != "symbol,pos," + string.Join(",", Columns[i].Select(k => k.TrimEnd('?'))))
                    throw new Rejected("schema");
                int last = 0;
                while (cursor < lines.Length - 1 && !lines[cursor].StartsWith("symbol,", StringComparison.Ordinal))
                {
                    var fields = lines[cursor++].Split(',');
                    int index = Array.IndexOf(Symbols, fields[0]);
                    Require(index >= last && Counter(fields[1]));
                    last = index;
                    pair[index].Append(i, long.Parse(fields[1], Inv), fields.Skip(2).Select(x => x == "" ? null : x).ToArray());
                }
            }
            Require(cursor == lines.Length - 1 && lines[cursor] == "");
        }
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

    private sealed class Rejected(string reason) : Exception(reason) { }

    private static async Task<Artifact> Acquire(string[] control, string folder)
    {
        using var trust = X509CertificateLoader.LoadCertificate(Convert.FromBase64String(control[1]));
        using var client = Client(int.Parse(control[0], Inv), trust, 10);
        client.DefaultRequestHeaders.Add("X-API-Key", control[2]);
        using var response = await client.GetAsync("pair");
        if (response.StatusCode == HttpStatusCode.ServiceUnavailable) throw new Rejected("outage");
        Require(response.StatusCode == HttpStatusCode.OK);
        var wire = await response.Content.ReadAsByteArrayAsync();
        Require(wire.Length is > 0 and <= Limit && wire.Length == response.Content.Headers.ContentLength);
        int split = Array.IndexOf(wire, (byte)10);
        Require(split is > 0 and <= 512);
        var manifest = wire[..split];
        if (Hash(manifest) != control[3]) throw new Rejected("manifest");
        var fields = Utf8.GetString(manifest).Split('|');
        Require(fields.Length == 7 && fields[0] == "T03/1" && fields[1] is "sqlite" or "csv" &&
            fields[2] is "1" or "2");
        var issued = Parse(fields[3], Instant);
        var expires = Parse(fields[4], Instant);
        Require(expires == issued.AddMinutes(8));
        var body = wire[(split + 1)..];
        Require(fields[5] == body.Length.ToString(Inv));
        if (Hash(body) != fields[6]) throw new Rejected("tamper");
        if (fields[1] == "sqlite")
        {
            // Reject WAL-format input before opening any SQLite connection.
            Require(body.Length >= 100 && body[18] == 1 && body[19] == 1);
        }
        var path = Path.Combine(folder, "pair." + fields[1]);
        var artifact = new Artifact(path, fields[1], issued, expires, fields[6], [control[4], control[5]]);
        if (!artifact.Current(DateTimeOffset.UtcNow)) throw new Rejected("expired");
        await File.WriteAllBytesAsync(path, body);
        if (OperatingSystem.IsLinux())
        {
            File.SetUnixFileMode(path, UnixFileMode.UserRead);
            File.SetUnixFileMode(folder, UnixFileMode.UserRead | UnixFileMode.UserExecute);
        }
        return artifact;
    }

    private const int RequestLimit = 4096;

    // Standalone copy of the D4 ResearchSnapshotJson.Parse envelope checks.
    // Never pass a stream to JsonDocument: it can consume a forbidden BOM.
    private static JsonDocument ParseEnvelope(byte[] bytes)
    {
        if (bytes.AsSpan().StartsWith(Encoding.UTF8.Preamble)) throw new JsonException();
        _ = new UTF8Encoding(false, true).GetString(bytes);
        var reader = new Utf8JsonReader(bytes, new JsonReaderOptions { MaxDepth = 8 });
        var objects = new Stack<HashSet<string>?>(); var counts = new Stack<int>(); var tokens = 0;
        while (reader.Read())
        {
            if (++tokens > 250000) throw new JsonException();
            if (reader.TokenType is JsonTokenType.StartObject or JsonTokenType.StartArray)
            {
                CountValue(); objects.Push(reader.TokenType == JsonTokenType.StartObject ? new(StringComparer.Ordinal) : null); counts.Push(0);
            }
            else if (reader.TokenType is JsonTokenType.EndObject or JsonTokenType.EndArray) { objects.Pop(); counts.Pop(); }
            else if (reader.TokenType == JsonTokenType.PropertyName)
            {
                if (reader.ValueSpan.Length > 384) throw new JsonException();
                var key = reader.GetString()!; Unicode(key);
                if (Encoding.UTF8.GetByteCount(key) > 64 || objects.Peek() is not { } set || !set.Add(key) || set.Count > 32) throw new JsonException();
            }
            else
            {
                CountValue();
                if (reader.TokenType == JsonTokenType.String)
                { if (reader.ValueSpan.Length > 1536) throw new JsonException(); var value = reader.GetString()!; Unicode(value); if (Encoding.UTF8.GetByteCount(value) > 256) throw new JsonException(); }
                if (reader.TokenType == JsonTokenType.Number)
                {
                    var lexeme = Encoding.UTF8.GetString(reader.ValueSpan);
                    if (lexeme.Length > 64) throw new JsonException();
                    var parts = lexeme.ToLowerInvariant().Split('e'); var exponent = parts.Length == 1 ? 0 : int.TryParse(parts[1], NumberStyles.AllowLeadingSign, CultureInfo.InvariantCulture, out var parsedExponent) ? parsedExponent : throw new JsonException();
                    if (exponent is < -24 or > 24) throw new JsonException();
                    var dot = parts[0].IndexOf('.'); var fraction = dot < 0 ? 0 : parts[0].Length - dot - 1;
                    var integer = BigInteger.Parse(parts[0].Replace(".", "", StringComparison.Ordinal), CultureInfo.InvariantCulture);
                    var shift = exponent - fraction;
                    if (shift >= 0 ? BigInteger.Abs(integer) * BigInteger.Pow(10, shift) > BigInteger.Pow(10, 24) :
                        BigInteger.Abs(integer) > BigInteger.Pow(10, 24 - shift)) throw new JsonException();
                }
            }
        }
        return JsonDocument.Parse(bytes, new JsonDocumentOptions { MaxDepth = 8, AllowDuplicateProperties = false });
        void CountValue()
        {
            if (objects.Count == 0 || objects.Peek() is not null) return;
            var n = counts.Pop() + 1; if (n > 2048) throw new JsonException(); counts.Push(n);
        }
    }
    private static void Unicode(string value)
    {
        for (var i = 0; i < value.Length; i++)
            if (char.IsSurrogate(value[i]) && (!char.IsHighSurrogate(value[i]) || ++i >= value.Length || !char.IsLowSurrogate(value[i]))) throw new JsonException();
    }

    private static void Exact(JsonElement obj, params string[] keys)
    {
        Require(obj.ValueKind == JsonValueKind.Object &&
            obj.EnumerateObject().Select(p => p.Name).Order().SequenceEqual(keys.Order()));
    }

    private static async Task Error(HttpContext ctx, int status, string code)
    {
        ctx.Response.StatusCode = status;
        await ctx.Response.WriteAsJsonAsync(new
        {
            schemaVersion = "1.0", type = "error", instrument = (string?)null, requestEpoch = (string?)null,
            observedAt = Stamp(DateTimeOffset.UtcNow),
            error = new { code, message = "Request unavailable.", retryAfterSeconds = status == 503 ? (int?)1 : null }
        });
    }

    private static async Task Query(HttpContext ctx, Artifact artifact, byte[] key)
    {
        var start = Stopwatch.StartNew();
        var request = ctx.Request;
        var header = request.Headers["X-API-Key"];
        if (header.Count != 1 || !CryptographicOperations.FixedTimeEquals(key, SHA256.HashData(Utf8.GetBytes(header.ToString()))))
        {
            await Error(ctx, 401, "UNAUTHORIZED");
            return;
        }
        using var deadline = CancellationTokenSource.CreateLinkedTokenSource(ctx.RequestAborted);
        deadline.CancelAfter(TimeSpan.FromSeconds(2));
        if (!artifact.Current(DateTimeOffset.UtcNow))
        {
            await Error(ctx, 503, "DATA_UNAVAILABLE");
            return;
        }
        string symbol, epoch;
        JsonElement known;
        try
        {
            Require(request.IsHttps && request.Path.Value == "/v1/research/snapshot" && !request.QueryString.HasValue);
            var content = request.ContentType?.Split(';', StringSplitOptions.TrimEntries);
            if (content is null || !content[0].Equals("application/json", StringComparison.OrdinalIgnoreCase) ||
                content.Length > 2 || content.Length == 2 && !content[1].Equals("charset=utf-8", StringComparison.OrdinalIgnoreCase) ||
                request.Headers.ContentEncoding.Count > 0 && !request.Headers.ContentEncoding.ToString().Equals("identity", StringComparison.OrdinalIgnoreCase))
            {
                await Error(ctx, 415, "UNSUPPORTED_MEDIA_TYPE");
                return;
            }
            if (request.ContentLength > RequestLimit)
            {
                await Error(ctx, 413, "REQUEST_TOO_LARGE");
                return;
            }
            var buffer = new byte[RequestLimit + 1];
            int length = 0;
            while (true)
            {
                int count = await request.Body.ReadAsync(buffer.AsMemory(length), deadline.Token);
                if (count == 0) break;
                length += count;
                if (length > RequestLimit)
                {
                    await Error(ctx, 413, "REQUEST_TOO_LARGE");
                    return;
                }
            }
            deadline.Token.ThrowIfCancellationRequested();
            using var doc = ParseEnvelope(buffer[..length]);
            var root = doc.RootElement;
            Exact(root, "schemaVersion", "instrument", "requestEpoch", "knownIdentity");
            static string Text(JsonElement obj, string name) => obj.GetProperty(name).GetString() ?? throw new JsonException();
            if (!Regex.IsMatch(Text(root, "schemaVersion"), @"\A1\.(?:0|[1-9][0-9]?)\z"))
            {
                await Error(ctx, 422, "UNSUPPORTED_SCHEMA");
                return;
            }
            symbol = Text(root, "instrument");
            if (!Symbols.Contains(symbol))
            {
                await Error(ctx, 422, "UNSUPPORTED_INSTRUMENT");
                return;
            }
            epoch = Text(root, "requestEpoch");
            if (!Counter(epoch))
            {
                await Error(ctx, 422, "INVALID_EPOCH");
                return;
            }
            known = root.GetProperty("knownIdentity").Clone();
            if (known.ValueKind != JsonValueKind.Null)
            {
                try
                {
                    Exact(known, "generation", "version", "displayDate", "transformEpoch");
                    var transform = Text(known, "transformEpoch");
                    Require(Uuid(Text(known, "generation")) && Counter(Text(known, "version")) &&
                        DateOnly.TryParseExact(Text(known, "displayDate"), "yyyy-MM-dd", Inv, DateTimeStyles.None, out var date) &&
                        date.Year is >= 2000 and <= 2099 && Counter(transform) && transform != "0");
                }
                catch (Exception ex) when (ex is InvalidDataException or InvalidOperationException or JsonException)
                {
                    await Error(ctx, 422, "INVALID_IDENTITY");
                    return;
                }
            }
        }
        catch (Microsoft.AspNetCore.Http.BadHttpRequestException e)
        {
            if (e.StatusCode == 413) await Error(ctx, 413, "REQUEST_TOO_LARGE");
            else await Error(ctx, 400, "MALFORMED_REQUEST");
            return;
        }
        catch (Exception e) when (e is InvalidDataException or InvalidOperationException or JsonException
            or DecoderFallbackException or FormatException or OverflowException)
        {
            await Error(ctx, 400, "MALFORMED_REQUEST");
            return;
        }

        var current = artifact.Read()[Array.IndexOf(Symbols, symbol)];
        bool same = false;
        if (known.ValueKind != JsonValueKind.Null && known.GetProperty("generation").GetString() == current.Field("generation"))
        {
            string Prior(string k) => known.GetProperty(k).GetString()!;
            bool future = string.CompareOrdinal(Prior("displayDate"), current.Field("displayDate")) > 0 ||
                long.Parse(Prior("transformEpoch"), Inv) > long.Parse(current.Field("transformEpoch"), Inv);
            if (future || long.Parse(Prior("version"), Inv) > long.Parse(current.Field("version"), Inv))
            {
                await Error(ctx, 503, future ? "UNTRUSTED_TIME" : "DATA_UNAVAILABLE");
                return;
            }
            same = Columns[0].Take(4).All(k => Prior(k) == current.Field(k));
        }
        var now = DateTimeOffset.UtcNow;
        Require(artifact.Current(now));
        var bytes = JsonSerializer.SerializeToUtf8Bytes(current.Response(symbol, epoch, now, same));
        Require(bytes.Length <= 4 << 20 && artifact.Current(DateTimeOffset.UtcNow) && start.Elapsed < TimeSpan.FromSeconds(2));
        ctx.Response.ContentType = "application/json; charset=utf-8";
        ctx.Response.ContentLength = bytes.Length;
        await ctx.Response.Body.WriteAsync(bytes, deadline.Token);
    }

    private static async Task<int> Main()
    {
        var startup = Stopwatch.StartNew();
        var transfer = new Stopwatch();
        try
        {
            var line = await Console.In.ReadLineAsync().WaitAsync(TimeSpan.FromSeconds(10));
            Require(line is { Length: > 0 and <= 4096 });
            var control = line!.Split(' ');
            Require(control.Length == 6 && control.Skip(2).All(x => Regex.IsMatch(x, @"\A[A-F0-9]{64}\z")));
            var folder = Directory.CreateTempSubdirectory("pair-").FullName;
            try
            {
                Artifact artifact;
                transfer.Start();
                try { artifact = await Acquire(control, folder); }
                finally { transfer.Stop(); }
                Require(transfer.Elapsed <= TimeSpan.FromSeconds(10));
                _ = artifact.Read();
                using var certificate = Certificate();
                var builder = WebApplication.CreateBuilder();
                builder.Logging.ClearProviders();
                builder.WebHost.ConfigureKestrel(k =>
                {
                    k.Limits.MaxRequestBodySize = RequestLimit;
                    k.Listen(IPAddress.Loopback, 0, o => o.UseHttps(certificate));
                });
                await using var app = builder.Build();
                var secret = SHA256.HashData(Utf8.GetBytes(control[2]));
                using var gate = new SemaphoreSlim(1, 1);
                int failed = 0;
                app.MapPost("/v1/research/snapshot", async (HttpContext context) =>
                {
                    if (!gate.Wait(0)) { await Error(context, 429, "RATE_LIMITED"); return; }
                    try { await Query(context, artifact, secret); }
                    catch { Interlocked.Exchange(ref failed, 1); context.Abort(); }
                    finally { gate.Release(); }
                });
                await app.StartAsync();
                Require(startup.Elapsed <= TimeSpan.FromSeconds(30) && artifact.Current(DateTimeOffset.UtcNow));
                var port = new Uri(app.Urls.Single()).Port;
                Console.WriteLine(FormattableString.Invariant($"ready {port} {Convert.ToBase64String(certificate.RawData)} {transfer.ElapsedMilliseconds} {startup.ElapsedMilliseconds} {new FileInfo(artifact.File).Length}"));
                Require(await Console.In.ReadLineAsync().WaitAsync(TimeSpan.FromSeconds(70)) == "stop");
                await app.StopAsync();
                Require(failed == 0);
                artifact.Stable();
            }
            finally
            {
                if (OperatingSystem.IsLinux())
                    File.SetUnixFileMode(folder, UnixFileMode.UserRead | UnixFileMode.UserWrite | UnixFileMode.UserExecute);
                Directory.Delete(folder, true);
                Require(!Directory.Exists(folder));
            }
            Console.WriteLine("clean");
            return 0;
        }
        catch (Rejected e) when (transfer.Elapsed <= TimeSpan.FromSeconds(10))
        {
            Console.WriteLine(FormattableString.Invariant($"reject {e.Message} {transfer.ElapsedMilliseconds}"));
            return 2;
        }
        catch { Console.WriteLine("failed"); return 1; }
    }
}
