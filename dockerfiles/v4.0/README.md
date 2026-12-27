# HWEncoderX 4.0

The [Dockerfile](../../Dockerfile), [Compose configuration](../../compose.yaml) and [NVIDIA overlay](../../compose.nvidia.yaml) in this directory link to the files at the repository root.

Run the build from the repository root so Docker can include the application and its dependencies.

```sh
docker build -f dockerfiles/v4.0/Dockerfile -t hwencoderx:4.0 .
```

Follow the [Linux setup instructions](../../TECHNICAL.md#docker-on-linux) to configure the administrator, GPU and media directories. For a local build, enter your TMDB key in Settings.

The [quick start](../../README.md#quick-start) covers the published images on Docker Hub and GitHub Container Registry.
