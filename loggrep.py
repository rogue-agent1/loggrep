#!/usr/bin/env python3
"""loggrep — Search log files with timestamp awareness and smart filtering.

Usage:
    loggrep FILE PATTERN                    Search for pattern
    loggrep FILE PATTERN --after "1h"       Last 1 hour only
    loggrep FILE PATTERN --level ERROR      Filter by log level
    loggrep FILE --tail 20                  Last 20 lines
    loggrep FILE --stats                    Log level statistics
    loggrep FILE PATTERN --context 3        Show 3 lines context
    loggrep FILE PATTERN --json             JSON output
    loggrep FILE1 FILE2 PATTERN             Search multiple files
"""

import argparse
import json
import os
import re
import sys
from datetime import datetime, timedelta

# Common timestamp patterns
TS_PATTERNS = [
    (re.compile(r'\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}'), "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S"),
    (re.compile(r'\d{2}/\w{3}/\d{4}:\d{2}:\d{2}:\d{2}'), "%d/%b/%Y:%H:%M:%S", None),
    (re.compile(r'\w{3}\s+\d{1,2}\s+\d{2}:\d{2}:\d{2}'), None, None),  # syslog
]

LEVEL_PATTERN = re.compile(
    r'\b(TRACE|DEBUG|INFO|WARN(?:ING)?|ERROR|FATAL|CRITICAL|SEVERE|NOTICE)\b',
    re.IGNORECASE
)

LEVEL_COLORS = {
    "TRACE": "\033[90m", "DEBUG": "\033[36m", "INFO": "\033[32m",
    "WARN": "\033[33m", "WARNING": "\033[33m",
    "ERROR": "\033[31m", "FATAL": "\033[91m", "CRITICAL": "\033[91m",
    "SEVERE": "\033[91m", "NOTICE": "\033[34m",
}
RESET = "\033[0m"
BOLD = "\033[1m"
HIGHLIGHT = "\033[43;30m"  # yellow bg


def parse_duration(s):
    """Parse duration string like '1h', '30m', '2d' into timedelta."""
    units = {"s": "seconds", "m": "minutes", "h": "hours", "d": "days", "w": "weeks"}
    match = re.match(r'^(\d+)([smhdw])$', s.strip())
    if not match:
        raise ValueError(f"Invalid duration: {s} (use 30m, 1h, 2d, etc.)")
    val, unit = int(match.group(1)), match.group(2)
    return timedelta(**{units[unit]: val})


def extract_timestamp(line):
    """Try to extract a datetime from a log line."""
    for pattern, fmt1, fmt2 in TS_PATTERNS:
        m = pattern.search(line)
        if m:
            ts_str = m.group()
            for fmt in [fmt1, fmt2]:
                if fmt:
                    try:
                        return datetime.strptime(ts_str, fmt)
                    except ValueError:
                        continue
    return None


def extract_level(line):
    """Extract log level from line."""
    m = LEVEL_PATTERN.search(line)
    return m.group(1).upper() if m else None


def highlight_pattern(line, pattern):
    """Highlight matching pattern in line."""
    if not pattern:
        return line
    return pattern.sub(lambda m: f"{HIGHLIGHT}{m.group()}{RESET}", line)


def colorize_level(line):
    """Colorize log level in line."""
    def repl(m):
        lvl = m.group(1).upper()
        color = LEVEL_COLORS.get(lvl, "")
        return f"{color}{m.group(1)}{RESET}"
    return LEVEL_PATTERN.sub(repl, line)


def get_stats(filepath):
    """Get log level statistics."""
    counts = {}
    total = 0
    first_ts = last_ts = None
    with open(filepath) as f:
        for line in f:
            total += 1
            lvl = extract_level(line)
            if lvl:
                # Normalize WARNING -> WARN
                if lvl == "WARNING":
                    lvl = "WARN"
                counts[lvl] = counts.get(lvl, 0) + 1
            ts = extract_timestamp(line)
            if ts:
                if first_ts is None:
                    first_ts = ts
                last_ts = ts

    print(f"📊 Log stats: {filepath}")
    print(f"   Total lines: {total:,}")
    if first_ts and last_ts:
        span = last_ts - first_ts
        print(f"   Time span: {first_ts} → {last_ts} ({span})")
    print()
    if counts:
        order = ["TRACE", "DEBUG", "INFO", "NOTICE", "WARN", "ERROR", "FATAL", "CRITICAL", "SEVERE"]
        for lvl in order:
            if lvl in counts:
                color = LEVEL_COLORS.get(lvl, "")
                bar = "█" * min(50, counts[lvl] * 50 // max(counts.values()))
                print(f"   {color}{lvl:<10}{RESET} {counts[lvl]:>6,}  {bar}")
    else:
        print("   No log levels detected.")


def search_file(filepath, pattern=None, level=None, after=None, context=0,
                tail=0, as_json=False, color=True, invert=False):
    """Search a log file with filters."""
    now = datetime.now()
    cutoff = now - after if after else None
    regex = re.compile(pattern, re.IGNORECASE) if pattern else None

    results = []
    context_buffer = []
    lines_after = 0
    matched_count = 0

    with open(filepath) as f:
        lines = f.readlines()

    if tail and not pattern:
        lines = lines[-tail:]

    for i, line in enumerate(lines):
        line = line.rstrip("\n")

        # Timestamp filter
        if cutoff:
            ts = extract_timestamp(line)
            if ts and ts < cutoff:
                continue

        # Level filter
        if level:
            line_level = extract_level(line)
            if not line_level or not any(
                line_level.startswith(l) for l in level.upper().split(",")
            ):
                continue

        # Pattern match
        if regex:
            match = bool(regex.search(line))
            if invert:
                match = not match
            if match:
                matched_count += 1
                if as_json:
                    entry = {"line": i + 1, "text": line}
                    lvl = extract_level(line)
                    if lvl:
                        entry["level"] = lvl
                    ts = extract_timestamp(line)
                    if ts:
                        entry["timestamp"] = ts.isoformat()
                    results.append(entry)
                else:
                    # Print context before
                    for ctx_line in context_buffer[-context:]:
                        print(f"  {ctx_line}")
                    if color:
                        line = colorize_level(highlight_pattern(line, regex))
                    print(f"{BOLD}{filepath}:{i+1}{RESET}  {line}" if len(sys.argv) > 3 else line)
                    lines_after = context
                context_buffer = []
            else:
                if lines_after > 0:
                    print(f"  {line}")
                    lines_after -= 1
                else:
                    context_buffer.append(line)
        else:
            # No pattern — just print (with level/time filters applied)
            if color:
                line = colorize_level(line)
            print(line)
            matched_count += 1

    if as_json:
        output = {"file": filepath, "matches": matched_count, "results": results}
        print(json.dumps(output, indent=2))
    elif pattern:
        print(f"\n{'─'*40}")
        print(f"📎 {matched_count} matches in {filepath}")


def main():
    parser = argparse.ArgumentParser(description="Search log files smartly")
    parser.add_argument("files", nargs="+", help="Log file(s) and optional pattern (last arg)")
    parser.add_argument("--after", metavar="DUR", help="Only lines after duration ago (1h, 30m, 2d)")
    parser.add_argument("--level", metavar="LVL", help="Filter by level (ERROR, WARN,ERROR, etc.)")
    parser.add_argument("--context", "-C", type=int, default=0, help="Context lines")
    parser.add_argument("--tail", "-n", type=int, default=0, help="Last N lines")
    parser.add_argument("--stats", action="store_true", help="Show log level statistics")
    parser.add_argument("--json", action="store_true", dest="as_json")
    parser.add_argument("--no-color", action="store_true")
    parser.add_argument("--invert", "-v", action="store_true", help="Invert match")
    args = parser.parse_args()

    # Separate files from pattern: last arg is pattern if it's not a file
    files = []
    pattern = None
    for f in args.files:
        if os.path.isfile(f):
            files.append(f)
        else:
            pattern = f

    if not files:
        print("Error: No valid files found", file=sys.stderr)
        sys.exit(1)

    after = parse_duration(args.after) if args.after else None

    for filepath in files:
        if args.stats:
            get_stats(filepath)
        else:
            search_file(
                filepath, pattern=pattern, level=args.level, after=after,
                context=args.context, tail=args.tail, as_json=args.as_json,
                color=not args.no_color, invert=args.invert,
            )


if __name__ == "__main__":
    main()
