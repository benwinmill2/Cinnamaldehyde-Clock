# Cinnamaldehyde clock reaction: reaction-time surface

> Thanks Joey for being a great Co-project manager. Thanks to the whole team for gathering our data and not asking too many questions. Fishing trip coming soon...

## Files
- `clock_reaction_data.xlsx`: the data (Data sheet) and instructions (Instructions sheet)
- `build_surface.py`: the program
- `template.html`: the page layout the program fills in (keep it next to the script)
- `requirements.txt`: Python packages

## But how do I use it?
1. Install Python 3.9 or newer, then `pip install -r requirements.txt`
2. Add all your data into a sheet that fits the formatting example provided. 
3. Run `python build_surface.py` (or `python build_surface.py my_file.xlsx -o index.html`)

The page opens in your browser. Add `--no-open` to skip that and `--window 30 120` to change the default target window (it can also be changed live in the page).

## The data you need
| Column | Needed | Meaning |
|---|---|---|
| NaOH_mL | yes | mL of 2 M NaOH |
| Acetone_mL | yes | mL of acetone |
| Time_s | yes | reaction time in seconds |
| Series | no | label for a curve or experiment (hover text, and held-out error per series) |
| Cinnamaldehyde_mL | no | rows not equal to 0.5 are skipped |
| Exclude | no | type x to leave a run out |
| Date, Notes | no | ignored |

Put each replicate on its own row. Runs with the same NaOH and acetone volumes are averaged. Rows with bad values are skipped and reported with their spreadsheet row number. CSV files work too. For Google Sheets, use File > Download > Microsoft Excel (.xlsx) or CSV, then run the program on the download.

## What can it do? 
- Measured points, extrapolated region (grey) on or off
- Show only 30 to 120 s (editable): removes everything outside the window, surface and points
- Predict a run: type volumes to get the predicted time, ethanol needed and whether it is near data

## Model and limits
t = e^A x NaOH^(-p) x [1 + (k x (NaOH/3.6)^q / acetone)^m], fitted by robust least squares on ln(time), one point per distinct condition. This captures time falling with NaOH and levelling off at high acetone. If the fit reports a parameter at its limit, or the held-out errors stay large as data grows, the form may need revisiting.

Coloured surface means a measured condition lies within 0.6 mL NaOH and 0.12 mL acetone (`SUPPORT_RADIUS` at the top of the script). Grey is extrapolation: check with a real run.

## Put it online (optional)
Commit `index.html` along with the other files, then in the GitHub repo go to Settings > Pages and publish from the main branch. Rerun the program and commit the new `index.html` after each data update. The page loads Plotly from a CDN, so it needs internet.

The rows supplied are values read by eye from the team graphs; replace them with raw run data when you can.
