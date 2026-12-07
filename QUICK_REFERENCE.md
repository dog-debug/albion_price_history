# Quick Reference Guide

## 🎯 What's New

Your workflow now:
- ✅ Runs for **5.5 hours** instead of processing just 1 file
- ✅ Processes **10-30+ files per week** (depending on size)
- ✅ Automatically selects the **most-behind server** first
- ✅ Splits large files at **90MB** to stay under GitHub's limit
- ✅ Preserves all existing data while adding new records

---

## 📊 Processing Timeline

```
WEEK 1:
Mon-Thu: No changes
Fri 23:00 UTC: Workflow triggers
  23:00-23:02  ► Setup repository and Python
  23:02-04:32  ► [5.5 hour processing window]
               │  Phase 1: Analyze servers (1 min)
               │  Phase 2: Download 10-30 files (30-90 min)
               │  Phase 3: Process all files (2-3 hours)
               │  Phase 4: Secondary server (20-40 min, if time)
  04:32-04:40  ► Cleanup, commit, and push
  04:40-05:00  ► Buffer time
Sat 05:00 UTC: Complete

WEEK 2: Repeat (possibly starting with different server)
```

---

## 🔢 File Processing Examples

### Example 1: Typical Week
```
Servers before processing:
  europe: 3 unprocessed files
  east:  12 unprocessed files  ← SELECTED (most behind)
  west:   1 unprocessed file

After 5.5 hours:
  europe: 3 unprocessed files  (unchanged)
  east:   2 unprocessed files  (10 downloaded & processed!)
  west:   1 unprocessed file   (unchanged)

Result: 10 files processed, 1,200+ items updated
```

### Example 2: File Size Handling
```
Processing item 123456 with 1,000,000 records:

Before processing:
  123456.json: 95 MB (existing 600,000 records)
  
New records to add: 400,000

After processing:
  123456.json:   90 MB (600,000 original records)
  123456_2.json: 90 MB (280,000 from 400,000 new)
  123456_3.json: 30 MB (120,000 from 400,000 new)
  
Total: 1,000,000 records across 3 files ✓
```

---

## 🕐 Time Allocation

Total: **6 hours** (GitHub Actions timeout)

```
┌─────────────────────────────────────┐
│ Overhead (setup, cleanup):  10 min  │
│                                     │
│ AVAILABLE FOR PROCESSING:  350 min  │
│                                     │
│ ├─ Phase 1 (analysis):      1 min   │
│ ├─ Phase 2 (download):     60 min   │ ← Dynamic
│ ├─ Phase 3 (process):     180 min   │ ← Main work
│ ├─ Phase 4 (secondary):    40 min   │ ← If time permits
│ └─ Buffer (cleanup):        5 min   │
│                                     │
│ Safety margin:              10 min  │
└─────────────────────────────────────┘
```

---

## 🎛️ Deadline Checkpoints

The workflow has **smart stopping points**:

```
Time → 

0:00 min  ┬─ Start
          │
1:00 min  ├─ Phase 1: Done
          │
31:00 min ├─ Phase 2: Done (downloads complete)
          │
211:00 min├─ Phase 3: Processing Phase
          │
          ├─ CHECK: Are we within 10 min of deadline?
          │         YES → Stop Phase 4, go to cleanup
          │         NO  → Continue
          │
325:00 min├─ Phase 4: Secondary server
          │
          ├─ CHECK: Are we within 5 min of deadline?
          │         YES → Stop, go to cleanup
          │         NO  → Continue processing
          │
330:00 min├─ CLEANUP: Commit and push
          │
360:00 min└─ COMPLETE (well before GitHub timeout)
```

---

## 📈 Expected Results

### Monthly Impact
```
Old System:
  Files processed per month: ~4 (1 per week)
  Average items updated: ~400-600

New System:
  Files processed per month: ~60-120 (10-30 per week)
  Average items updated: ~12,000-24,000
  
Improvement: 20x-60x more data processed!
```

---

## 🔍 How to Monitor

### During Execution
1. Go to GitHub → Actions tab
2. Click "Weekly AODP Market History Update"
3. Watch logs in real-time

### What to Look For
```
✓ [PHASE 1] Server analysis completes
✓ [PHASE 2] Files start downloading
✓ [PHASE 3] Files start processing
✓ [DEBUG] Items written count increasing
✓ [SUCCESS] File processing completes
✓ Git commit appears
```

### After Execution
1. Check `albion_data_dumps/{server}/formatted/` directory
2. Look for `_2.json`, `_3.json` files (indicates splitting)
3. Verify file sizes under 100MB
4. Sample a file: `python -m json.tool formatted/12345.json | head -20`

---

## 🐛 Troubleshooting Quick Tips

| Issue | Fix |
|-------|-----|
| Workflow times out | Already handled with 360-min timeout |
| File exceeds 100MB | Already handled with 90MB limit |
| Data looks wrong | Check logs for merge operation details |
| Processing is slow | Normal - processing 10-30 files takes time |
| Only 1 file processed | Check if other servers have unprocessed files |

---

## 📚 Documentation Files

- **`WORKFLOW_CHANGES.md`** - Technical deep dive (functions, algorithms)
- **`WORKFLOW_SUMMARY.md`** - Manager-friendly overview
- **`IMPLEMENTATION_CHECKLIST.md`** - What was changed, verification status
- **`QUICK_REFERENCE.md`** - This file! Quick tips and examples

---

## 💡 Key Concepts

### "Most Behind Server"
- Count unprocessed files on each server
- Server with highest count is processed first
- Ensures balanced data collection across all servers

### "90MB File Limit"
- GitHub allows 100MB files
- We use 90MB as safety margin
- Files auto-split at this point into `_2.json`, `_3.json`, etc.
- Each file is independently valid JSON

### "Data Merge"
- Existing records are preserved
- New records are added to the end
- All data in correct chronological order
- No duplication (same record isn't added twice)

### "Time Window"
- 5.5 hours available for processing
- 5-minute buffer before cleanup
- Stops gracefully to ensure commit/push completes
- Never exceeds 6-hour GitHub timeout

---

## 🚀 Getting Started

1. **Commit changes** to your repository
2. **Wait for next Friday 23:00 UTC**
3. **Monitor the GitHub Actions run**
4. **Check the formatted JSON files** for new data
5. **Celebrate!** You're now processing 20-60x more data

---

## 📞 Support

If something doesn't work:
1. Check GitHub Actions logs (very detailed)
2. Review `WORKFLOW_CHANGES.md` for technical details
3. Verify Python syntax: `python -m py_compile albion_data_extractor/ci_processor.py`
4. Test file validity: `python -m json.tool albion_data_dumps/europe/formatted/12345.json`

All changes are well-documented and easy to debug!
