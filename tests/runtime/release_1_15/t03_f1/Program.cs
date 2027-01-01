using System.Diagnostics;
using System.Globalization;
using System.Net;
using System.Net.Security;
using System.Net.Sockets;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Security.Cryptography.X509Certificates;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;
using System.Text.RegularExpressions;

// One outbound-only synthetic challenge. No Azure control plane or inbound F1 route.
// A separately admitted controller must atomically consume the ticket once, bind
// it to this exact image and rollback plan, supervise limits through exit and
// reject missing terminal evidence. A receipt alone never qualifies the target.
internal static class Program
{
    const int MiB = 1 << 20;
    const string Stage = "/stage", Server = "/opt/t03/server/T03FullPair.dll";
    const string Stamp = "yyyy-MM-dd'T'HH:mm:ss.ffffff'Z'";
    static readonly CultureInfo Inv = CultureInfo.InvariantCulture;
    static readonly UTF8Encoding Utf8 = new(false, true);
    static readonly Stopwatch Wall = Stopwatch.StartNew();
    static readonly CancellationTokenSource Lifetime = new(TimeSpan.FromSeconds(465));
    static readonly CancellationToken Token = Lifetime.Token;
    static readonly string[] Symbols = ["BTC/USD", "ETH/USD"];
    static readonly List<string> Evidence = [];
    static readonly Dictionary<string, JsonObject> Prior = [];
    static int requests;
    static long peak, cpu, disk;
    static DateTimeOffset expires;
    static string phase = "admission";

    static void Check(bool ok)
    {
        if (!ok) throw new InvalidDataException();
    }

    static string Hex(byte[] data) => Convert.ToHexString(SHA256.HashData(data));
    static bool Pin(string s) => Regex.IsMatch(s, @"\A[A-F0-9]{64}\z") && s.Any(c => c != '0');
    static bool Equal(string x, string y) => CryptographicOperations.FixedTimeEquals(Utf8.GetBytes(x), Utf8.GetBytes(y));
    static string Nonce() => Convert.ToHexString(RandomNumberGenerator.GetBytes(32));
    static long Number(string value, long min, long max)
    {
        long n = long.Parse(value, NumberStyles.None, Inv);
        Check(n >= min && n <= max && value == n.ToString(Inv));
        return n;
    }

    static void Count() => Check(Interlocked.Increment(ref requests) <= 64);
    static string Digest(string path)
    {
        using var stream = File.OpenRead(path);
        return Convert.ToHexString(SHA256.HashData(stream));
    }

    static void Mount(string path, string flag, bool temporary = false)
    {
        var row = File.ReadLines("/proc/self/mountinfo").Select(s => s.Split(' ')).Single(r => r[4] == path);
        Check(row[5].Split(',').Contains(flag));
        if (temporary)
            Check(row[3] == "/" && row[^3] == "tmpfs" && row[^1].Split(',').Contains("noswap") &&
                  new[] { "nosuid", "nodev", "noexec" }.All(x => row[5].Split(',').Contains(x)));
    }

    // Require an independently isolated cgroup v2 root for the whole capsule.
    // Sampling is a rejection gate, not a substitute for external enforcement.
    static readonly object Counters = new();
    static void Sample()
    {
        lock (Counters) ReadCounters();
    }

    static void ReadCounters()
    {
        Token.ThrowIfCancellationRequested();
        Check(Wall.Elapsed < TimeSpan.FromSeconds(465) && DateTimeOffset.UtcNow < expires);
        const string root = "/sys/fs/cgroup/";
        static long Scalar(string name) => Number(File.ReadAllText("/sys/fs/cgroup/" + name).Trim(), 0, long.MaxValue);
        static long Field(string name, string field) => Number(File.ReadLines("/sys/fs/cgroup/" + name)
            .Single(s => s.StartsWith(field + " ", StringComparison.Ordinal)).Split(' ')[1], 0, long.MaxValue);
        Check(File.ReadAllText("/proc/self/cgroup").Trim() == "0::/");
        var quota = File.ReadAllText(root + "cpu.max").Trim().Split(' ');
        Check(quota.Length == 2 && 2 * Number(quota[0], 1, 1000000) <= Number(quota[1], 1, 1000000));
        long limit = Scalar("memory.max");
        long measured = Scalar("memory.peak");
        Check(measured >= peak);
        peak = measured;
        Check(limit is > 0 and <= 256 * MiB && peak > 0 && peak <= limit &&
              Scalar("memory.swap.max") == 0 && Scalar("memory.swap.current") == 0);
        foreach (var key in new[] { "max", "oom", "oom_kill" }) Check(Field("memory.events", key) == 0);
        long used = Field("cpu.stat", "usage_usec");
        Check(used >= cpu && used is > 0 and < 60000000);
        cpu = used;
        var drive = new DriveInfo(Stage);
        long capacity = drive.TotalSize;
        long free = drive.TotalFreeSpace;
        Check(capacity is > 0 and <= 64 * MiB && free > 0 && free <= capacity);
        disk = Math.Max(disk, capacity - free);
    }

    static string[] Fields(string line, int count)
    {
        Check(line.Length is > 0 and <= 8192 && line.All(c => c is >= ' ' and <= '~'));
        var fields = line.Split(' ');
        Check(fields.Length == count && fields.All(s => s.Length > 0));
        return fields;
    }

    sealed record Peer(IPAddress Address, X509Certificate2 Certificate, string Key);
    static Peer PrivatePeer(string ip, string certificate, string key)
    {
        var address = IPAddress.Parse(ip);
        var b = address.GetAddressBytes();
        Check(ip == address.ToString() && b.Length == 4 && Pin(key) &&
            (b[0] == 10 || b[0] == 172 && b[1] is >= 16 and <= 31 || b[0] == 192 && b[1] == 168));
        return new(address, X509CertificateLoader.LoadCertificate(Convert.FromBase64String(certificate)), key);
    }

    static HttpClient Client(Peer peer, int port, bool remote)
    {
        var policy = new X509ChainPolicy
        {
            TrustMode = X509ChainTrustMode.CustomRootTrust, DisableCertificateDownloads = true,
            RevocationMode = X509RevocationMode.NoCheck
        };
        policy.CustomTrustStore.Add(peer.Certificate);
        var handler = new SocketsHttpHandler
        {
            AllowAutoRedirect = false, UseProxy = false, UseCookies = false,
            PooledConnectionLifetime = TimeSpan.Zero, MaxResponseHeadersLength = 8,
            SslOptions = new SslClientAuthenticationOptions
            {
                CertificateChainPolicy = policy,
                RemoteCertificateValidationCallback = (_, cert, _, errors) =>
                    errors == SslPolicyErrors.None && cert != null && cert.GetRawCertData().SequenceEqual(peer.Certificate.RawData)
            },
            ConnectCallback = async (ctx, ct) =>
            {
                Check(ctx.DnsEndPoint.Host == peer.Address.ToString() && ctx.DnsEndPoint.Port == port);
                var socket = new Socket(AddressFamily.InterNetwork, SocketType.Stream, ProtocolType.Tcp);
                try
                {
                    await socket.ConnectAsync(new IPEndPoint(peer.Address, port), ct);
                    Check(socket.RemoteEndPoint!.Equals(new IPEndPoint(peer.Address, port)));
                    if (remote) Check(!((IPEndPoint)socket.LocalEndPoint!).Address.Equals(peer.Address));
                    return new NetworkStream(socket, true);
                }
                catch { socket.Dispose(); throw; }
            }
        };
        return new HttpClient(handler) { BaseAddress = new Uri($"https://{peer.Address}:{port}/") };
    }

    static async Task<byte[]> Exchange(HttpClient client, string path, string key, byte[]? body,
        int limit, HttpStatusCode expected, CancellationToken ct)
    {
        Count();
        using var req = new HttpRequestMessage(body == null ? HttpMethod.Get : HttpMethod.Post, path);
        req.Headers.Add("X-API-Key", key);
        if (body != null)
        {
            req.Content = new ByteArrayContent(body);
            req.Content.Headers.ContentType = new(path == "v1/research/snapshot" ? "application/json" : "text/plain");
        }
        using var res = await client.SendAsync(req, HttpCompletionOption.ResponseHeadersRead, ct);
        Check(res.StatusCode == expected && res.Content.Headers.ContentEncoding.Count == 0);
        long? length = res.Content.Headers.ContentLength;
        Check(length == null || length >= 0 && length <= limit);
        if (body == null) Check(length != null);
        using var stream = await res.Content.ReadAsStreamAsync(ct);
        using var output = new MemoryStream();
        byte[] chunk = new byte[16384];
        while (true)
        {
            int n = await stream.ReadAsync(chunk, ct);
            if (n == 0) break;
            Check(output.Length + n <= limit);
            output.Write(chunk, 0, n);
        }
        Check(length == null || length == output.Length);
        return output.ToArray();
    }

    static DateTimeOffset Time(string value) => DateTimeOffset.ParseExact(value, Stamp, Inv,
        DateTimeStyles.AssumeUniversal | DateTimeStyles.AdjustToUniversal);

    static void Current(string issued)
    {
        var now = DateTimeOffset.UtcNow;
        var from = Time(issued);
        Check(from <= now && now < from.AddMinutes(8) && now.Date == from.Date);
    }

    static string Validate(byte[] wire, string pin, string backend, int revision)
    {
        var split = Array.IndexOf(wire, (byte)10);
        Check(split is > 0 and <= 512 && Equal(Hex(wire[..split]), pin));
        string[] f = Utf8.GetString(wire, 0, split).Split('|');
        Check(f.Length == 7 && f[0] == "T03/1" && f[1] == backend && f[2] == revision.ToString(Inv));
        Current(f[3]);
        Check(Time(f[4]) == Time(f[3]).AddMinutes(8) &&
              Number(f[5], 1, 16 * MiB) == wire.Length - split - 1 &&
              Equal(Convert.ToHexString(SHA256.HashData(wire.AsSpan(split + 1))), f[6]));
        return f[3];
    }

    static async Task<int> Query(HttpClient client, string key, string backend, string symbol, string issued,
        string expected, string mode)
    {
        Sample();
        Current(issued);
        string id = backend + symbol;
        var prior = Prior.GetValueOrDefault(id);
        var epoch = (requests + 1).ToString(Inv);
        bool denied = mode == "unauthorized";
        byte[] request = JsonSerializer.SerializeToUtf8Bytes(new
        {
            schemaVersion = "1.0", instrument = symbol, requestEpoch = epoch,
            knownIdentity = mode is "unchanged" or "revised" ? prior!["identity"] : null
        });
        using var deadline = CancellationTokenSource.CreateLinkedTokenSource(Token);
        deadline.CancelAfter(2000);
        var before = DateTimeOffset.UtcNow;
        var timer = Stopwatch.StartNew();
        var data = await Exchange(client, "v1/research/snapshot", denied ? "invalid" : key,
            request, 4 * MiB, denied ? HttpStatusCode.Unauthorized : HttpStatusCode.OK, deadline.Token);
        timer.Stop();
        Check(timer.Elapsed <= TimeSpan.FromSeconds(2));
        Current(issued);
        var response = JsonNode.Parse(data, documentOptions: new JsonDocumentOptions
            { MaxDepth = 16, AllowDuplicateProperties = false })!.AsObject();
        if (denied)
        {
            Check(response["error"]!["code"]!.GetValue<string>() == "UNAUTHORIZED" && !response.ContainsKey("candles"));
            return (int)timer.ElapsedMilliseconds;
        }
        var observed = response["observedAt"]!.GetValue<string>();
        Check(Time(observed) >= before.AddTicks(-9) && Time(observed) <= DateTimeOffset.UtcNow &&
            response["status"]!["observedAt"]!.GetValue<string>() == observed &&
            response["requestEpoch"]!.GetValue<string>() == epoch && response["instrument"]!.GetValue<string>() == symbol &&
            response["identity"]!["displayDate"]!.GetValue<string>() == issued[..10]);
        response["observedAt"] = issued;
        response["status"]!["observedAt"] = issued;
        response["requestEpoch"] = "1";
        if (mode == "unchanged")
        {
            var copy = prior!.DeepClone().AsObject();
            copy["type"] = "unchanged";
            foreach (var field in new[] { "candles", "analytics", "classifications", "events",
                         "researchUnavailableIntervals", "marketDataGapIntervals" }) Check(copy.Remove(field));
            Check(JsonNode.DeepEquals(copy, response));
        }
        else
        {
            // Exact independent Worker digest shared between SQLite and CSV.
            Check(response["type"]!.GetValue<string>() == "full" &&
                Equal(Hex(JsonSerializer.SerializeToUtf8Bytes(response)), expected));
            if (mode == "cold") Prior.Add(id, response);
            if (mode == "revised")
            {
                Check(JsonNode.DeepEquals(prior!["identity"]!["generation"], response["identity"]!["generation"]) &&
                    !JsonNode.DeepEquals(prior["identity"]!["version"], response["identity"]!["version"]) &&
                    !JsonNode.DeepEquals(prior["candles"]![999]!["close"], response["candles"]![999]!["close"]));
            }
        }
        return (int)timer.ElapsedMilliseconds;
    }

    static async Task<string> Line(Stream stream, CancellationToken ct)
    {
        byte[] buf = new byte[4096];
        for (int i = 0; i < buf.Length; i++)
        {
            Check(await stream.ReadAsync(buf.AsMemory(i, 1), ct) == 1);
            if (buf[i] == 10) return Utf8.GetString(buf, 0, i);
            Check(buf[i] is >= 32 and <= 126);
        }
        throw new InvalidDataException();
    }

    static Process Launch()
    {
        var info = new ProcessStartInfo("/usr/share/dotnet/dotnet")
        {
            UseShellExecute = false, RedirectStandardInput = true, RedirectStandardOutput = true,
            RedirectStandardError = true, StandardInputEncoding = Utf8, WorkingDirectory = "/opt/t03/server"
        };
        info.ArgumentList.Add(Server);
        info.Environment.Clear();
        info.Environment["HOME"] = info.Environment["TMPDIR"] = Stage;
        info.Environment["DOTNET_EnableDiagnostics"] = "0";
        info.Environment["DOTNET_PROCESSOR_COUNT"] = "1";
        info.Environment["DOTNET_CLI_TELEMETRY_OPTOUT"] = "1";
        return Process.Start(info) ?? throw new InvalidDataException();
    }

    static async Task Serve(Peer origin, string backend, int revision, string manifest, string[] oracle)
    {
        phase = "acquire";
        var startup = Stopwatch.StartNew();
        using var start = CancellationTokenSource.CreateLinkedTokenSource(Token);
        start.CancelAfter(30000);
        using var transfer = CancellationTokenSource.CreateLinkedTokenSource(start.Token);
        transfer.CancelAfter(10000);
        byte[] wire;
        using (var remote = Client(origin, 443, true))
            wire = await Exchange(remote, $"t03/synthetic/{revision}/{backend}", origin.Key, null,
                16 * MiB, HttpStatusCode.OK, transfer.Token);
        var externalMs = startup.ElapsedMilliseconds;
        string issued = Validate(wire, manifest, backend, revision);
        phase = "relay";
        using var signing = ECDsa.Create(ECCurve.NamedCurves.nistP256);
        var certRequest = new CertificateRequest("CN=localhost", signing, HashAlgorithmName.SHA256);
        var names = new SubjectAlternativeNameBuilder();
        names.AddIpAddress(IPAddress.Loopback);
        certRequest.CertificateExtensions.Add(names.Build());
        certRequest.CertificateExtensions.Add(new X509EnhancedKeyUsageExtension(
            new OidCollection { new Oid("1.3.6.1.5.5.7.3.1") }, true));
        using var cert = certRequest.CreateSelfSigned(DateTimeOffset.UtcNow.AddMinutes(-1), DateTimeOffset.UtcNow.AddMinutes(10));
        var key = Nonce();
        // Empty hosting configuration prevents ambient endpoint injection.
        var builder = WebApplication.CreateSlimBuilder();
        builder.Configuration.Sources.Clear();
        builder.Logging.ClearProviders();
        builder.WebHost.UseKestrelHttpsConfiguration();
        builder.WebHost.ConfigureKestrel(k =>
        {
            k.Limits.MaxRequestBodySize = 0;
            k.Limits.MaxConcurrentConnections = 1;
            k.Listen(IPAddress.Loopback, 0, o => o.UseHttps(cert));
        });
        await using var relay = builder.Build();
        int pulls = 0;
        relay.Run(async context =>
        {
            Count();
            if (Interlocked.Increment(ref pulls) != 1 || !context.Request.IsHttps ||
                context.Request.Method != "GET" || context.Request.Path.Value != "/pair" ||
                context.Request.QueryString.HasValue || !Equal(context.Request.Headers["X-API-Key"].ToString(), key))
            {
                context.Abort();
                return;
            }
            context.Response.ContentLength = wire.Length;
            await context.Response.Body.WriteAsync(wire, transfer.Token);
        });
        await relay.StartAsync(transfer.Token);
        var listener = new Uri(relay.Urls.Single());
        Check(listener.Scheme == "https" && listener.Host == "127.0.0.1");
        var port = listener.Port;
        Sample();
        transfer.Token.ThrowIfCancellationRequested();
        using var child = Launch();
        try
        {
            phase = "activation";
            var output = child.StandardOutput.BaseStream;
            string frame = $"{port} {Convert.ToBase64String(cert.RawData)} {key} {manifest} {oracle[0]} {oracle[1]}";
            await child.StandardInput.WriteLineAsync(frame.AsMemory(), transfer.Token);
            var ready = Fields(await Line(output, transfer.Token), 6);
            Check(ready[0] == "ready" && startup.Elapsed <= TimeSpan.FromSeconds(10));
            var throughRelay = startup.ElapsedMilliseconds;
            await relay.StopAsync(start.Token);
            Check(pulls == 1 && !child.HasExited);
            long local = Number(ready[3], 0, 10000);
            Number(ready[4], local, 30000);
            Check(Number(ready[5], 1, 16 * MiB) == wire.Length - Array.IndexOf(wire, (byte)10) - 1);
            using var trust = X509CertificateLoader.LoadCertificate(Convert.FromBase64String(ready[2]));
            using var client = Client(new Peer(IPAddress.Loopback, trust, key), (int)Number(ready[1], 1, 65535), false);
            startup.Stop();
            Check(startup.Elapsed <= TimeSpan.FromSeconds(30));
            if (Evidence.Count == 0) Check(Wall.Elapsed <= TimeSpan.FromSeconds(30));
            Check(Directory.EnumerateDirectories(Stage, "pair-*").Count() == 1);
            phase = "query";
            int longest = 0;
            async Task Probe(string symbol, string mode)
            {
                Check(!child.HasExited);
                int ms = await Query(client, key, backend, symbol, issued, oracle[symbol == Symbols[0] ? 0 : 1], mode);
                longest = Math.Max(longest, ms);
            }
            foreach (string symbol in Symbols)
            {
                if (revision == 1)
                {
                    await Probe(symbol, "cold");
                    for (int i = 0; i < 10; i++) await Probe(symbol, "warm");
                }
                else await Probe(symbol, "revised");
            }
            if (revision == 1)
            {
                await Probe(Symbols[0], "unchanged");
                await Probe(Symbols[0], "unauthorized");
            }
            phase = "cleanup";
            using var stop = CancellationTokenSource.CreateLinkedTokenSource(Token);
            stop.CancelAfter(5000);
            await child.StandardInput.WriteLineAsync("stop".AsMemory(), stop.Token);
            Check(await Line(output, stop.Token) == "clean");
            await child.WaitForExitAsync(stop.Token);
            Check(child.ExitCode == 0 && output.ReadByte() == -1 && child.StandardError.BaseStream.ReadByte() == -1);
            Sample();
            Check(!Directory.EnumerateFileSystemEntries(Stage, "pair-*").Any());
            Evidence.Add(FormattableString.Invariant($"{backend}:{revision}:{child.Id}:{wire.Length}:{externalMs}:{throughRelay}:{startup.ElapsedMilliseconds}:{longest}"));
        }
        finally
        {
            if (!child.HasExited)
            {
                child.Kill(entireProcessTree: true);
                await child.WaitForExitAsync().WaitAsync(TimeSpan.FromSeconds(3));
            }
        }
    }

    // Admission is external. The privately injected, short-lived record is:
    // ticket expiryUnix amd64Digest adapterHash serverHash controllerIP cert key originIP cert key
    // Digests/keys are uppercase hex, certificates exact base64 DER (IP SAN).
    // Requires an independently approved ephemeral key injection channel.
    // Only this named record is consumed, never logged or inherited by the server.
    [DllImport("libc", EntryPoint = "prctl")]
    static extern int Prctl(int option, nuint a, nuint b, nuint c, nuint d);

    static string[] Admission()
    {
        Check(OperatingSystem.IsLinux() && RuntimeInformation.ProcessArchitecture == Architecture.X64);
        Check(Environment.Version == new Version(10, 0, 13));
        var status = File.ReadAllLines("/proc/self/status");
        foreach (var name in new[] { "Uid:", "Gid:" })
            Check(status.Single(s => s.StartsWith(name, StringComparison.Ordinal)).Split((char[]?)null,
                StringSplitOptions.RemoveEmptyEntries).Skip(1).SequenceEqual(Enumerable.Repeat("1654", 4)));
        Check(status.Single(s => s.StartsWith("CapEff:", StringComparison.Ordinal)).Split(':')[1].Trim() == "0000000000000000");
        Check(status.Single(s => s.StartsWith("NoNewPrivs:", StringComparison.Ordinal)).Split(':')[1].Trim() == "1");
        Mount("/", "ro");
        Mount(Stage, "rw", true);
        Check(!Directory.EnumerateFileSystemEntries(Stage, "pair-*").Any());
        // PR_SET_DUMPABLE=0 prevents a same-UID process reading the original
        // environment via procfs after deletion. This grants no capabilities.
        Check(Prctl(4, 0, 0, 0, 0) == 0 && Prctl(3, 0, 0, 0, 0) == 0);
        const string AdmissionVariable = "AIQ_T03_F1_ADMISSION";
        string value = Environment.GetEnvironmentVariable(AdmissionVariable) ?? throw new InvalidDataException();
        Environment.SetEnvironmentVariable(AdmissionVariable, null);
        Check(Environment.GetEnvironmentVariable(AdmissionVariable) == null);
        return Fields(value, 11);
    }

    static async Task Exercise()
    {
        string[] a = Admission();
        Check(Pin(a[0]) && Pin(a[2]) && Pin(a[3]) && Pin(a[4]));
        expires = DateTimeOffset.FromUnixTimeSeconds(Number(a[1], 1, 4102444800));
        Check(expires <= DateTimeOffset.UtcNow.AddMinutes(8) && DateTimeOffset.UtcNow.TimeOfDay < TimeSpan.FromMinutes(1432));
        Sample();
        using var monitor = new System.Threading.Timer(_ =>
        {
            try { Sample(); }
            catch { Lifetime.Cancel(); }
        }, null, 100, 100);
        var controller = PrivatePeer(a[5], a[6], a[7]);
        var origin = PrivatePeer(a[8], a[9], a[10]);
        Check(!controller.Address.Equals(origin.Address) && !Equal(controller.Key, origin.Key) &&
              !controller.Certificate.RawData.SequenceEqual(origin.Certificate.RawData) &&
              !controller.Certificate.GetPublicKey().SequenceEqual(origin.Certificate.GetPublicKey()));
        var adapter = typeof(Program).Assembly.Location;
        Check(Equal(Digest(adapter), a[3]) && Equal(Digest(Server), a[4]));
        using var control = Client(controller, 443, true);
        phase = "challenge";
        using var process = Process.GetCurrentProcess();
        string hello = FormattableString.Invariant($"T03F1/1 {a[0]} {Nonce()} {Environment.ProcessId} {process.StartTime.ToUniversalTime().Ticks} {a[2]} {a[3]} {a[4]}");
        byte[] request = Utf8.GetBytes(hello);
        using var admission = CancellationTokenSource.CreateLinkedTokenSource(Token);
        admission.CancelAfter(5000);
        var reply = Fields(Utf8.GetString(await Exchange(control, "t03/challenge", controller.Key, request,
            1024, HttpStatusCode.OK, admission.Token)), 10);
        // Echo hash, fresh controller challenge, four manifest pins in launch
        // order, then two independently frozen BTC/ETH oracle pairs.
        Check(Equal(reply[0], Hex(request)) && reply.All(Pin) && reply.Distinct().Count() == reply.Length);
        admission.Token.ThrowIfCancellationRequested();
        Check(Wall.Elapsed < TimeSpan.FromSeconds(30));
        var backends = new[] { "sqlite", "csv" };
        for (int i = 0; i < 4; i++)
        {
            Sample();
            int revision = i / 2 + 1;
            int offset = 6 + i / 2 * 2;
            await Serve(origin, backends[i % 2], revision, reply[2 + i], reply[offset..(offset + 2)]);
        }
        phase = "outage";
        // Negative origin contract only. No cached server remains available.
        foreach (var backend in backends)
        {
            Sample();
            using var unavailable = Client(origin, 443, true);
            using var timeout = CancellationTokenSource.CreateLinkedTokenSource(Token);
            timeout.CancelAfter(10000);
            Check((await Exchange(unavailable, "t03/synthetic/outage/" + backend, origin.Key, null,
                0, HttpStatusCode.ServiceUnavailable, timeout.Token)).Length == 0);
        }
        Check(requests == 63 && Evidence.Count == 4 && Prior.Count == 4);
        Check(Equal(Digest(adapter), a[3]) && Equal(Digest(Server), a[4]));
        Sample();
        phase = "receipt";
        // Provisional observations only. The controller must independently
        // corroborate identity, full-lifetime limits, stop and restored health.
        string rows = string.Join(" ", Evidence);
        byte[] report;
        lock (Counters)
        {
            Check(disk > 0);
            report = Utf8.GetBytes(FormattableString.Invariant(
                $"OBSERVED/1 {reply[0]} {reply[1]} {rows} {cpu} {peak} {disk} {Wall.ElapsedMilliseconds}"));
        }
        Check(report.Length <= 1024);
        using var finish = CancellationTokenSource.CreateLinkedTokenSource(Token);
        finish.CancelAfter(5000);
        byte[] ack = await Exchange(control, "t03/receipt", controller.Key, report, 64, HttpStatusCode.OK, finish.Token);
        Check(requests == 64 && Equal(Utf8.GetString(ack), Hex(report)));
        await monitor.DisposeAsync();
        Sample();
    }

    static async Task<int> Main()
    {
        // A separate platform watchdog is mandatory even if managed I/O stalls.
        using var watchdog = new System.Threading.Timer(_ => Environment.Exit(2), null, 475000, Timeout.Infinite);
        try
        {
            await Exercise();
            return 0;
        }
        catch
        {
            Console.Error.WriteLine("T03F1 stopped at " + phase);
            return 1;
        }
    }
}
