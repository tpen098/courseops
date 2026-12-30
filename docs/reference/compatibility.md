# Compatibility

What stays stable as the tool changes, so courses and scripts can rely on it.

## Versions

The tool follows [semantic versioning](https://semver.org). Before 1.0, a minor
release may change behavior, and the release notes say how. From 1.0, only a
major release breaks a documented behavior.

## Course manifests

`version: 1` in `course.yaml` is the schema version, not the tool's version.
A change that would make a valid course invalid, or change what a key means,
needs a new schema version, and the tool keeps reading the old one with a
documented way to move over. New optional keys can arrive within a version.

## Rules

Rule IDs are permanent. A rule may get a clearer message or a wider check, but
an ID is never reused or renumbered, so suppressions in `checks.ignore` keep
working.

## JSON output

The envelope has its own `schema_version`. Within a version, keys are only
added. Removing or renaming one needs a new version. See [json](json.md).

## Generated files

The student archive, its manifest and `.course-sync.json` are generated and
may change shape between minor versions before 1.0. The sync manifest carries
a `schema_version`, and a sync refuses one it cannot read rather than guessing.
