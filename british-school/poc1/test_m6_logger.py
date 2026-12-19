"""
M6 Test — Attendance logger (no camera needed).

Tests:
  1. 3 triggers for same person within 5 min  -> only 1 row written
  2. 2 different people                       -> 2 rows written
  3. Same person after cooldown expires       -> 2 rows total
  4. "unknown" never logged
  5. DB file created and readable

Run: python test_m6_logger.py
"""

import sys
import time
import sqlite3
from pathlib import Path

PASS = "[PASS]"
FAIL = "[FAIL]"

# Use a temp DB so we don't pollute the real attendance.db
TEST_DB = Path(__file__).parent / "attendance_test.db"
TEST_DB.unlink(missing_ok=True)

from attendance import AttendanceLogger

print("\n=== M6: Attendance Logger ===\n")
failures = 0

logger = AttendanceLogger(db_path=TEST_DB, cooldown=2)   # 2s cooldown for fast testing

# ------------------------------------------------------------------ Test 1
# 3 triggers same person within cooldown -> only 1 logged
print("1. Same person, 3 triggers within cooldown -> 1 row")

r1 = logger.log("Ahmed", 0.72)
r2 = logger.log("Ahmed", 0.68)
r3 = logger.log("Ahmed", 0.71)

rows = logger.recent()
ahmed_rows = [r for r in rows if r["name"] == "Ahmed"]

if r1 == True and r2 == False and r3 == False:
    print(f"  {PASS} log() return values: True, False, False")
else:
    print(f"  {FAIL} log() return values: {r1}, {r2}, {r3}  (expected True, False, False)")
    failures += 1

if len(ahmed_rows) == 1:
    print(f"  {PASS} 1 row in DB for Ahmed")
else:
    print(f"  {FAIL} {len(ahmed_rows)} rows in DB for Ahmed (expected 1)")
    failures += 1

# ------------------------------------------------------------------ Test 2
# 2 different people -> 2 rows
print("\n2. Two different people -> 2 rows")

logger.log("Sara", 0.81)
rows = logger.recent()
names_in_db = {r["name"] for r in rows}

if "Ahmed" in names_in_db and "Sara" in names_in_db:
    print(f"  {PASS} Both Ahmed and Sara in DB")
else:
    print(f"  {FAIL} DB contains: {names_in_db}")
    failures += 1

# ------------------------------------------------------------------ Test 3
# Same person after cooldown -> logged again
print("\n3. Same person after cooldown expires -> 2nd row")

print("  Waiting 2s for cooldown...")
time.sleep(2.1)

r4 = logger.log("Ahmed", 0.74)
ahmed_rows = [r for r in logger.recent() if r["name"] == "Ahmed"]

if r4 == True:
    print(f"  {PASS} log() returned True after cooldown")
else:
    print(f"  {FAIL} log() returned False — cooldown not expiring")
    failures += 1

if len(ahmed_rows) == 2:
    print(f"  {PASS} 2 rows for Ahmed in DB (correct)")
else:
    print(f"  {FAIL} {len(ahmed_rows)} rows for Ahmed (expected 2)")
    failures += 1

# ------------------------------------------------------------------ Test 4
# unknown never logged
print("\n4. 'unknown' never logged")

before = len(logger.recent())
logger.log("unknown", 0.30)
logger.log("unknown", 0.20)
after = len(logger.recent())

if before == after:
    print(f"  {PASS} unknown skipped — row count unchanged ({before})")
else:
    print(f"  {FAIL} unknown was logged — row count grew from {before} to {after}")
    failures += 1

# ------------------------------------------------------------------ Test 5
# DB readable, schema correct
print("\n5. DB file and schema")

if TEST_DB.exists():
    print(f"  {PASS} DB file exists ({TEST_DB.stat().st_size} bytes)")
else:
    print(f"  {FAIL} DB file not created")
    failures += 1

with sqlite3.connect(str(TEST_DB)) as conn:
    cols = [r[1] for r in conn.execute("PRAGMA table_info(attendance)").fetchall()]

expected = {"id", "name", "confidence", "timestamp"}
if expected.issubset(set(cols)):
    print(f"  {PASS} Schema columns: {cols}")
else:
    print(f"  {FAIL} Missing columns. Got: {cols}")
    failures += 1

# ------------------------------------------------------------------ Cleanup
import gc; gc.collect()   # force SQLite connections closed before delete
try:
    TEST_DB.unlink(missing_ok=True)
except PermissionError:
    pass  # Windows holds the file briefly; test result is unaffected

# ------------------------------------------------------------------ Summary
print("\n" + "=" * 34)
if failures == 0:
    print("  M6 PASSED -- attendance logger works")
    print("  Next: M7 -- display overlay + RECORDED flash")
else:
    print(f"  M6 FAILED -- {failures} check(s) failed")
print("=" * 34 + "\n")

sys.exit(0 if failures == 0 else 1)
