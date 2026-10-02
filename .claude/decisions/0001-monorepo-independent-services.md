# 0001. Monorepo with services behaving as separate repositories

**Status:** accepted · **Date:** 2026-10-02

## Context

The project consists of several microservices in Python, Rust, and TypeScript. In real companies such services often belong to different teams and live in different repositories.

## Options

- Separate repositories — honest, but inconvenient for a single developer.
- A monorepo with a uv workspace — one `uv.lock` and one environment for all Python services. Simple, but dependency versions are shared by everyone, which contradicts independent services.
- A monorepo where every service is an independent project.

## Decision

A monorepo as the storage location, but services behave like separate repositories: each has its own `pyproject.toml`, `uv.lock`, and `.venv`, there are no imports between services, and each has its own CI workflow with a path filter.

## Consequences

- The convenience of one repository without losing independence.
- Shared code must be explicitly versioned (see 0008).
- Event contracts cannot live in a shared folder (see 0005).
