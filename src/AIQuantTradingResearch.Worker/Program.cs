using System.Globalization;
using AIQuantTradingResearch.Application;
using AIQuantTradingResearch.Application.Experiments;
using AIQuantTradingResearch.Application.Features;
using AIQuantTradingResearch.Application.Persistence;
using AIQuantTradingResearch.Infrastructure;
using AIQuantTradingResearch.Infrastructure.MarketData.TwelveData;
using AIQuantTradingResearch.Infrastructure.MarketData.Cache;
using AIQuantTradingResearch.Infrastructure.Persistence.Sqlite;
using AIQuantTradingResearch.Infrastructure.Visualization;
using AIQuantTradingResearch.Application.Visualization;
using AIQuantTradingResearch.Worker;
using Microsoft.Extensions.DependencyInjection;

// Reserve this option family before any initializer, writable API or generic host.
if (args.Any(ResearchTransformedPairStartup.SelectsMode))
    return await ResearchTransformedPairStartup.RunAsync(args);

// Explicit bounded operator diagnostic: no database/server/provider; generic booleans only.
if (args.Contains("--research-storage-probe", StringComparer.Ordinal))
{
    if (args.Length != 1) return 1;
    Console.WriteLine("WP11_STORAGE_PROBE " + System.Text.Json.JsonSerializer.Serialize(ResearchStorageBoundary.ProbeStaging()));
    return 0;
}

if (args.Contains("--research-prepare-local", StringComparer.Ordinal))
{
    try { if (args.Length != 1) return 1; ResearchLocalHistory.Prepare(Environment.GetEnvironmentVariable("AIQ_WP39_LOCAL_DIRECTORY")!); return 0; }
    catch { Console.Error.WriteLine("Local preparation unavailable."); return 1; }
}
if (args.Contains("--research-verify-local", StringComparer.Ordinal))
    return args.Length == 1 ? ResearchLocalHistory.VerifyCommand(Environment.GetEnvironmentVariable("AIQ_WP39_BUNDLE_DIRECTORY")) : 1;

// One-shot operator acquisition: provider approval must be granted separately; never startup.
if (args.Contains("--research-acquire-local", StringComparer.Ordinal))
    return args.Length == 1 ? await ResearchLocalHistory.RunAsync(Console.OpenStandardInput(), Console.Error,
        Environment.GetEnvironmentVariable("AIQ_WP39_BUNDLE_DIRECTORY")) : 1;

// Explicit chart-pair gate; no transport, acquisition or automatic initialization.
if (args.Contains("--research-initialize-chart", StringComparer.Ordinal))
    return args.Length == 1 ? await ResearchStateInitialization.RunChartAsync(Console.OpenStandardInput(), Console.Error,
        Environment.GetEnvironmentVariable("AIQ_RESEARCH_PRIVATE_DIRECTORY"), Environment.GetEnvironmentVariable("AIQ_RESEARCH_IMPORT_FILE")) : 1;

// Explicit operator-only command. Secrets enter through bounded stdin, never arguments.
if (args.Contains("--research-initialize", StringComparer.Ordinal))
    return args.Length == 1 ? await ResearchStateInitialization.RunAsync(Console.OpenStandardInput(), Console.Error,
        Environment.GetEnvironmentVariable("AIQ_RESEARCH_PRIVATE_DIRECTORY"), Environment.GetEnvironmentVariable("AIQ_RESEARCH_IMPORT_FILE")) : 1;

// Explicit offline candidate / Windows local commands, never selected by deployed configuration.
if (args.Contains("--write-immutable-chart-candidate", StringComparer.Ordinal))
    return await ImmutableSyntheticChartHandoff.RunAsync(args, Console.Error);

if (args.Contains("--local-synthetic-chart", StringComparer.Ordinal))
    return await LocalSyntheticChart.RunAsync(args, Console.Error);

if (args.Contains("--research-snapshot-api", StringComparer.Ordinal))
    return await ResearchSnapshotEndpoint.RunAsync();

var builder = Host.CreateApplicationBuilder(args);
var apiKeyPath = $"{TwelveDataConfiguration.SectionName}:{TwelveDataConfiguration.ApiKeyName}";
var requestTimeoutSecondsPath = $"{TwelveDataConfiguration.SectionName}:{TwelveDataConfiguration.RequestTimeoutSecondsName}";
var databasePath = $"{SqliteStorageConfiguration.SectionName}:{SqliteStorageConfiguration.DatabasePathName}";
var createParentDirectoryForInitializationPath =
    $"{SqliteStorageConfiguration.SectionName}:{SqliteStorageConfiguration.CreateParentDirectoryForInitializationName}";
var workerMode = builder.Configuration["Worker:Mode"];
var isPersistentSqliteQualificationRequested = string.Equals(
    workerMode,
    PersistentSqliteQualificationConfiguration.ModeName,
    StringComparison.OrdinalIgnoreCase);
var isHistoricalQueryRequested = string.Equals(workerMode, HistoricalMarketDataQueryExecution.ModeName, StringComparison.Ordinal);

if (isHistoricalQueryRequested)
{
    try
    {
        var cacheDirectory = builder.Configuration["HistoricalMarketQuery:CacheDirectory"] ?? "/home/aiq-public-synthetic-cache";
        builder.Services.AddPublicSyntheticHistoricalMarketDataQuery(cacheDirectory);
        builder.Services.AddTransient<HistoricalMarketDataQueryExecution>();
        using var queryHost = builder.Build();
        return await queryHost.Services.GetRequiredService<HistoricalMarketDataQueryExecution>()
            .ExecuteAsync(Console.OpenStandardInput(), Console.Out, Console.Error);
    }
    catch (Exception exception) when (exception is ArgumentException or IOException or UnauthorizedAccessException or InvalidOperationException)
    {
        await Console.Out.WriteAsync("{\"contractVersion\":\"aiq-historical-query-v2\",\"state\":\"Unavailable\",\"instrument\":null,\"interval\":null,\"range\":null,\"candles\":null,\"provenance\":null,\"generatedAtUtc\":null,\"failure\":\"Unavailable\",\"analytics\":null}");
        return 0;
    }
}

TwelveDataConfiguration twelveDataConfiguration;
SqliteStorageConfiguration sqliteStorageConfiguration;
var isExperimentExecutionRequested = builder.Configuration["Experiment:SnapshotIdentity"] is not null
    || builder.Configuration["Experiment:SnapshotVersion"] is not null;
var isFeatureExecutionRequested = builder.Configuration["Feature:SnapshotIdentity"] is not null
    || builder.Configuration["Feature:SnapshotVersion"] is not null;
var isDurableExperimentExecutionRequested = builder.Configuration["DurableExperiment:SnapshotIdentity"] is not null
    || builder.Configuration["DurableExperiment:SnapshotVersion"] is not null;
var isDurableExperimentDiscoveryRequested =
    builder.Configuration["DurableExperimentDiscovery:SnapshotIdentity"] is not null
    || builder.Configuration["DurableExperimentDiscovery:ExperimentDefinitionIdentity"] is not null
    || builder.Configuration["DurableExperimentDiscovery:MaximumResultCount"] is not null;

ExperimentExecutionConfiguration? experimentExecutionConfiguration = null;
DurableExperimentExecutionConfiguration? durableExperimentExecutionConfiguration = null;
DurableExperimentDiscoveryConfiguration? durableExperimentDiscoveryConfiguration = null;
if (isDurableExperimentDiscoveryRequested)
{
    try
    {
        durableExperimentDiscoveryConfiguration =
            DurableExperimentDiscoveryConfiguration.From(builder.Configuration);
    }
    catch (ArgumentException)
    {
        Console.Error.WriteLine("Invalid mandatory durable experiment discovery configuration.");
        return 1;
    }
}
else if (isDurableExperimentExecutionRequested)
{
    try { durableExperimentExecutionConfiguration = DurableExperimentExecutionConfiguration.From(builder.Configuration); }
    catch (ArgumentException) { Console.Error.WriteLine("Invalid mandatory durable experiment configuration."); return 1; }
}
if (!isDurableExperimentDiscoveryRequested && isExperimentExecutionRequested)
{
    try
    {
        experimentExecutionConfiguration = ExperimentExecutionConfiguration.From(builder.Configuration);
    }
    catch (ArgumentException)
    {
        Console.Error.WriteLine("Invalid mandatory experiment configuration.");
        return 1;
    }
}

if (isPersistentSqliteQualificationRequested)
{
    twelveDataConfiguration = new TwelveDataConfiguration("wp04-qualification-no-provider");
}
else try
{
    var configuredRequestTimeoutSeconds = builder.Configuration[requestTimeoutSecondsPath];
    var requestTimeoutSeconds = string.IsNullOrWhiteSpace(configuredRequestTimeoutSeconds)
        ? TwelveDataConfiguration.DefaultRequestTimeoutSeconds
        : int.Parse(configuredRequestTimeoutSeconds, CultureInfo.InvariantCulture);
    twelveDataConfiguration = new TwelveDataConfiguration(
        builder.Configuration[apiKeyPath] ?? string.Empty,
        requestTimeoutSeconds);
}
catch (Exception exception) when (exception is ArgumentException or FormatException or OverflowException)
{
    Console.Error.WriteLine($"Invalid mandatory configuration: {apiKeyPath} or {requestTimeoutSecondsPath}.");
    return 1;
}

try
{
    var configuredCreateParentDirectoryForInitialization =
        builder.Configuration[createParentDirectoryForInitializationPath];
    if (!string.IsNullOrWhiteSpace(configuredCreateParentDirectoryForInitialization)
        && !bool.TryParse(configuredCreateParentDirectoryForInitialization, out _))
    {
        throw new ArgumentException("The SQLite parent-directory initialization setting must be a Boolean value.");
    }

    sqliteStorageConfiguration = new SqliteStorageConfiguration(
        builder.Configuration[databasePath] ?? string.Empty,
        bool.TryParse(configuredCreateParentDirectoryForInitialization, out var createParentDirectoryForInitialization)
            && createParentDirectoryForInitialization);
}
catch (ArgumentException)
{
    Console.Error.WriteLine($"Invalid mandatory persistence configuration: {databasePath} or {createParentDirectoryForInitializationPath}.");
    return 1;
}

VisualizationHandoffOptions visualizationHandoffOptions;
try
{
    visualizationHandoffOptions = VisualizationHandoffOptions.From(builder.Configuration);
}
catch (ArgumentException)
{
    Console.Error.WriteLine("Invalid visualization handoff configuration.");
    return 1;
}

builder.Services.AddApplication();
builder.Services.AddInfrastructure(twelveDataConfiguration, sqliteStorageConfiguration);
builder.Services.AddSingleton(new SqlitePersistenceDiagnostics(sqliteStorageConfiguration));
builder.Services.AddSingleton(new VisualizationReadModelFilePublisher(visualizationHandoffOptions.HandoffPath));
builder.Services.AddSingleton<AtomicVisualizationReadModelStore>();
builder.Services.AddSingleton<IVisualizationReadModelStore>(serviceProvider =>
    new VisualizationReadModelFilePublishingStore(
        serviceProvider.GetRequiredService<AtomicVisualizationReadModelStore>(),
        serviceProvider.GetRequiredService<VisualizationReadModelFilePublisher>()));
builder.Services.AddTransient<PipelineExecution>();
builder.Services.AddTransient<FeatureExecution>();
builder.Services.AddTransient<ExperimentExecution>();
builder.Services.AddTransient<DurableExperimentExecution>();
builder.Services.AddTransient<DurableExperimentDiscoveryExecution>();
builder.Services.AddTransient<PersistentSqliteQualificationExecution>();
builder.Services.AddSingleton<IWorkerLifecycleLivenessGate>(_ => args.Contains("--wp08-test-liveness", StringComparer.Ordinal)
    ? new TestWorkerLifecycleLivenessGate()
    : new NoOpWorkerLifecycleLivenessGate());
builder.Services.AddTransient<SimulatedLiveVisualizationExecution>();

using var host = builder.Build();
using var observability = new WorkerObservabilityLifecycle();
observability.MarkReady();
if (isPersistentSqliteQualificationRequested)
{
    try
    {
        var qualificationConfiguration = PersistentSqliteQualificationConfiguration.From(builder.Configuration);
        var qualificationExitCode = host.Services.GetRequiredService<PersistentSqliteQualificationExecution>()
            .Execute(qualificationConfiguration);
        if (qualificationExitCode != 0 || !qualificationConfiguration.HttpEvidenceEnabled)
        {
            return qualificationExitCode;
        }

        return await PersistentSqliteQualificationEvidenceEndpoint.ServeAsync(qualificationConfiguration);
    }
    catch (ArgumentException)
    {
        Console.Error.WriteLine("Invalid mandatory persistent SQLite qualification or durable evidence configuration.");
        return 1;
    }
}
if (durableExperimentDiscoveryConfiguration is not null)
{
    return host.Services.GetRequiredService<DurableExperimentDiscoveryExecution>()
        .Execute(durableExperimentDiscoveryConfiguration);
}
if (durableExperimentExecutionConfiguration is not null)
{
    return host.Services.GetRequiredService<DurableExperimentExecution>().Execute(durableExperimentExecutionConfiguration);
}
if (experimentExecutionConfiguration is not null)
{
    return host.Services.GetRequiredService<ExperimentExecution>().Execute(experimentExecutionConfiguration);
}

if (isFeatureExecutionRequested)
{
    try
    {
        var featureConfiguration = FeatureExecutionConfiguration.From(builder.Configuration);
        return host.Services.GetRequiredService<FeatureExecution>().Execute(featureConfiguration);
    }
    catch (ArgumentException)
    {
        observability.MarkFailed();
        Console.Error.WriteLine("Invalid mandatory feature configuration.");
        return 1;
    }
}

if (string.Equals(workerMode, "Replay", StringComparison.OrdinalIgnoreCase)
    || (!string.IsNullOrWhiteSpace(workerMode)
        && !string.Equals(workerMode, "Historical", StringComparison.OrdinalIgnoreCase)))
{
    try
    {
        var workerConfiguration = SimulatedLiveVisualizationConfiguration.From(builder.Configuration);
        using var lifetime = new WorkerLifetimeCancellation();
        observability.ObserveCancellation(lifetime.Token);
        host.Services.GetRequiredService<VisualizationReadModelFilePublisher>().StartSession();
        try
        {
            return host.Services.GetRequiredService<SimulatedLiveVisualizationExecution>()
                .Execute(workerConfiguration, lifetime.Token);
        }
        catch (OperationCanceledException) when (lifetime.Token.IsCancellationRequested)
        {
            return 0;
        }
    }
    catch (ArgumentException)
    {
        Console.Error.WriteLine("Invalid Worker or Dataset configuration.");
        return 1;
    }
}

PipelineExecutionConfiguration pipelineExecutionConfiguration;
try
{
    pipelineExecutionConfiguration = PipelineExecutionConfiguration.From(builder.Configuration);
}
catch (ArgumentException)
{
    observability.MarkFailed();
    Console.Error.WriteLine("Invalid mandatory dataset configuration.");
    return 1;
}

var execution = host.Services.GetRequiredService<PipelineExecution>();
host.Services.GetRequiredService<VisualizationReadModelFilePublisher>().StartSession();
return execution.Execute(pipelineExecutionConfiguration);
