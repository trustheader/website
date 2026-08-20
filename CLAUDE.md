# TrustHeader website

Contributor and agent instructions live in `AGENTS.md`, which Claude Code and Codex both read.
One canonical file means the two cannot drift apart — so edit `AGENTS.md`, never this file.

Claude Code reads `CLAUDE.md` and not `AGENTS.md`, so without the import below it would see no
instructions at all. Anything Claude-Code-specific belongs below the import; everything else
belongs in `AGENTS.md`.

@AGENTS.md
