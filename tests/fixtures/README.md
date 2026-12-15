# Test fixtures

- `calendar/`: NYSE dates typed from the NYSE notices (TC-070 to TC-077).
- `alpaca/`, `tiingo/`: vendor responses written by hand from the vendor API documents. They
  have the documented field names and shapes. They have no keys and no personal data.
  Task T008 (owner) records real responses once. When a real response differs in shape,
  replace the file and keep the values that the tests expect.

## membership/

Hand-written change lists in the parser formats of `adapters/membership_change_list.py`
(`sp500_changes`: dates like "September 21, 2020"; `ndx_changes`: dates like "09/21/2020"), a
small iShares-style holdings CSV, and `expected_members.json`, typed by hand from the change
dates (TC-118, TC-173). The filler tickers (F001…, N001…) keep the member counts inside the
ranges of research R6. Replace with the real files when task T008 records them (decisions Q40).
