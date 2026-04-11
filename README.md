# ClipEngine

A data pipeline system that extracts, transforms, and loads content from multiple sources into a central database.

## What It Does

ClipEngine pulls data from various online sources, processes and transforms it, and stores structured results in Supabase. It runs extraction workers on Cloudflare and orchestrates data flows through a monorepo architecture.

## Structure

- **apps/** — Frontend applications
- **worker/** — Cloudflare Worker data extraction jobs
- **supabase/** — Database schema and migrations
- **data/** — Raw and processed data files
- **scripts/** — Automation and utility scripts
- **sources/** — Source configuration and connectors

## Tech Stack

- **Workers:** Cloudflare Workers
- **Database:** Supabase (PostgreSQL)
- **Build:** Shell scripts, dev.sh for local development

## Setup

```bash
./dev.sh  # start local development
```
