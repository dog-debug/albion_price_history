# Weekly AODP Market History Update - Workflow Changes

## Summary

The `weekly-update.yml` workflow and `ci_processor.py` have been completely redesigned to:

1. **Maximize data processing** within a fixed 5.5 hour time window
2. **Prioritize servers intelligently** by finding which server needs the most work
3. **Handle large files gracefully** by splitting them at 90MB with sequential naming (`_2`, `_3`, etc.)
4. **Process multiple files** sequentially until the time window runs out

## Changes Made

### 1. Workflow Configuration (`weekly-update.yml`)

**Changed:**
- `timeout-minutes: 300` → `timeout-minutes: 360` (5 hours → 6 hours)
  - Provides 6 hours total job time for 5.5 hours of processing + cleanup overhead

### 2. CI Processor Logic (`albion_data_extractor/ci_processor.py`)

#### New Time Management
- Added `import time` for precise timing control
- All processing must complete within **5.5 hours (19,800 seconds)**
- **5-minute buffer** before deadline to allow commit/push without timeout
- Detailed logging of elapsed and remaining time

#### New Server Selection Strategy

**Old Logic:**
- Process one server at a time (priority order: europe → east → west)
- Process only one file per run
- No intelligence about which server needs work

**New Logic:**
1. **Phase 1:** Check all servers' `.processed.txt` files
   - Count unprocessed files for each server
   - Identify which server is "most behind" (has most unprocessed files)
   - Display file counts for each server

2. **Phase 2:** Download entire database for most-behind server
   - Download all available unprocessed files for that server
   - Extract each immediately after download (parallelism)
   - Continue until time window limit (10-minute buffer)

3. **Phase 3:** Process extracted files
   - Process all extracted files from Phase 2
   - Stop when deadline approaches (5-minute buffer)

4. **Phase 4:** Secondary servers (if time permits)
   - If > 20 minutes remain, process next-most-behind server
   - Limit to 3 files per secondary server
   - Same deadline checks

#### New Functions

**`count_unprocessed_files(server_name: str) -> int`**
- Counts unprocessed SQL files for a specific server
- Returns count of files in server's history directory not in `.processed.txt`

**`find_most_behind_server(servers: List[str]) -> str`**
- Analyzes all servers
- Prints file count for each
- Returns server name with most unprocessed files

**Modified: `process_market_history_files(server_name: str, deadline_time: float) -> int`**
- Now accepts `deadline_time` parameter (Unix timestamp)
- Processes **multiple files** instead of just one
- Checks deadline before processing each file
- Returns count of files processed

#### File Size Splitting (90MB Limit)

**Old Logic:**
- Manual string concatenation with `f.write()`
- Complex logic to handle file splitting
- Risk of malformed JSON

**New Logic:**
- Uses Python's `json.dump()` for guaranteed valid JSON
- **90MB safety limit** (GitHub's 100MB limit minus buffer)
- Automatic splitting with sequential naming:
  - First file: `item_id.json`
  - Overflow files: `item_id_2.json`, `item_id_3.json`, etc.
- Preserves existing file numbering to avoid conflicts
- Merges all data before writing (existing + new records)

**File splitting algorithm:**
```python
if estimated_file_size > 90MB and current_records:
    # Write current file with name: item_id_N.json
    # Start new file with incremented number
```

#### JSON Merge with Splitting

When a file exceeds 90MB:

1. Load existing JSON from base file
2. Merge with new records
3. Calculate file splits needed
4. Write to multiple files:
   - File 1: `item_id.json` (if no prior splits)
   - File 2+: `item_id_2.json`, `item_id_3.json`, etc.
5. Each file is valid JSON with 2-space indentation

### 3. Import Changes

Added to imports:
```python
import time
```

## Timing Breakdown

### Total Workflow Time: 6 hours (360 minutes)

- **Upload time:** ~2-5 minutes
- **Setup:** ~1-2 minutes
- **Available for processing:** 5.5 hours (19,800 seconds)
  - Download phase: Adjusts dynamically
  - Processing phase: Continues until 5-minute buffer
- **Cleanup:** ~5 minutes
- **Commit/push:** ~5-10 minutes

### Processing Deadlines (Checkpoints)

- **Download cutoff:** `deadline - 10 minutes` (stop downloading new files)
- **Processing cutoff:** `deadline - 5 minutes` (stop processing, allow cleanup)
- **Job timeout:** 6 hours (GitHub Action limit)

## Example Execution Flow

```
START (5.5 hour window begins)
↓
[PHASE 1] Check all servers
  - europe: 3 unprocessed files
  - east: 12 unprocessed files ← Most behind
  - west: 1 unprocessed file
↓
[PHASE 2] Download east server files
  - Download market_history_2024_08.sql.gz → Extract
  - Download market_history_2024_09.sql.gz → Extract
  - Download market_history_2024_10.sql.gz → Extract
  - Time check: 2 hours elapsed, 3.5 hours remaining
  - Download market_history_2024_11.sql.gz → Extract
  - Time check: 3 hours elapsed, 2.5 hours remaining
  - Continue until 10-minute buffer
↓
[PHASE 3] Process extracted files
  - Process market_history_2024_08.sql (split into 2 files if > 90MB)
  - Process market_history_2024_09.sql (split into 3 files if > 90MB)
  - Process market_history_2024_10.sql
  - Check time: 4.5 hours elapsed, 1 hour remaining
  - Continue until 5-minute buffer
↓
[PHASE 4] Check if time for secondary server
  - 1 hour remaining > 20 minutes threshold
  - Process up to 3 files from west server
  - Time check: approaching deadline
  - STOP to allow cleanup
↓
CLEANUP (commit/push)
↓
END (within 6 hour job timeout)
```

## Benefits

1. **Maximizes data**: Downloads and processes as many files as possible
2. **Intelligent scheduling**: Balances work across servers based on need
3. **No data loss**: JSON merge ensures existing records preserved
4. **GitHub compatible**: 90MB limit prevents push failures
5. **Predictable completion**: Deadline-based logic ensures finish within 6 hours
6. **Better transparency**: Detailed logging at each phase

## File Examples

### Example: Large Item Split

If item `123456` has 500,000 records:

```
Before:  albion_data_dumps/europe/formatted/123456.json (89MB)
         albion_data_dumps/europe/formatted/123456_2.json (75MB)

After processing adds 200,000 new records:
         albion_data_dumps/europe/formatted/123456.json (89MB - all existing)
         albion_data_dumps/europe/formatted/123456_2.json (89MB - rest existing + some new)
         albion_data_dumps/europe/formatted/123456_3.json (50MB - remaining new records)
```

All three files contain valid JSON arrays and can be independently parsed.

## Testing Recommendations

1. **Local testing**: Set time window to 60 seconds instead of 5.5 hours
2. **Verify file splits**: Check that `_2`, `_3` files are valid JSON
3. **Verify merges**: Ensure records from multiple runs are present
4. **Monitor timing**: Check logs for deadline behavior

## Troubleshooting

### Workflow times out
- Increase `timeout-minutes` in `weekly-update.yml`
- Reduce `deadline_time` calculation (e.g., 5 hours instead of 5.5)

### Files exceed 100MB
- Already handled: uses 90MB limit
- Verify splitting is working in logs

### Data not merging properly
- Check `.processed.txt` file integrity
- Verify JSON is valid with `json.tool`

### Server not processing
- Check server has unprocessed files in `.processed.txt`
- Verify download URLs are accessible
- Check network logs for timeouts
