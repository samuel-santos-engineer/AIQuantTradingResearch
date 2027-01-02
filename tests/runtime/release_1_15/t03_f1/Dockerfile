# Packaging only. No default digest. Prior separate admission must verify the
# linux/amd64 child, config, runtime 10.0.13 and exact locked publish outputs.
# Minimal clean context: adapter/ and server/ from approved SDK 10.0.402.
# Use #539's six-lock graph for the unchanged server. No producer or secrets.
ARG ASPNET_AMD64_SHA256
FROM --platform=linux/amd64 mcr.microsoft.com/dotnet/aspnet@sha256:${ASPNET_AMD64_SHA256}
WORKDIR /opt/t03
COPY --chmod=0444 adapter/T03F1.dll adapter/T03F1.deps.json adapter/T03F1.runtimeconfig.json ./
COPY --chmod=0444 server/T03FullPair.dll server/T03FullPair.deps.json server/T03FullPair.runtimeconfig.json server/Microsoft.Data.Sqlite.dll server/SQLitePCLRaw.batteries_v2.dll server/SQLitePCLRaw.core.dll server/SQLitePCLRaw.provider.e_sqlite3.dll server/libe_sqlite3.so ./server/
ENV DOTNET_EnableDiagnostics=0 DOTNET_PROCESSOR_COUNT=1 DOTNET_CLI_TELEMETRY_OPTOUT=1 TMPDIR=/stage HOME=/stage
USER 1654:1654
ENTRYPOINT ["/usr/share/dotnet/dotnet", "/opt/t03/T03F1.dll"]
