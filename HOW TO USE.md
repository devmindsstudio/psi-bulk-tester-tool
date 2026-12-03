# PageSpeed Bulk Tester: how to use

Tests a whole list of websites on Google PageSpeed Insights (Mobile + Desktop) and gives you
an Excel sheet, a report card image for every site, and an HTML summary, all in one ZIP.

## Starting the tool
Double-click **`Start PSI Tool.bat`** Your browser opens at http://localhost:8765.
Keep the black window open while you use the tool. Closing it stops the tool.

The first start takes about a minute while it sets itself up. After that it starts in seconds.
It needs Python installed (https://www.python.org/downloads/, tick "Add python.exe to PATH").

## One-time setup: Google API key
1. Go to https://developers.google.com/speed/docs/insights/v5/get-started#APIKey
2. Click **Get a Key**, pick or create a project, and copy the key.
3. In the tool, click **Settings**, paste the key, and click **Save**.

The free quota is about 25,000 tests per day. One website = 2 tests (mobile + desktop).

## Running a test
1. **Choose your sheet**: upload the .xlsx/.csv file, or paste a Google Sheets link.
   - The sheet needs a column of website URLs (for example a header called "Site URL").
   - A Google Sheet must be shared as *Anyone with the link: Viewer*. Otherwise download it
     as .xlsx (File -> Download -> Microsoft Excel) and upload that.
2. **Check the list**: you can edit it before starting. Tick Mobile and/or Desktop.
3. Click **Start testing**. Scores appear live as each site finishes.
   100 websites on both devices take about 20-30 minutes.
4. Click **Download everything (ZIP)** when it's done.

If some sites fail (a slow site, or a site that blocks Google's tester), click **Retry failed**.
Only those sites are tested again.

## What's in the ZIP
| File | What it is |
|---|---|
| `results.xlsx` | **Summary** sheet: every site's scores, colour-coded, with links to the full PSI report and the report card. **Details** sheet: every metric plus the top issues to fix. |
| `report.html` | A summary page to open in a browser or present. Click a column header to sort. |
| `cards/` | One report card image per site per device (scores, Core Web Vitals, site screenshot). |

## Good to know
- Scores can vary by about 5-10 points between runs. That's normal for PageSpeed Insights.
- "Real-user data: not enough traffic" means Google has no real-visitor data for that site.
  The lab scores are still valid.
- All runs are saved in the `runs` folder and listed under **Previous runs** in the tool.
