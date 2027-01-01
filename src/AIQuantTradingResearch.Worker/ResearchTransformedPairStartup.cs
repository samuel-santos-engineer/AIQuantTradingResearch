using System.Buffers.Binary;
using System.Globalization;
using System.Net;
using System.Security.Cryptography;
using System.Security.Cryptography.X509Certificates;
using System.Text;
using System.Text.Json;
using System.Threading.Channels;
using AIQuantTradingResearch.Application.MarketData;
using Microsoft.AspNetCore.Builder;
using Microsoft.Extensions.Configuration;
using Reader = AIQuantTradingResearch.Worker.ResearchTransformedPairSnapshotSource;

namespace AIQuantTradingResearch.Worker;

/// <summary>
/// Disposable synthetic mode only. The trusted parent owns both redirected pipes and
/// retains its independent authority across child restarts. Never expose this protocol
/// as a network transport or interpret the parent as a production trust provider.
/// </summary>
internal static class ResearchTransformedPairStartup
{
    private const string Mode = "--research-transformed-synthetic-api";
    private static readonly UTF8Encoding Utf8 = new(false, true);
    private sealed record Documents(string Manifest, string Bitcoin, string Ether);
    private sealed record Command(char Kind, Documents? Documents = null);
    private sealed record Reply(string Challenge, DateTimeOffset Utc, Reader.Head? Head);

    internal static bool SelectsMode(string argument) =>
        argument.TrimStart().TrimStart('-', '/').TrimStart().StartsWith("research-transformed", StringComparison.OrdinalIgnoreCase)
        || argument.Contains(Mode, StringComparison.OrdinalIgnoreCase);

    private static void Require(bool ok)
    {
        if (!ok) throw new InvalidDataException();
    }

    // Synthetic UTC is sampled with every head check, never from the staged manifest.
    private sealed class Controller : TimeProvider, Reader.IAuthority
    {
        private readonly object sync = new();
        private TaskCompletionSource<Reply>? pending;
        private bool closed;
        private DateTimeOffset utc;

        public override DateTimeOffset GetUtcNow() => utc;

        public Reader.Head Current(CancellationToken cancellationToken)
        {
            var challenge = Convert.ToHexString(RandomNumberGenerator.GetBytes(16));
            var response = new TaskCompletionSource<Reply>(TaskCreationOptions.RunContinuationsAsynchronously);
            lock (sync)
            {
                Require(!closed && pending is null);
                pending = response;
            }
            try
            {
                Console.WriteLine("HEAD " + challenge);
                var reply = response.Task.WaitAsync(TimeSpan.FromSeconds(2), cancellationToken).GetAwaiter().GetResult();
                Require(reply.Challenge == challenge && reply.Utc.Offset == TimeSpan.Zero);
                utc = reply.Utc;
                return reply.Head ?? throw new InvalidDataException();
            }
            finally
            {
                lock (sync) pending = null;
            }
        }

        public void Answer(byte[] data)
        {
            var reply = JsonSerializer.Deserialize<Reply>(data) ?? throw new InvalidDataException();
            // Exact compact encoding rejects unknown, duplicate and omitted fields.
            Require(data.AsSpan().SequenceEqual(JsonSerializer.SerializeToUtf8Bytes(reply)));
            lock (sync) Require(!closed && pending is not null && pending.TrySetResult(reply));
        }

        public void Close()
        {
            lock (sync)
            {
                closed = true;
                pending?.TrySetCanceled();
            }
        }
    }

    // A single bounded input pump services authority queries even while Activate
    // holds the reader lock. Each frame has a signed big-endian 32-bit byte count.
    // K = ephemeral session bytes, S = manifest/BTC/ETH, A = activate, Q = quit,
    // H = canonical challenge reply. Payloads are never parsed as commands.
    private static byte[] Frame(Stream input, int limit)
    {
        Span<byte> header = stackalloc byte[4];
        input.ReadExactly(header);
        int length = BinaryPrimitives.ReadInt32BigEndian(header);
        Require(length > 0 && length <= limit);
        byte[] data = new byte[length];
        input.ReadExactly(data);
        return data;
    }

    private static void Pump(ChannelWriter<Command> commands, Controller controller,
        TaskCompletionSource<string> key)
    {
        try
        {
            using var input = Console.OpenStandardInput();
            Require(input.ReadByte() == 'K');
            byte[] session = Frame(input, 32);
            Require(session.Length == 32 && session.Any(b => b != 0));
            key.SetResult(Convert.ToHexString(session));
            int stages = 0;
            for (int i = 0; i < 128; i++)
            {
                switch (input.ReadByte())
                {
                    case 'H':
                        controller.Answer(Frame(input, 16384));
                        break;
                    case 'S':
                        Require(++stages <= 4);
                        var docs = new Documents(Utf8.GetString(Frame(input, 16384)),
                            Utf8.GetString(Frame(input, ResearchSnapshotJson.ResponseLimit)),
                            Utf8.GetString(Frame(input, ResearchSnapshotJson.ResponseLimit)));
                        Require(commands.TryWrite(new('S', docs)));
                        break;
                    case 'A':
                        Require(commands.TryWrite(new('A')));
                        break;
                    case 'Q':
                        Require(commands.TryWrite(new('Q')));
                        return;
                    default:
                        throw new InvalidDataException();
                }
            }
        }
        catch (Exception) { /* EOF, framing and controller errors terminate the session. */ }
        finally
        {
            controller.Close();
            key.TrySetCanceled();
            commands.TryComplete();
        }
    }

    private static X509Certificate2 Certificate()
    {
        using var rsa = RSA.Create(2048);
        var request = new CertificateRequest("CN=localhost", rsa, HashAlgorithmName.SHA256, RSASignaturePadding.Pkcs1);
        var names = new SubjectAlternativeNameBuilder();
        names.AddIpAddress(IPAddress.Loopback);
        request.CertificateExtensions.Add(names.Build());
        request.CertificateExtensions.Add(new X509BasicConstraintsExtension(false, false, 0, true));
        var now = DateTimeOffset.UtcNow;
        return request.CreateSelfSigned(now.AddMinutes(-1), now.AddMinutes(5));
    }

    internal static async Task<int> RunAsync(string[] args)
    {
        var phase = "INVOCATION";
        try
        {
            Require(args is [Mode] && Console.IsInputRedirected && Console.IsOutputRedirected);
            // This harness launches in an empty, controller-owned working directory.
            // No ambient research settings, host hooks or configurable listeners.
            foreach (string name in Environment.GetEnvironmentVariables().Keys)
                Require(name is "PATH" or "HOME" or "TMPDIR" or "LANG" or "TZ" or "SystemRoot" or "TEMP" or "TMP"
                    or "DOTNET_ROOT" or "DOTNET_PROCESSOR_COUNT" or "DOTNET_CLI_TELEMETRY_OPTOUT"
                    or "DOTNET_EnableDiagnostics");
            Require(!Directory.EnumerateFileSystemEntries(Environment.CurrentDirectory).Any());
            phase = "CONTROL";
            using var lifetime = new CancellationTokenSource(TimeSpan.FromSeconds(90));
            var token = lifetime.Token;
            var controller = new Controller();
            var reader = new Reader(controller, controller);
            var commands = Channel.CreateBounded<Command>(1);
            var session = new TaskCompletionSource<string>(TaskCreationOptions.RunContinuationsAsynchronously);
            var pump = new Thread(() => Pump(commands.Writer, controller, session)) { IsBackground = true };
            pump.Start();
            var key = await session.Task.WaitAsync(TimeSpan.FromSeconds(10), token);
            using var certificate = Certificate();
            await using var app = ResearchSnapshotEndpoint.CreateTransformed(reader, key, certificate);
            ((IConfigurationBuilder)app.Configuration).Sources.Clear();
            Documents? staged = null;
            bool started = false;
            while (true)
            {
                phase = "CONTROL";
                var command = await commands.Reader.ReadAsync(token);
                if (command.Kind == 'Q')
                {
                    Require(started && staged is null);
                    phase = "STOP";
                    using var stop = new CancellationTokenSource(TimeSpan.FromSeconds(4));
                    await app.StopAsync(stop.Token);
                    return 0;
                }
                if (command.Kind == 'S')
                {
                    Require(staged is null);
                    staged = command.Documents;
                    Console.WriteLine("STAGED");
                    continue;
                }
                phase = "ACTIVATION";
                var docs = staged ?? throw new InvalidDataException();
                staged = null;
                reader.Activate(docs.Manifest, docs.Bitcoin, docs.Ether, token);
                if (!started)
                {
                    phase = "LISTENER";
                    await app.StartAsync(token);
                    var url = new Uri(app.Urls.Single());
                    Require(url.Scheme == "https" && url.Host == "127.0.0.1" && url.Port > 0);
                    Console.WriteLine("READY " + url.Port.ToString(CultureInfo.InvariantCulture) + " " +
                        certificate.GetCertHashString(HashAlgorithmName.SHA256));
                    started = true;
                }
                else Console.WriteLine("ACTIVE");
            }
        }
        catch (Exception)
        {
            Console.Error.WriteLine("Synthetic transformed API unavailable. stage=" + phase);
            return 1;
        }
    }
}
