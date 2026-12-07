# Review by the sheet

A page of things waiting (Review & approve, or the World list's releases) becomes numbered contact sheets, 24 a sheet:
each thing's check picture, its id, and its measured flags under it — colour (its brightness against its picture), level,
size against what was asked, mended, crumbs off, put right by the queue, built by rule, a licence not known
commercial-OK. **Red is worth a glance; grey is a pass.**

Look at the sheets, name the few that are wrong, approve the rest in one call:

    approvals.sheet {page: review}                    → the sheets (out/review_sheets/<game>/<time>/), numbered
    approvals.all   {page: review, except: [ids]}     → everything on the page but those

**Safe to approve unseen** (`approvals.safe`, `approvals.safe_set`): the owner may mark low-risk classes (by default small
props that pass every measured check with nothing put right, mended, picked or built by rule) as safe to approve without
a look. **Off by default**, and only the person the approvals are for can switch it on — never an assistant.

Code: `forge/suite/reviewsheet.py`; tests `tests/test_build131_reviewsheet.py`.
