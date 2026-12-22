# FLOOD work log

## Current status

Planning and baseline preservation are complete. The original `main` commit is `9a6e4305453676f5cdbcac01a5d6ee88f36c85fe`.

## Completed

- Verified the connected GitHub identity and repository permissions: admin, maintain, pull, and push.
- Confirmed `main` is the default branch and inspected the complete initial tree and both commits.
- Confirmed that the initial README and both application entry points were placeholders; no issues, pull requests, or existing CI workflow were found.
- Created `backup-before-agent` at the original commit as a recovery branch.
- Retrieved the source files through the GitHub API and confirmed that the container has Python 3.13, CMake 3.31, GCC 14, and Clang 17.
- Designed a deterministic, regular-grid exploratory model with explicit assumptions and documented safety limits.

## In progress

- Implementing the C++17 model, command-line interface, sample terrain data, tests, launcher, documentation, and CI workflow.
- Validating the local build and preparing the first feature commit.

## Constraints and decisions

- The available GitHub connector exposes branch creation and file/commit writes but does not expose a tag-creation action. The original state is therefore preserved as a branch; no claim is made that the requested `backup-before-agent` tag exists.
- A direct `git clone` attempt failed because the execution environment could not resolve `github.com`. Source was retrieved through the authenticated GitHub API. Changes will be submitted as parent-linked commits with fast-forward ref updates; no force-push or history rewrite will be used.
- The repository has no terrain dataset, rainfall observations, calibration data, or domain-specific specification. The implementation is consequently an explicitly simplified, exploratory grid model, not an operational flood forecast or validated engineering model.
- No environment secrets or paid services are needed. The `.env.example` file documents that no runtime environment variables are required.

## Pending

- Complete build and integration-test verification, including a clean-source rebuild.
- Review diffs and scan new files for accidental credentials.
- Push stable logical commits to `main`, then verify the remote commit and CI run.
- Check the definition-of-done list and report any remaining limitations.
