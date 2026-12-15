# Britech Job Entry: User Guide

## What this app does

Job Entry turns a customer's purchase order (PO) into ShopKeeper jobs:

1. You upload a scanned or digital PO as a PDF, **or** you enter the PO by hand when there is no usable PDF.
2. For uploads, the app reads the PO and fills in the header fields and each line item.
3. You check the fields, fix anything wrong, and confirm it.
4. You match the PO to an existing ShopKeeper customer, and each line to an existing ShopKeeper part.
5. You create **one ShopKeeper job per PO line** with **Create job and print**. When the job has operations and, if needed, a linked certification, a print box lets you choose traveler, certification, and print preview or print. Traveler and certification print as separate jobs.

The app **never creates customers** in ShopKeeper. If a customer is missing, add it in ShopKeeper first. **New parts** are added on the **Parts** tab.

Open the app in a browser on the warehouse PC, or on a phone on the shop Wi-Fi, at `http://Shipping-Bri:8000`.

**Prepared by:** click **Set initials** in the top-right and enter your initials. This browser keeps them and uses them on every shipper you create until you change them. They are not a password.

---

## 1. Uploading a PO

1. Click **New PO**, then **Upload a PDF**.
2. Drag one or more PDFs into the box, or click the box to choose files. **Each file is a separate PO.**
3. Click **Upload and extract**.

**Tips**

- **Paper POs:** scan them with Genius Scan, Adobe Scan, or Microsoft Lens and save **one PDF per PO**.
- **Several POs at once:** select or drop all the PDFs together. Extraction runs in the background. After more than one uploads, the **Work list** opens so you can review them as they finish.
- **One PO:** after upload, that PO's review page opens.
- If a file fails, the ones that worked are kept. The failed names stay on the upload page so you can retry.
- **Limits:** PDF only, up to **15 MB** and **10 pages** per file.
- **Multi-page POs:** put all pages of the same PO in one PDF. If you upload only page 1 of a multi-page PO, the app warns you that lines may be missing.

A single upload usually takes a few seconds to appear, then 5 to 15 seconds to extract. The review page (or the list, for a batch) updates by itself when extraction is done.

---

## 2. Manual entry

Use this when there is no usable PDF (phone call, email, handwritten note).

1. Click **New PO**, then **Type it in**. A blank form opens. Nothing is saved yet.
2. **Match the ShopKeeper customer** at the top of PO information: type a customer number or company name. Matches that **start with** what you typed appear as you type. Press **Enter** to take the first match, or click the row. That fills customer name, bill-to, and ship-to, then moves to **PO #** (dates default to today).
3. On each **line**, type a part number (and rev if you want). Matching ShopKeeper parts that **start with** that number appear as you type. Press **Enter** to take the first match, or click the row. That fills part number, revision, and description, then moves to qty. Press **Enter** in any other field to keep what you typed and move to the next field. Unit price is stored as US dollars (`$0.00`). Click **Add line** for more — **Save** copies the ShopKeeper customer from the other lines.
4. Click **Save** when you want it on the work list. That also marks it checked so ready lines can **Create job**.
5. **The unit price fills in by itself** once the customer, the part, and the quantity are set (see **Automatic price** below). Optional **Look up a past price** after the customer and part are chosen. It shows contract and matrix prices, then a scrollable list of ShopKeeper jobs and proposals, **newest first**, each with a date. Click a price row, then **Save** again if you want to keep it.
6. Set **Cert** if needed (customer default, then per line or **Certs for all lines**).
7. **Create job and print** on each ready line. If the job has no operations, a warning opens the job page so you can add steps or copy a template. If a certificate is required but the part has none, the warning opens the part editor so you can pick a certification from the dropdown. Print from the job page after you fix it.

The same checks as PDF review apply: quantity above 0, a unit price, a due date, credit hold, and a duplicate ShopKeeper job for the same customer, PO number, and part. You can skip a line and come back. After every job is created, **Create shipper** on the work list works the same as for uploaded POs. If you add a line after that shipper exists, create the extra job, then use **Add to shipper**.

Manual entries show **Typed in** in the Status column. They have no PDF, so there is no Read PDF again.

---

## 3. The Work list tab

This tab lists every PO that has been uploaded or typed in **this app**. Unfinished work is listed first. It is not the list of all jobs in ShopKeeper.

| Column | Meaning |
|---|---|
| **PO #** | The customer's PO number. Click the row to open the PO. |
| **Customer** | The customer name read from the PO. |
| **Entered** | When the PO was uploaded or first saved. |
| **Pages** | Number of pages in the PDF. |
| **Status** | **Reading PDF**: still extracting. **Ready to check**: fields are filled. **Couldn't read**: open it to retry. **Typed in**: entered by hand, no PDF. |
| **Check** | **Needs check**: someone still needs to verify it. **Checked**: marked correct. |
| **Jobs** | **Jobs done**: every line has a ShopKeeper job. **Jobs open**: at least one line doesn't, including skipped lines. The number shows jobs created out of total lines, for example `4/6`. |
| **Shipper** | Empty until every job is created. Then **Create shipper** makes one ShopKeeper shipper for all jobs on that PO and shows the ship number. Click the shipper number to open it. Set **Prepared by** (your initials) in the top-right first; this browser keeps them for later shippers until you change them. If you create another job on that PO later, **Add to shipper** turns blue until that job is on the same shipper. Clicking the button does not open the PO. |
| **Flags** | **Wrong vendor**: the PO is addressed to another company, not Britech, so nothing was extracted. Open it, check the PDF, then **Delete this PO** (or **Re-extract** if the scan was misread). **Duplicate**: this PO number was already entered for the same ShopKeeper customer. **Stuck**: extraction seems stuck. **N warnings**: the number of review warnings. |

**Search and sort:** type a PO number or customer name and press **Enter** (or click **Search**). The default sort is **Needs attention first**. You can also sort by date, PO number, or customer.

The list updates by itself every few seconds while this tab is in front. If you switch away and come back, it refreshes immediately. It does not keep requesting in the background.

---

## 4. The ShopKeeper jobs tab

This tab lists **jobs already in ShopKeeper**. It is not the work list of PDFs uploaded in this app.

1. Open **ShopKeeper jobs**. The newest jobs appear first.
2. Type into the **PO #**, **Job #**, **Part number**, and **Customer** boxes. Filled boxes combine: a PO and a part show only jobs matching both. Results update as you type. Job and PO number wait for 2 characters. **Clear all** empties every box. Hover the **Status** column header for S / I.
3. Click a **PO #** to open a summary of every job on that purchase order for that customer. Click a **Job #** to open that ShopKeeper job. **Job #** and **Ship #** are on the blue bar. **View PO** and **View shipper** sit next to those fields. The part image sits to the right of the job details. If the part has no picture, the placeholder is shown; if a picture is linked but cannot be opened, the saved file path is shown instead. Edit customer, PO, line, date (when the job was entered), part, qty, price, unit, **Certification**, and **Job Notes**, then **Save job details**. **Total** is qty × price for Each, or just the price for Lot. Job notes save to ShopKeeper and print on the traveler. If a shipper already exists, the app asks you to confirm; confirming also updates that shipper’s quantity to match. Print, **Copy instructions** (from the part master), templates, and the operations table are below. Step notes show as plain text; ShopKeeper still stores them as HTML for the traveler.
4. Use **Previous** / **Next** at the bottom of the page to move 300 jobs at a time.

The number in the header is the job count. **Status** is the ShopKeeper ship-line status (`S` shipped, `I` invoiced). Blank means it has not shipped yet. A **Shipper** number opens that shipper. Jobs without a PO number are grouped together for that customer as **(no PO number)**. Each list tab remembers its search when you leave and come back; click the tab you are already on to clear it. **Copy PO summary** on Review, on a saved manual entry, and on the PO summary opens a dropdown: tick the lines you want (all are ticked to start; **All lines** ticks or clears them all), choose whether to include your header, then click **Copy**. It copies a line table for Outlook. Set the header in **Settings → Advanced settings → PO summary header**. That's your usual email wording, where `{po}` becomes the PO number and `{customer}` the customer. The header is kept in this browser on this computer.

---

## 5. The Shippers tab

This tab lists **shippers already in ShopKeeper**. It is not the work list, and it does not create shippers. Create and add jobs to a shipper from the **Work list** after the PO’s jobs exist.

1. Open **Shippers**. The newest shipper numbers appear first.
2. Type into the **Shipper #**, **PO #**, **Job #**, and **Customer** boxes. Filled boxes combine. Results update as you type.
3. Click a **Shipper #** to see the jobs on that shipper. Click a **PO #** on the list or on the shipper page to open that purchase order. **Prepared by** is the initials stored on the shipper in ShopKeeper (`Jsm_ShipBy`). Click a **Job #** to open the job. If a shipper is **invoiced** (`I`), a warning says it cannot be unlinked or deleted here.
4. Use **Previous** / **Next** to move 300 shippers at a time.

**Status:** `S` = shipped, `I` = invoiced.

---

## 6. The Parts tab

This tab is the ShopKeeper **part master**. Search existing parts, open one to edit it, or create a new Production part.

1. Open **Parts**. The newest parts appear first.
2. Type into the **Part number**, **Customer**, and **Description** boxes. Filled boxes combine. Results update as you type.
3. Click a **Part #** to open the part editor. Edit part number, rev (blank saves as `-`), **material**, customer code, and description, then **Save part details**. Below that: **operations** (copied onto new jobs), **traveler picture** (link a file already on the PartPhotos share; the app does not copy it), **certification** link, **quality hold**, and the **price matrix**.

**Price matrix:** each row is a quantity break with its price per piece. An order uses the row with the smallest quantity at or above the order quantity, or the top row when the order is bigger than every row (rows 1, 5, 10: qty 2–5 uses the 5 price, qty 6+ the 10 price). Fill in the bottom row (qty, price, expiry, optional note) and click **Add price**, or press **Enter** to move Qty → Price → Expires → Note; **Enter** on Note saves the row once qty, price and expiry are filled (it goes back to the first empty one if not) and puts you back on Qty for the next price. Editing a row works the same way; **Edit** and **Delete** change a row. The entered date is set to today. The expiry date starts at today plus the number of days set in **Settings → Advanced settings** (365 unless changed); clear it for no expiry. A quantity can have only one current price, so to change it edit that row (or let it expire and add a new one). Expired rows stay in gray as history and are skipped by price lookup. Changes save straight to ShopKeeper.

**Price lookup** under the matrix shows contract, matrix, past-job, and proposal prices for this part. It starts with the part's customer; pick another customer to see what they were charged, and enter a quantity to see the matrix price that applies to it.
**Material** is required. Pick it from the list (choose **Unknown** if you are not sure); the list is set in **Settings → Advanced settings**. It saves to the ShopKeeper part and prints in large bold type next to **Rev** on the traveler. An older part whose material is not on the list shows it as "(not on the list)" and can keep it until you pick a listed one. The material also shows in the Parts list and in part matching on a PO.
4. Click **New part** to create a part. Part number, material, and customer code are required. Rev defaults to `-`. Description defaults to the part number if you leave it blank. After create, the editor opens so you can add operations, a picture, and a cert.
5. Use **Previous** / **Next** to move 300 parts at a time.

A part number plus revision can only exist once as a Production part. If that pair already exists, the app refuses to create or rename onto it.

---

## 7. The Customers tab

This tab lists ShopKeeper customers. Open one to view or change it, or add a new customer.

1. Open **Customers**. Customers are listed by code. Type in **Code or name** to search; it matches anywhere in the code or name. Inactive customers are hidden until you tick **Show inactive**. The **Status** column shows **Inactive** and **Credit hold**.
2. Click a code (or use ↑ ↓ and **Enter**) to open the customer.
   - **From ShopKeeper:** the **code** (can't be changed), **Active** and **Credit hold** badges, and **Payment terms** are view only.
   - **Editable:** **name**, **address** (street, suite, city, state, ZIP, country) and **Certificate of conformance by default**. Click **Save to ShopKeeper**. If someone changed the customer in ShopKeeper since you opened it, the app says so instead of overwriting their change: reload and try again.
   - **Cert by default** is used when a PO is matched to this customer. Jobs and lines that already exist keep their setting.
   - **Contacts** (name, title, email, phone, notes, primary) are kept in this app only, not in ShopKeeper. **Add contact**, **Edit** and **Delete** save straight away. Marking a contact **Primary** takes it off the previous one.
   - **Ship-to addresses** appear, view only, for the few customers that have separate ship-to records in ShopKeeper.
3. Click **New customer** to add one. Code, name, street, city, state, ZIP and payment terms are required (pick terms from the list or type them). The code can't be changed afterwards and must not already exist. The customer is saved in ShopKeeper as Bill To / Ship To (**Both**), **active**, sales tax and other charge **N/A**, new job taxable code **non**, with credit hold and the other yes/no settings off. Anything else can be filled in later in ShopKeeper.

---

## 8. Reviewing a PO

The review page shows the **original PDF** on the left and a **PO header** plus a **Lines** grid on the right, so you can compare them side by side. On a phone, use **View PDF** and **PO header** at the top; the lines stay on the page.

### The PDF viewer

- Use the arrows to change pages, or click a page thumbnail.
- Use **zoom out / zoom in** to change the size, and the circular arrow to reset it.
- The arrow-out-of-box icon opens the original PDF in a new browser tab.

### Warnings

If a shipper already exists for this PO, a green **Shipper created** box appears above the warnings and shows the ShopKeeper shipper number.

### Shipper button (bottom bar)

The shipper button sits in the bar at the bottom of the screen, next to **Save** and **PO is correct** (next to **Save** on a typed-in PO). Once every line has a job, it works like the Work list's button, then prints the packing list:

- **Create shipper and print** makes one ShopKeeper shipper for all jobs on the PO (it asks for your **Prepared by** initials if they are not set), then opens the print box.
- **Add to shipper N and print** appears when a job was created after the shipper. It adds that job to the same shipper and opens the print box.
- **Print shipper N** reprints when every job is already on the shipper.

When the server prints directly, every print box (traveler/cert and packing list) has a **Printer** list. It starts on **Default** (the shop printer set up for that document); pick another printer for just this print. Travelers still print front and back and everything else one side.

For a customer whose ShopKeeper payment terms are **C.O.D.**, every copy of the packing list also prints **C.O.D. Must Receive Check** in large bold type next to the ship-to address, the same as ShopKeeper's own packing list.

The print box lets you choose **Customer Copy**, **Shipping Dept Copy**, and **Office Copy** (each prints the full packing list with that label at the bottom; Customer and Shipping Dept are ticked to start, and this browser remembers what you pick), and **Print preview** or **Print**. After a real print, ShopKeeper marks the shipper printed. If printing fails, the shipper is still created; print it again with this button or **Print packing list** on the Shipper page. The button is greyed out until every line has a job (skipped lines count as not done).

A yellow **Review warnings** box lists anything the app is unsure about. Examples are missing pages, handwriting it couldn't read, a missing quantity, or notes from the extraction such as "no unit price shown on this PO". Read these warnings before confirming.

### PO header

The header fields sit in a compact form: PO number, customer, dates, buyer, addresses and notes. The ShopKeeper customer shows as **Customer: CODE ✓ Matched** with **Change** if you need a different customer. The header stays on screen and stays editable after you confirm the PO.

### The Lines grid

Every PO line is one row. Every cell is editable, including lines that already have a ShopKeeper job. Confirming the PO does not change the layout; it only turns on job creation.

| Column | What it is |
|---|---|
| Chevron | Opens or closes that line's details, directly under the row |
| Ln, part #, rev, description, qty, unit, price, due | PO data |
| SK part | Matched ShopKeeper part, or **Not matched** |
| Cert | Certificate of conformance for the line |
| Job # | ShopKeeper job number once created |
| SK status | ShopKeeper ship-line status: **S** shipped, **I** invoiced, blank not shipped |
| Status | Needs part, Part matched, Possible dup., Ready, Created, Credit hold, Skipped, Failed, Not saved yet |

Click a cell to type. The highlighted row (accent bar) is the line you are on. Opening details is separate: click the chevron or press **Enter**. Only one line's details are open at a time.

**Add line** adds a line the app missed. Open a line's details and **Delete line** to drop one the app invented or that does not belong on this PO. Lines with a ShopKeeper job stay; delete the job first if you need that. **Save** copies the ShopKeeper customer (and cert default) from the other lines. You still need **PO is correct**, then match the part, then **Create job and print**.

**How the app fills in line items**

| Field | Rule |
|---|---|
| **Qty** | The quantity exactly as stated on the PO, including lot lines (sometimes 1, sometimes the real piece count). **0 means the PO didn't state a quantity**: check the PO and enter the right number. A job can't be created with 0. |
| **Unit** | **Each** or **Lot** only. Lot is used when the line is priced as a lot charge. This is the unit ShopKeeper uses to apply the price. |
| **Unit price** | The price as stated on the PO, shown as US dollars (`$12.50`). Leave the field to format what you typed. For lot-priced lines this is the lot charge; it is never divided by the quantity. Blank means the PO showed no price: enter it before creating the job (or pick the part and it fills in; see **Automatic price** below). If you pick a past price, it shows in the theme color with "Changed from $X on the PO." |

**Automatic price.** When you pick a line's ShopKeeper part, or change its quantity afterwards, an **empty** unit price fills in by itself:

1. **Price matrix first**, by quantity: the part's unexpired row with the smallest quantity at or above the line's quantity, or the top row if the quantity is above them all. With rows 1, 5, and 10: qty 1 uses the 1 price, qty 2–5 the 5 price, qty 6 and up the 10 price.
2. **Otherwise the last price used**: the price on this customer's most recent ShopKeeper job for the same part number, whatever its rev.

Expired matrix rows are never used. If the whole matrix has expired, the note says so, for example "last job price (job 116870, 06/12/26) — the price matrix expired 10/03/26". If the break that should apply has expired and a larger break's price was used instead, the note names the expired break.

**Price lookup** shows job and proposal prices for **every revision** of the part number, with a **Rev** column. The price matrix shown is the line's rev, or the newest rev if the line's rev isn't in ShopKeeper. Expired matrix rows are listed greyed out as **Expired** with their date, after the current rows; you can't pick them. Tick **All customers** next to the button to see job prices for the part from every customer: a **Customer** column appears and this customer's own rows have a light blue tint. Contract and proposal prices still show only for the chosen customer. With **All customers** ticked you can look up prices with just a part, for example in the part editor with no customer chosen. Automatic prices always use only this customer's jobs.

**Price check.** When a line has a unit price, a matched part and a quantity, the line shows an amber note if its price differs from the current price-matrix break, for example "PO price $9.50 differs from the price matrix $8.50 (qty break 10)". If every row of the part's price matrix has expired, the line says so instead, for example "Price matrix expired 10/03/26 — no current matrix price to compare with", even before a price is entered. Both are only warnings; you can still create the job.

A green note shows where the price came from. It never replaces a price from the PO or one you typed; if it filled the price and you then change the quantity, it updates its own price. Contract prices and proposals are not used for this (they still show in **Price lookup**). Save to keep the price.
| **Due** | Always **today's date** (the day the PO was extracted), whatever date the PO shows. Change it here if a line needs a different date. |

**Expedite fees** become their own line (and their own job) with the part number **EXPEDITE**. If the PO shows the fee amount it's filled in; otherwise enter the amount you've calculated. When matching the part in ShopKeeper, search for the expedite part by name if **EXPEDITE** doesn't find it.

### Line details

Details open under the line, inside the grid. They include the part matcher (or the matched part with **Change**), credit-hold and duplicate checks, line notes, **Price lookup**, and **Create job and print** when the line is ready. If the line already has a job, details show a mini job page: job fields (the same values as the grid row), a read-only **Total** after unit price (qty × price for Each, or the price for Lot), operations, picture, **Save to ShopKeeper**, **Print**, and **Delete job**. **Copy PO summary** at the top opens a dropdown where you tick the lines to include and whether to add your saved header. **Copy** then copies a table of Line, Part, Rev, Qty, Unit (Each or Lot), Unit price, and Ext for pasting into Outlook. If the browser blocks the copy, the dropdown says so; try again.

### Keyboard

| Key | What it does |
|---|---|
| **↑ / ↓** | Move to the same column on the previous or next line. Highlights that line; does not open or close details. |
| **← / →** | Move the cursor in the cell. At the start or end of the value, jump to the previous or next field on the row. |
| **Enter** | Open or close that line's details. |
| **Esc** | Close the open details. |
| **Ctrl+S** (⌘S on Mac) | Save. |
| **Ctrl+Enter** (⌘Enter on Mac) | PO is correct. |

In the PO header form, **Enter** still moves to the next field.

### The action bar (pinned to the bottom of the screen)

| Button | What it does |
|---|---|
| **Re-extract** | Reads the original PDF again. Replaces the current extracted values, including your edits, and sets the PO back to Needs check. |
| **Delete this PO** | Deletes this purchase order and its original PDF. |
| **Save** | Saves everything at once. The label shows what is pending, for example **Save (PO)**, **Save (job 116870)**, or **Save (PO + job 116870)**. Saving a created job also updates ShopKeeper. If a shipper already exists, you will be asked to confirm. |
| **PO is correct** | Marks the PO as checked so you can create jobs. After that it reads **✓ PO is correct**. Clicking it again does nothing. |

If you edit a line that does **not** have a job, an amber note asks you to click **PO is correct** again after you save. Editing a line that already has a job does not unconfirm the PO; those edits go to the job when you save.

---

## 9. Creating ShopKeeper jobs

Jobs can only be created after you click **PO is correct**. The grid looks the same before and after. If several lines are ready, **Create all ready jobs (N)** in the Lines header creates them one after another (still one ShopKeeper job per line). Hovering that button highlights the ready rows.

### Step 1: Match the customer

The app searches ShopKeeper for the customer name on the PO and suggests a match. It ignores differences such as "Inc.", "LLC" or "Technologies" versus "Tech".

- **Green box:** a likely match was found. Check that it's the right customer and click the row.
- **List of possible matches:** several customers look similar. Click the right row (or press **Enter** in the search box to take the first one).
- **No match:** type the customer number or company name into the search box. Matches that **start with** what you typed appear as you type. Press **Enter** for the first match, or click the row.

Leave **Apply to every line** ticked, which is the normal case, so the customer is stored on all lines at once.

The app remembers your choice. The next time a PO arrives with the same customer name, it matches that customer automatically.

Once the customer is picked, the app also checks whether the same PO number was already entered for that customer. If so, a **Duplicate** warning appears at the top of the page and on the work list.

> Inactive customers can't be used. If a customer is on **credit hold**, you'll be asked to acknowledge that before the job can be created.

### Step 2: Match the part for each line

Open the line (chevron or **Enter**). The ShopKeeper part search is already filled from the extracted part number and revision.

1. Correct the search if ShopKeeper uses a different part number. Matches that **start with** what you typed appear as you type. The search uses the part number only: **every revision** shows (newest first), even if the PO's rev isn't in ShopKeeper. The **Rev** box is the rev a new part gets if you click **Create new part**.
2. Press **Enter** for the first match, or click the correct part row. That fills **Part #**, **Rev**, and **Description** on the line. You can still edit those fields.
3. If nothing matches, **Create new part** opens the part editor. When you come back, that line reopens and searches again.

When the customer and part are both set, and any warnings have been acknowledged, the line's status changes to **Ready**.

### Step 3: Create the job

Click **Create job and print** in the open line's details when the status is **Ready**. The ShopKeeper job number then appears in the **Job #** column and the status changes to **Created**.

Jobs are created **one line at a time**, so check each line before you click. A job needs a quantity above 0, a unit price, and a due date.

When you pick the customer, each line’s **Cert** box follows that customer’s ShopKeeper default. Use **Certs for all lines** if the whole PO needs certificates, or change one line if it is different. That flag is written to ShopKeeper when the job is created.

### Line statuses

| Status | Meaning |
|---|---|
| **Needs part** | No ShopKeeper part is matched yet. |
| **Part matched** | The part is set; the line is not ready yet. |
| **Possible dup.** | ShopKeeper already has a job for this customer, PO, and part. |
| **Ready** | Everything is set. You can click **Create job and print**. |
| **Created** | The job exists in ShopKeeper, and the job number is shown. |
| **Credit hold** | The customer is on credit hold; acknowledge it before creating the job. |
| **Failed** | ShopKeeper rejected the job. The reason is shown in red. Fix the problem and try again. |
| **Skipped** | You chose to skip this line for now. |
| **Not saved yet** | A new line that has not been saved. |

### Checks you may be asked to acknowledge

- **Credit hold:** the customer is on credit hold in ShopKeeper. Click **Acknowledge credit hold** if the job should go ahead anyway.
- **Duplicate job:** ShopKeeper already has a job for this customer, PO number, and part. Choose one of:
  - **Create anyway**, if this really is a new order;
  - **Skip this line**, if the job already exists.

  Jobs made from other lines of the **same PO** don't count, so a PO that lists the same part on several lines creates every line without asking. If the duplicate is only found when you click **Create job and print** (or during **Create all ready jobs**), a popup asks the same question right away. In **Create all ready jobs** you can also **Stop creating**; any other error on a line asks whether to continue with the next line. When it finishes, a message lists the jobs it created and the lines it skipped or could not create, and the page is already up to date.

---

## 10. Skipping a line and coming back to it

Sometimes a line can't be entered yet. For example, the part isn't in ShopKeeper's part master yet, or the pricing needs to be sorted out with the customer.

- **To skip:** open the line and click **Skip line**. The app never skips a line on its own; only you can.
- A PO with a skipped line stays **Jobs open** on the work list, so it isn't forgotten.
- **To come back:** open the PO, open the skipped line (skipped lines open automatically) and click **Un-skip line**. Fix whatever was blocking it, match the part, and click **Create job**.

---

## 11. Fixing mistakes

| Situation | What to do |
|---|---|
| A field was read wrong | Edit it on the review page, then **PO is correct** again. |
| Many fields are wrong, or the wrong PDF was used | **Re-extract**, or **Delete this PO** and upload it again. |
| Extraction failed or shows **Stuck** | Open the PO and click **Re-extract**. |
| "The original PDF file is missing from storage" | The PDF file was moved or deleted from the PDF folder. Tell whoever manages the warehouse PC; it can be restored from the DiskStation copy. |
| A job was created with the wrong details | Open the job and **Save job details** (price, qty, date, notes, cert, part, customer, PO). Job number and shipper number cannot be changed here. If a shipper already exists, confirm the warning; the shipper quantity is updated too. Office only: **Delete ShopKeeper job** removes the job in ShopKeeper, with its operations and schedule entries, and clears it here so you can create again. Time cards, clock entries, QC logs, kits, purchase-order lines and serial numbers are kept as history. If the job is on a shipper you're asked whether to remove it from the shipper and delete it; the shipper itself stays in ShopKeeper with its other jobs, even if it ends up empty. **Clear job from this app** only drops this app’s job number; use it when the job is already gone from ShopKeeper. On the Review page, **Delete job** does the same when the job was already deleted in ShopKeeper: it clears the line so you can create the job again. |
| A page was missed and you need another line | **Add line**, enter qty/price, **Save**, **PO is correct**, **Use** the part, then **Create job**. The ShopKeeper customer is copied from the other lines. If a shipper already exists, click **Add to shipper** on the work list after the new job is created. |
| An extra line was extracted | Open that line's details, **Delete line**, then **Save**. You cannot delete a line after its ShopKeeper job exists. |
| Customer or part isn't found | Open the **Parts** tab to add the part, then search again. Customers still need to be added in ShopKeeper. |

> **Be careful with Re-extract and Delete.** Re-extract replaces the line items, and Delete removes the PO and its history. Neither changes jobs already in ShopKeeper, but this app will lose track of which jobs it created for that PO.

---

## 12. Settings

The gear next to **+ New PO** opens **Settings**. It is not a tab.

**Color theme** sets the color of the app header, buttons and section headers. Section headers use a softer shade, and text switches between black and white for whichever is easier to read. Pick one of the eight swatches. This browser keeps the choice on this computer.

**Advanced settings** (link at the bottom of Settings):

- **Price matrix:** how many days new prices last. The part editor fills in that expiry date when you add a price; you can still change it on each price. This browser keeps the setting on this computer.

- **Part materials:** the choices in the part editor's Material box. Add a material, move it up or down, or **Hide** it. Hiding takes it off the list for new choices; parts that already use it keep it. Adding a hidden material again shows it again.
- **Certification templates:** the wording printed on certificates of conformance (ShopKeeper's certification library). Click a template to edit its description or wording, then **Save template**. Changes save straight into ShopKeeper and apply to every part that uses the template, including certificates ShopKeeper itself prints; the count on the right shows how many parts use it. Line breaks and spacing are kept, but changing the wording replaces ShopKeeper's fonts and colours with plain text. **New template** adds one; link it to parts in the part editor. Template names (IDs) cannot be changed after they are created.

---

## 13. Quick checklist

**PDF POs**

1. Upload the PDF, including all pages.
2. Read the review warnings.
3. Check the header fields and every line against the PDF. Fix any **0** quantities, blank prices, and the **Each / Lot** unit.
4. **PO is correct.**
5. Match the customer (press **Enter** or click the row).
6. For each line: open details, type the part (matches appear as you type), press **Enter** or click the row, then acknowledge any checks, then **Create job and print**. Several ready lines can use **Create all ready jobs**.
7. The work list shows **Jobs done**. Click **Create shipper** on that row for one shipper covering every job on the PO. Any skipped line needs follow-up. If you add a line later and create its job, use **Add to shipper** instead of making a second shipper.

**Manual entry**

1. Open **New PO**, then **Type it in**. A blank form opens (not saved yet).
2. Type a ShopKeeper customer and press **Enter** (or click the row). That fills name and addresses, then moves to the PO #.
3. Type the part and press **Enter** (or click the row) on each line (fills part, rev, description). Press **Enter** through qty and price (price formats as `$0.00`). **Save**.
4. Optional **Look up a past price**, set **Cert**, then **Create job**.
5. **Create shipper** on the work list when every job is created. Use **Add to shipper** if that PO already has a shipper and you created a job afterward.
