using AIQuantTradingResearch.Application.MarketData;
using System.Runtime.Versioning;

namespace AIQuantTradingResearch.Infrastructure.Persistence.Sqlite;

/// <summary>Default local boundary, with one explicit non-durable staging exception; never App Service durability.</summary>
public static class ResearchStorageBoundary
{
    public enum Rejection
    {
        HostOptions,
        PrivatePath,
        KernelEvidence,
        MountPropagation,
        NestedPrivateMount,
        RootMountIdentity,
        RootMountReadOnly,
        PrivateDirectory
    }

    public enum PropagationKind { Unverified, Shared, Master, SharedAndMaster }
    public enum MountRelationship { Unverified, Root, Ancestor, PrivatePath, Descendant, Disjoint }

    public enum PropagationAggregate { Unverified, DisjointOnly, PrivatePathRelated }

    public sealed record PropagationObservation(PropagationKind Kind, MountRelationship Relationship,
        PropagationAggregate Aggregate = PropagationAggregate.Unverified);

    /// <summary>Operator-only bounded probe; no SQLite, provider, secrets or public endpoint.</summary>
    public static IReadOnlyDictionary<string, bool> ProbeStaging()
    {
        var result = new Dictionary<string, bool>
        {
            ["linux"] = OperatingSystem.IsLinux(), ["hostOptIn"] = false, ["kernel"] = false,
            ["privateWritable"] = false, ["accepted"] = false, ["probeCleanup"] = true
        };
        var created = false;
        try
        {
            if (!ValidateHost(Environment.GetEnvironmentVariable)) return result;
            result["hostOptIn"] = true;
            if (!OperatingSystem.IsLinux()) return result;
            var lines = File.ReadLines("/proc/self/mountinfo").Take(4097).ToArray();
            if (lines.Length > 4096) return result;
            _ = ValidateLinux(StagingDirectory, lines, File.ReadAllText("/proc/self/status"), "/", true);
            result["kernel"] = true;
            created = !Directory.Exists(StagingDirectory);
            Validate(StagingDirectory); // Unchanged real guard, including create/write/delete probe; never opens SQLite.
            result["privateWritable"] = result["accepted"] = true;
        }
        catch { } // Only fixed booleans, never exception/path/settings interpolation.
        finally
        {
            if (created)
            {
                try
                {
                    if (Directory.Exists(StagingDirectory) && !Directory.EnumerateFileSystemEntries(StagingDirectory).Any())
                        Directory.Delete(StagingDirectory); // Exact new empty probe directory only; no recursive deletion.
                    else if (Directory.Exists(StagingDirectory)) result["probeCleanup"] = false;
                }
                catch { result["probeCleanup"] = false; }
            }
        }
        return result;
    }
    /// <summary>Apply the unchanged host/kernel/private-directory guard without opening or creating SQLite.</summary>
    public static void ValidateServiceDirectory(string directory) => Validate(directory);

    /// <summary>Report a fixed rejection category when directory qualification fails.</summary>
    public static void ValidateServiceDirectory(string directory, Action<Rejection> report,
        Action<PropagationObservation>? reportPropagation = null) => Validate(directory, report, reportPropagation);

    private static readonly string[] AzureMarkers = ["WEBSITE_INSTANCE_ID", "WEBSITE_SITE_NAME", "WEBSITE_HOSTNAME", "WEBSITE_ROLE_INSTANCE_ID"];
    internal const string StagingScope = "azure-f1-staging-ephemeral";
    internal const string StagingDirectory = "/tmp/aiq-research";
    // Explicit lab opt-in and consistent App Service metadata are configuration checks.
    // The operator still verifies the actual target, platform ingress and plan before deployment.
    public static bool HasEphemeralStagingIdentity(Func<string, string?> setting)
    {
        var name = setting("WEBSITE_SITE_NAME");
        return setting("AIQ_RESEARCH_STORAGE_SCOPE") == StagingScope &&
            setting("AIQ_RESEARCH_ALLOW_NON_DURABLE_STAGING") == "1" &&
            name is { Length: >= 2 and <= 60 } && char.IsAsciiLetterOrDigit(name[0]) &&
            char.IsAsciiLetterOrDigit(name[^1]) &&
            name.All(c => char.IsAsciiLetterLower(c) || char.IsAsciiDigit(c) || c == '-') &&
            setting("WEBSITE_HOSTNAME") == name + ".azurewebsites.net" &&
            !string.IsNullOrWhiteSpace(setting("WEBSITE_INSTANCE_ID"));
    }

    internal static bool ValidateHost(Func<string, string?> setting)
    {
        var scope = setting("AIQ_RESEARCH_STORAGE_SCOPE");
        var optIn = setting("AIQ_RESEARCH_ALLOW_NON_DURABLE_STAGING");
        // The role instance ID is platform metadata, with no guaranteed zero ordinal.
        if (HasEphemeralStagingIdentity(setting) &&
            setting("WEBSITES_ENABLE_APP_SERVICE_STORAGE") == "false" &&
            setting("AIQ_RESEARCH_EXPECTED_MOUNT_PATH") == "/") return true;
        // Presence of any marker, unknown scope, or partial opt-in still denies by default.
        if (AzureMarkers.Any(name => setting(name) is not null) || optIn is not null ||
            setting("AIQ_RESEARCH_TRANSPORT") == "azure-app-service-http" ||
            scope is not null && scope != "local-qualification")
            throw new ResearchUnavailableException();
        return false;
    }
    internal static void Validate(string directory, Action<Rejection>? report = null,
        Action<PropagationObservation>? reportPropagation = null)
    {
        bool staging;
        try { staging = ValidateHost(Environment.GetEnvironmentVariable); }
        catch (ResearchUnavailableException)
        {
            report?.Invoke(Rejection.HostOptions);
            throw;
        }
        if (!OperatingSystem.IsLinux())
        {
            if (staging) throw Reject(report, Rejection.KernelEvidence);
            return; // Existing Windows local tests are not Linux storage qualification.
        }
        var failure = Rejection.PrivatePath;
        try
        {
            var full = Path.GetFullPath(directory);
            if (staging && (directory != StagingDirectory || full != StagingDirectory)) throw Reject(report, failure);
            failure = Rejection.KernelEvidence;
            var lines = File.ReadLines("/proc/self/mountinfo").Take(4097).ToArray();
            if (lines.Length > 4096) throw Reject(report, failure);
            _ = ValidateLinux(full, lines, File.ReadAllText("/proc/self/status"),
                Environment.GetEnvironmentVariable("AIQ_RESEARCH_EXPECTED_MOUNT_PATH"), staging, report, reportPropagation);
            if (staging)
            {
                failure = Rejection.PrivateDirectory;
                try { VerifyPrivateWritableDirectory(full); }
                catch (ResearchUnavailableException)
                {
                    report?.Invoke(failure);
                    throw;
                }
            }
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or ArgumentException or FormatException or OverflowException or InvalidOperationException)
        { throw Reject(report, failure); }
    }
    [SupportedOSPlatform("linux")]
    internal static void VerifyPrivateWritableDirectory(string directory)
    {
        // Kernel mount and UID checks must precede this method. No symlink ancestor or entry is accepted.
        for (var current = new DirectoryInfo(directory); current is not null; current = current.Parent)
            if (current.Exists && (current.Attributes & FileAttributes.ReparsePoint) != 0) throw new ResearchUnavailableException();
        const UnixFileMode mode = UnixFileMode.UserRead | UnixFileMode.UserWrite | UnixFileMode.UserExecute;
        Directory.CreateDirectory(directory, mode);
        if (File.GetUnixFileMode(directory) != mode) throw new ResearchUnavailableException();
        foreach (var entry in Directory.EnumerateFileSystemEntries(directory))
            if ((File.GetAttributes(entry) & FileAttributes.ReparsePoint) != 0) throw new ResearchUnavailableException();
        var probe = Path.Combine(directory, ".writable-" + Guid.NewGuid().ToString("N"));
        using var stream = new FileStream(probe, new FileStreamOptions
        {
            Mode = FileMode.CreateNew, Access = FileAccess.ReadWrite, Share = FileShare.None,
            Options = FileOptions.DeleteOnClose, UnixCreateMode = UnixFileMode.UserRead | UnixFileMode.UserWrite
        });
        stream.WriteByte(0); stream.Flush(); // No database/configuration contents; exact probe removed on close.
    }
    /// <summary>Keep the Linux service identity mandatory even for liveness-only startup.</summary>
    public static void ValidateServiceProcessIdentity()
    {
        if (!OperatingSystem.IsLinux()) throw new ResearchUnavailableException();
        ValidateLinuxUid(File.ReadAllText("/proc/self/status"));
    }

    private static void ValidateLinuxUid(string status)
    {
        var uid = status.Split('\n').SingleOrDefault(line => line.StartsWith("Uid:", StringComparison.Ordinal))?
            .Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries);
        if (uid is null || uid.Length != 5 || uid.Skip(1).Any(value => value != "1654")) throw new ResearchUnavailableException();
    }

    private static ResearchUnavailableException Reject(Action<Rejection>? report, Rejection reason)
    {
        report?.Invoke(reason);
        return new ResearchUnavailableException();
    }

    internal sealed record Mount(string Device, string Root, string Path, string FileSystem, bool Writable);
    internal static Mount ValidateLinux(string directory, IEnumerable<string> lines, string status, string? expectedMount,
        bool stagingEphemeral = false, Action<Rejection>? report = null, Action<PropagationObservation>? reportPropagation = null)
    {
        ValidateLinuxUid(status);
        if (stagingEphemeral && (directory != StagingDirectory || expectedMount != "/"))
            throw Reject(report, Rejection.PrivatePath);
        var mounts = new List<Mount>();
        foreach (var line in lines)
        {
            if (line.Length > 16384) throw Reject(report, Rejection.KernelEvidence);
            var sides = line.Split(" - ", StringSplitOptions.None);
            if (sides.Length != 2) throw Reject(report, Rejection.KernelEvidence);
            var left = sides[0].Split(' '); var right = sides[1].Split(' ');
            if (left.Length < 6 || right.Length < 3 || !int.TryParse(left[0], out var id) || id < 1 ||
                left[2].Split(':') is not { Length: 2 } device || device.Any(x => !uint.TryParse(x, out _)))
                throw Reject(report, Rejection.KernelEvidence);
            var path = Decode(left[4]); var root = Decode(left[3]);
            if (stagingEphemeral && left.Skip(6).Any(x => x.StartsWith("shared:", StringComparison.Ordinal) || x.StartsWith("master:", StringComparison.Ordinal)))
            {
                if (reportPropagation is not null)
                {
                    var observed = ObservePropagation(left.AsSpan(6), path, directory);
                    reportPropagation(observed with { Aggregate = ObservePropagationAggregate(lines, directory) });
                }
                throw Reject(report, Rejection.MountPropagation);
            }
            if (stagingEphemeral && path.StartsWith(directory + "/", StringComparison.Ordinal))
                throw Reject(report, Rejection.NestedPrivateMount);
            if (!path.StartsWith('/') || !root.StartsWith('/')) throw Reject(report, Rejection.KernelEvidence);
            if (path == "/" || directory == path || directory.StartsWith(path + "/", StringComparison.Ordinal))
                mounts.Add(new(left[2], root, path, right[0], left[5].Split(',').Contains("rw", StringComparer.Ordinal)));
        }
        if (stagingEphemeral && mounts.Select(x => x.Path).Distinct(StringComparer.Ordinal).Count() != mounts.Count)
            throw Reject(report, Rejection.RootMountIdentity);
        var mount = mounts.OrderByDescending(x => x.Path.Length).FirstOrDefault() ?? throw Reject(report, Rejection.RootMountIdentity);
        if (stagingEphemeral && (mount.Path != "/" || mount.Root != "/" || mount.FileSystem != "overlay" ||
            !mount.Device.StartsWith("0:", StringComparison.Ordinal))) throw Reject(report, Rejection.RootMountIdentity);
        // Staging accepts ONLY the writable container-root overlay, never a bind/network/durable volume.
        if (!mount.Writable) throw Reject(report, Rejection.RootMountReadOnly);
        if (mount.FileSystem is not ("ext4" or "xfs" or "btrfs" or "overlay") ||
            expectedMount is not null && expectedMount != mount.Path) throw Reject(report, Rejection.RootMountIdentity);
        return mount;
    }
    private static PropagationAggregate ObservePropagationAggregate(IEnumerable<string> lines, string directory)
    {
        // Production supplies the already read, bounded mount table. Do not reread procfs or
        // re-enumerate a potentially changing or one-shot source.
        if (lines is not IReadOnlyList<string> snapshot || snapshot.Count is < 1 or > 4096)
            return PropagationAggregate.Unverified;

        var ids = new HashSet<int>();
        var roots = 0;
        var result = PropagationAggregate.Unverified;
        foreach (var line in snapshot)
        {
            if (line.Length is < 1 or > 16384) return PropagationAggregate.Unverified;
            var sides = line.Split(" - ", StringSplitOptions.None);
            if (sides.Length != 2) return PropagationAggregate.Unverified;
            var left = sides[0].Split(' ');
            var right = sides[1].Split(' ');
            if (left.Length < 6 || right.Length < 3 || left.Any(string.IsNullOrEmpty) || right.Any(string.IsNullOrEmpty) ||
                !int.TryParse(left[0], System.Globalization.NumberStyles.None, System.Globalization.CultureInfo.InvariantCulture, out var id) ||
                id < 1 || !ids.Add(id) ||
                !uint.TryParse(left[1], System.Globalization.NumberStyles.None, System.Globalization.CultureInfo.InvariantCulture, out _) ||
                left[2].Split(':') is not { Length: 2 } device || device.Any(part => !uint.TryParse(part, out _)) ||
                !left[3].StartsWith('/'))
                return PropagationAggregate.Unverified;

            var path = Decode(left[4]);
            var relationship = RelateMountPath(path, directory);
            if (relationship == MountRelationship.Unverified) return PropagationAggregate.Unverified;
            if (relationship == MountRelationship.Root) roots++;

            var fields = left.AsSpan(6);
            var hasPropagation = false;
            foreach (var field in fields)
                if (field.StartsWith("shared:", StringComparison.Ordinal) || field.StartsWith("master:", StringComparison.Ordinal))
                    hasPropagation = true;
            if (!hasPropagation) continue;

            if (ObservePropagation(fields, path, directory).Kind == PropagationKind.Unverified)
                return PropagationAggregate.Unverified;
            if (relationship != MountRelationship.Disjoint) result = PropagationAggregate.PrivatePathRelated;
            else if (result != PropagationAggregate.PrivatePathRelated) result = PropagationAggregate.DisjointOnly;
        }
        return roots == 1 ? result : PropagationAggregate.Unverified;
    }

    private static PropagationObservation ObservePropagation(ReadOnlySpan<string> fields, string path, string directory)
    {
        var shared = false;
        var master = false;
        var valid = true;
        foreach (var field in fields)
        {
            var isShared = field.StartsWith("shared:", StringComparison.Ordinal);
            if (!isShared && !field.StartsWith("master:", StringComparison.Ordinal)) continue;
            var value = field.AsSpan(7);
            if (value.Length is < 1 or > 10 || !uint.TryParse(value, System.Globalization.NumberStyles.None,
                System.Globalization.CultureInfo.InvariantCulture, out var group) || group == 0 || (isShared ? shared : master))
                valid = false;
            if (isShared) shared = true;
            else master = true;
        }
        var kind = !valid ? PropagationKind.Unverified : (shared, master) switch
        {
            (true, true) => PropagationKind.SharedAndMaster,
            (true, false) => PropagationKind.Shared,
            (false, true) => PropagationKind.Master,
            _ => PropagationKind.Unverified
        };

        return new(kind, RelateMountPath(path, directory));
    }

    private static MountRelationship RelateMountPath(string path, string directory)
    {
        if (path == "/") return MountRelationship.Root;
        if (!path.StartsWith('/') || path.Any(c => c is < '!' or > '~' || c == '\\') ||
            path[1..].Split('/').Any(segment => segment is "" or "." or ".."))
            return MountRelationship.Unverified;
        if (path == directory) return MountRelationship.PrivatePath;
        if (directory.StartsWith(path + "/", StringComparison.Ordinal)) return MountRelationship.Ancestor;
        if (path.StartsWith(directory + "/", StringComparison.Ordinal)) return MountRelationship.Descendant;
        return MountRelationship.Disjoint;
    }

    private static string Decode(string value) => value.Replace("\\040", " ", StringComparison.Ordinal)
        .Replace("\\011", "\t", StringComparison.Ordinal).Replace("\\012", "\n", StringComparison.Ordinal)
        .Replace("\\134", "\\", StringComparison.Ordinal);
}
