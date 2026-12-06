# Synthetic RSSI data

Use this dataset to validate the RSSI processing pipeline.

## File

- `Data 1.xlsx` contains 491 synthetic indoor RSSI observations.

## Workbook columns

| Column | Description |
| --- | --- |
| `Alice` | RSSI received by Alice. |
| `Bob` | RSSI received by Bob. |
| `Eve1-Alice` | RSSI observed by Eve during Alice’s transmission. |
| `Eve1-Bob` | RSSI observed by Eve during Bob’s transmission. |

## Using the data

- The dataset is for software verification. Claims about a physical wireless channel require measurements from that channel.
- Before calculating Pearson correlations, confirm that each row corresponds to the same observation across all four columns.
