# PRD: Expense Receipts in the Mobile App (SYNTHETIC TEST FIXTURE)

> This PRD is invented for automated tests. It is not a real product spec.

## Problem
Employees submit expenses on the web portal by typing amounts from paper receipts. 30% of submissions are rejected for missing or unreadable receipts, and finance spends ~6 hours/week chasing them.

## Goals
- Employees can photograph a receipt in the mobile app and attach it to an expense.
- The amount, date and merchant are pre-filled from the photo.
- Approvers see the receipt image next to the expense.

## Users
- **Employee:** submits expenses.
- **Approver:** line manager who approves or rejects.
- **Finance admin:** exports approved expenses.

## Requirements
1. Capture a receipt with the phone camera or pick one from the gallery (JPEG/PNG/HEIC, max 10 MB).
2. Extract amount, currency, date and merchant name. The employee can correct any field before submitting.
3. Store receipt images for 7 years. Images are visible only to the submitter, their approver and finance admins.
4. Approvers see a thumbnail in the approval list and can open the full image.
5. Submitting works offline. Queued expenses upload when connectivity returns.
6. The finance CSV export includes a link to each receipt image.

## Non-functional
- Extraction result within 5 seconds for 95% of receipts.
- Works on iOS 16+ and Android 12+.

## Out of scope
- Mileage claims.
- Corporate card reconciliation.

## Open points
- Which OCR provider? (Not decided.)
- Should multi-page receipts (hotel folios) be supported?
