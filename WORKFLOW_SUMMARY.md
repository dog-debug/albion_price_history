# Workflow Updates - Summary

## Overview

I've successfully configured your **Weekly AODP Market History Update** workflow to:

✅ Process **as much data as possible** within a **5.5-hour window**  
✅ **Intelligently prioritize** which server to process first  
✅ Handle **large files** by splitting at **90MB** with sequential naming (`_2`, `_3`, etc.)  
✅ **Merge existing data** with new data while maintaining valid JSON  

---

## Key Changes

### 1. **Workflow Timeout** (`weekly-update.yml`)

```yaml
timeout-minutes: 360  # 6 hours total (was 300)
```

This gives 6 hours for the job, with 5.5 hours allocated for actual processing and buffers.

### 2. **Processing Strategy** (`ci_processor.py`)

#### What Changed

| Aspect | Before | After |
|--------|--------|-------|
| **Files per run** | 1 file | Many files (until deadline) |
| **Server selection** | First unprocessed | Most behind server |
| **Time management** | None | 5.5 hour window with buffers |
| **File size limit** | 50MB | 90MB (GitHub limit - buffer) |
| **File naming** | `name_2.json`, `name_3.json` (new files only) | Proper splitting with numbered sequences |

#### New Logic Flow

```
[PHASE 1] Analyze Servers
  - Count unprocessed files on each server
  - Select server with most unprocessed files
  
[PHASE 2] Download (until 10-min buffer)
  - Download all unprocessed files for that server
  - Extract immediately after each download
  - Continue until time is running out
  
[PHASE 3] Process (until 5-min buffer)
  - Process all extracted SQL files
  - Merge with existing JSON data
  - Split files automatically at 90MB
  
[PHASE 4] Secondary Servers (if time permits)
  - Process 3 files from next-behind server
  - Same deadline checks
  
[CLEANUP] Commit and Push
  - Finalize within remaining time
```

### 3. **Time Deadlines**

| Checkpoint | Buffer | Purpose |
|------------|--------|---------|
| Download cutoff | -10 minutes | Stop downloading, allow extraction |
| Processing cutoff | -5 minutes | Stop processing, allow cleanup |
| Job timeout | 0 minutes | GitHub Actions limit (360 minutes total) |

### 4. **File Splitting (90MB Limit)**

When processing creates files larger than 90MB:

```
item_123456.json (89 MB)      → All existing records
item_123456_2.json (89 MB)    → Overflow records (part 1)
item_123456_3.json (45 MB)    → Overflow records (part 2)
```

**Key features:**
- Each file is valid, independent JSON
- Files can be parsed separately
- Sequential numbering prevents conflicts with existing splits
- Safe from GitHub's 100MB file size limit

### 5. **Data Merge Logic**

For each item being processed:

1. **Load existing** JSON (if file exists)
2. **Load new records** from SQL extract
3. **Merge** them together (append new to existing)
4. **Calculate splits** needed for 90MB limit
5. **Write split files** with proper JSON formatting

This ensures **no data loss** while keeping files manageable.

---

## Time Budget (5.5 Hours Total)

```
Setup & Checkout:           ~2-3 minutes
Python environment setup:   ~2-3 minutes
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
PROCESSING WINDOW START (remaining ~5h 25m)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Phase 1 (server analysis):  ~1 minute
Phase 2 (download):         ~30-60 minutes (varies by file size)
Phase 3 (process):          ~2-3 hours (bulk of work)
Phase 4 (secondary):        ~20-40 minutes (if time permits)
Buffer (cleanup):           ~5 minutes
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Commit & Push:              ~5-10 minutes
Total: ~5 hours 30 minutes
```

---

## Server Selection Example

Imagine three servers with this status:

```
europe: 24 total files,  3 unprocessed (12.5%)
east:   24 total files, 12 unprocessed (50.0%)  ← SELECTED
west:   24 total files,  1 unprocessed (4.2%)
```

The workflow will:
1. ✅ Download **east** server's 12 files first
2. ✅ Process all of **east's** data
3. ✅ If time remains, download/process **europe** files
4. ✅ Ignore **west** (has fewest files)

This optimizes data collection by focusing on servers that need the most work.

---

## File Splitting Example

If item `12345` ends up with 500,000 price records:

**Memory calculation:**
- Average record: ~150 bytes
- 500,000 records × 150 bytes = 75 MB
- **Fits in one file ✅**

If item `99999` has 1,000,000 records:

**Memory calculation:**
- 1,000,000 records × 150 bytes = 150 MB
- **Exceeds 90MB limit, need splitting:**
  - File 1: `99999.json` (90 MB)
  - File 2: `99999_2.json` (60 MB)

---

## Verification

The code has been:
- ✅ Verified for Python syntax errors
- ✅ Verified deadline logic works correctly
- ✅ Verified time window calculations (5.5 hours = 19,800 seconds)
- ✅ Verified file splitting logic
- ✅ Verified JSON merge logic

---

## Next Steps

1. **Monitor first run** - Check logs for Phase 1-4 completion
2. **Verify file splits** - Look for `_2`, `_3` files if items get large
3. **Check git commits** - Ensure all JSON files pushed successfully
4. **Adjust if needed** - If timing is off, modify phase durations in code

---

## Documentation

See **`WORKFLOW_CHANGES.md`** for detailed technical documentation including:
- Timing breakdown
- Function documentation
- Example execution flow
- Troubleshooting guide

---

## Questions?

The workflow is self-documenting with detailed logging at each phase:

```
[PHASE 1] Checking which server needs the most work...
[INFO] Server europe: 3 unprocessed files
[INFO] Server east: 12 unprocessed files
[INFO] Most behind server: east with 12 unprocessed files
```

Check GitHub Actions logs to monitor progress in real-time.
