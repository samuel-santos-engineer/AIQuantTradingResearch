# Build context is tests/runtime/release_1_15.
FROM --platform=linux/amd64 mcr.microsoft.com/dotnet/sdk:10.0@sha256:3a48280a9a7c6276c3eeaba1efa6a08820f18c84fb9e6274c187719ecfaf9fbc AS build
WORKDIR /source
COPY t03_readonly_probe/T03ReadOnlyProbe.csproj t03_readonly_probe/Program.cs ./
RUN dotnet publish T03ReadOnlyProbe.csproj -c Release -o /publish

FROM --platform=linux/amd64 mcr.microsoft.com/dotnet/aspnet:10.0@sha256:e4b445f93a5deeb6bd7de300febceb8dd7e481ac65ccf1b474eddc3642a3010f
RUN apt-get update \
    && apt-get install -y --no-install-recommends libsqlite3-0 python3 \
    && rm -rf /var/lib/apt/lists/*
ARG T03_SOURCE_REVISION
LABEL org.opencontainers.image.revision=$T03_SOURCE_REVISION
WORKDIR /probe
COPY --from=build /publish/ ./
COPY test_t03_readonly_probe.py ./
ENV DOTNET_EnableDiagnostics=0 PYTHONDONTWRITEBYTECODE=1 TMPDIR=/scratch
USER 1654:1654
ENTRYPOINT ["python3", "-I", "-B", "/probe/test_t03_readonly_probe.py", "--inside"]
