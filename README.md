# loggrep

Search log files with timestamp awareness, level filtering, and stats. Pure Python, zero dependencies.

## Usage

```bash
# Search for pattern
loggrep app.log "connection refused"

# Last hour only
loggrep app.log timeout --after 1h

# Filter by level
loggrep app.log --level ERROR
loggrep app.log --level WARN,ERROR

# Tail last 20 lines
loggrep app.log --tail 20

# Log statistics
loggrep app.log --stats

# Context lines
loggrep app.log exception --context 3

# Multiple files
loggrep *.log "OOM"

# JSON output
loggrep app.log panic --json

# Invert match
loggrep app.log DEBUG -v
```

## Features

- **Timestamp-aware** — `--after 1h/30m/2d` filters by time
- **Level filtering** — ERROR, WARN, INFO, DEBUG, etc.
- **Statistics** — `--stats` shows level distribution with bar chart
- **Pattern highlighting** — matches highlighted in-line
- **Level colorizing** — ERROR=red, WARN=yellow, INFO=green
- **Context lines** — `-C 3` for surrounding lines
- **Multi-file** search with file:line prefixes
- **JSON output** for scripting
- **Zero dependencies**

## License

MIT
