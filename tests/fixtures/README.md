# Test fixtures

- `calendar/`: NYSE dates typed from the NYSE notices (TC-070 to TC-077).
- `alpaca/`, `tiingo/`: vendor responses written by hand from the vendor API documents. They
  have the documented field names and shapes. They have no keys and no personal data.
  Task T008 (owner) records real responses once. When a real response differs in shape,
  replace the file and keep the values that the tests expect.
