# User guide

Windows Space Analyzer finds what fills your drives and helps you remove what you
do not need. Nothing is deleted until you confirm it, and files you select go to
the Recycle Bin by default.

![Overview page](../assets/overview.png)

## Getting started

Run `run_app.bat`, or `python main.py` from an activated environment. The window
opens on **Overview** with your drives listed.

The first thing to do is click **Scan all drives**. A full scan of a large drive
takes a few minutes; the status line shows the folder it is reading and you can
cancel at any time. Cancelling keeps the partial figures and labels them as
partial.

The bottom-left badge tells you whether the app is running as a standard user or
as an administrator. Administrator rights unlock a few extra cleanup items; the
app never asks for them on its own. If you want them, use **Restart as
administrator** in the bottom-right corner.

## The seven pages

### Overview — what is using the space

![Overview](../assets/overview.png)

Shows every fixed drive with a utilisation gauge, five readings, and a breakdown
of the drive into read files, unread system areas, and free space.

The five readings:

| Reading | Meaning |
|---|---|
| **Capacity** | The size of the drive |
| **Used** | Bytes in use, and what percentage of the drive that is |
| **Free** | Bytes available to write |
| **Scanned** | Bytes the scan could actually read, and how many files that was |
| **Not read** | System areas or files the scan was refused access to |

*Not read* is not a failure of the app — Windows protects some locations from any
program. It is shown separately so the numbers always add up honestly.

Below that, the **Folders** panel has two views:

- **Tree** lists folders largest first. Expand a folder to see its scanned
  subfolders, or select a real folder and use **Open** to show it in Explorer.
- **Treemap** gives larger folders more area. Hover over a tile for its full name,
  size, and path. Select a real folder and use the **Enter** button or double-click
  it to browse its contents. Pressing the Enter key also browses the selected
  folder. **Up** or Backspace returns to the parent folder.
  **Open** shows the selected real folder in Explorer.

The treemap uses the scan already in memory. It shows scanned bytes only; unread
system areas and free space remain in the drive breakdown above. A cancelled scan
produces a partial map, just as it produces partial readings.

The scanner keeps a bounded amount of folder detail. A tile such as **N smaller
folders** groups folders omitted from the detailed list. **Direct and deeper
content** groups files directly in the current folder together with content below
the scan's depth limit. These aggregate tiles have no path, so **Open** and
**Enter** are disabled for them. Use **Tree** for the detailed list of folders
retained by the scan, including folders too small to label on the map.

### Suggestions — what can be cleaned up

![Suggestions](../assets/suggestions.png)

Click **Analyze** to measure every cleanup candidate on this PC. Items are
grouped by category, and each row shows its size, its risk level, and what
happens if you remove it.

Four readings summarise the list:

| Reading | Meaning |
|---|---|
| **Found** | Total size of every candidate found |
| **Selected** | Total size of what you have ticked |
| **Safe** | How many items are automatically regenerated |
| **Locked** | How many items need administrator rights |

Items whose risk is `SAFE` are ticked for you. Everything else waits for you to
tick it. Items needing administrator rights can never be ticked by a standard
user.

When you are ready, click **Clean selected**. A dialog lists exactly what will be
removed, its total size, and any warnings. Nothing happens until you accept.

> **Space is not freed until the Recycle Bin is emptied.** Files go to the bin,
> not to oblivion, so you can restore a mistake. The app offers to empty the bin
> once the cleanup is done.

### Large files — the biggest files on a drive

![Large files](../assets/large-files.png)

Every file above the size filter, largest first. Use the filter box to narrow by
part of a name or folder. Click a column heading to sort.

Select one or more rows and use **Move to Recycle Bin**, or **Open location** to
show the file in Explorer. Double-clicking a row opens its folder.

Windows may refuse a move when a file or a related file is in use. Close the
program using it and retry. The result dialog identifies failed or partial moves,
and a file that could not be moved stays in its original location.

Files inside `AppData` carry a warning: some applications keep their data there,
and removing it can reset that application.

### Duplicates — identical files

![Duplicates](../assets/duplicates.png)

Click **Find duplicates** to hash the files on a drive. Files with identical
content are grouped together. Each group shows how many copies exist, the size of
each, and how much you would free by keeping one.

**A group can never lose every copy.** The app refuses to tick the last unticked
copy in a group, and says so if you try. The oldest file in each group is marked
`keep`.

Select the copies you no longer need and use **Move selected to Recycle Bin**.
Use **Keep oldest** to tick everything except the oldest copy in each group, and
**Clear** to untick everything.

A whole-drive duplicate search reads every candidate file, so it can take several
minutes on a large drive.

### Apps — installed software

Lists what is installed, with the size each publisher recorded in the registry.
Both the 32-bit and 64-bit views are read, so a 32-bit app does not go missing on a
64-bit machine.

**The sizes are a lower bound.** Publishers fill in the size themselves, and many
leave it blank. The page says how many apps report no size, and those rows read
"no size" rather than zero, so the total is never quietly wrong.

**Uninstall runs the app's own uninstaller.** This tool does not delete an
application's files. It reads the uninstall command the publisher registered,
shows you that exact command in the confirmation, and then launches it. The
uninstaller opens, shows its own prompts, and reports its own errors.

A command is refused if it is not a real program path. These are blocked, with the
reason shown in the status line:

- shells and file-deletion tools — `cmd`, `powershell`, `pwsh`, `cscript`,
  `wscript`, `mshta`, `del`, `erase`, `rd`, `format`, and similar
- a relative name such as `uninst.exe`, which Windows would look up on `PATH`
- a network share such as `\\server\share\x.exe`, which the app cannot vouch for
- an MsiExec command with no product code in it

MsiExec entries are accepted in every spelling installers actually use — `/X`, `/I`
and `/uninstall` — because Windows' own settings page treats them all as "uninstall
this product". The app always calls `msiexec /x {product code}` and drops any other
switches, so nothing in the registry can add arguments to the call.

**Export list** writes the current list to CSV or JSON.

### Watch — folders, budgets and what changed

Two panels on one page, answering one question: *is this folder getting bigger
than I want?*

**Watched folders.** Type or paste a folder path, optionally give it a size
budget, and click **Add folder**. Click **Check now** to measure every watch. A
folder is marked **OVER BUDGET** when its measured size is above the budget,
**nearly full** at 90% or more, **within budget** below that, and **no budget**
when none was set. A budget must be at least 1 MB, because anything smaller would
fire on ordinary churn.

Nothing is measured in the background, and adding a watch measures nothing until
you ask. **Remove** stops watching a folder; the folder and its files are not
touched. Protected system folders, links and junctions cannot be watched.

**What changed.** Every finished scan is recorded, so this panel can compare the
last two scans of the chosen drive and list which folders grew, shrank, appeared or
vanished, biggest change first. If a drive has only been scanned once, the panel
says so rather than showing an empty table.

The history file stores aggregate figures and top-level folder names — not
individual file paths — and is capped at the 60 most recent scans. A cancelled
scan is not recorded, because a partial result would look like folders shrank. The
file is written atomically, so a crash during a save cannot corrupt it; a corrupt
file is treated as empty rather than stopping the app.

### Startup — programs configured for sign-in

Open **Startup** to list supported Windows sign-in entries. The list covers
string values in the current-user and all-users `Run` and `RunOnce` registry
keys, plus regular files directly in the current-user and all-users Startup
folders. On 64-bit Windows, all-users registry entries are read from both the
32-bit and 64-bit views. The current-user registry area is shared between those
views, so it is listed once. `desktop.ini` folder metadata is not shown as a
startup program.
Use the filter box to search by program name, command, or source.

Select a row to inspect its command and source. Click **Disable at sign-in** and
confirm to stop Windows from using that entry at a future sign-in. Select a
disabled row and click **Enable at sign-in** to restore it. Registry values are
preserved under Windows Space Analyzer's disabled-startup registry location;
Startup-folder files are moved into its disabled subfolder and returned to their
original filename when re-enabled. The app does not delete the program or file
that the entry points to.

These changes apply the next time Windows processes startup entries at sign-in.
They do **not** stop a program that is already running; close it yourself if you
want it stopped now. Changing an all-users registry or Startup-folder entry
requires running Windows Space Analyzer as administrator. Current-user entries
can be changed as a standard user.

Startup only covers the registry keys and folder locations listed above. It does
not list or control Windows services, scheduled tasks, or programs started by
other mechanisms. The page toggles sign-in entries; it is not a process manager
or an uninstaller.

### Exporting a report

Two lists can be exported as CSV or JSON:

| What | Where | Format follows |
|---|---|---|
| The file list currently shown | Large files → **Export list** | the extension you choose |
| The installed-app list currently shown | Apps → **Export list** | the extension you choose |

CSV files open directly in a spreadsheet. Two details matter:

- A value beginning with `=`, `+`, `-` or `@` is prefixed with an apostrophe. A file
  named `=cmd|calc` is legal on Windows, and without this guard a spreadsheet would
  run it as a formula when you opened the report. The exported cell still shows
  the real name; it just is not treated as a formula.
- CSV files carry a UTF-8 BOM, because Excel otherwise renders non-ASCII paths as
  mojibake.

JSON files are UTF-8 with no BOM and include a `generated` timestamp. Exports are
written only where you choose, when you ask. Nothing is uploaded.

## The complete cleanup item reference

Sixteen items exist. An item only appears in the list if its target actually
exists on your PC, so you will normally see fewer than sixteen.

**Risk levels:** `SAFE` is regenerated automatically with no meaningful loss.
`LOW` is harmless but may cost time or convenience later. `ADVANCED` is a
system-level change with a real trade-off. `INFO` is awareness only — no action is
offered.

### Temporary files

| Item | Risk | Pre-ticked | Admin | Comes back |
|---|---|---|---|---|
| Your temporary files | `SAFE` | Yes | No | Yes, new ones are created as needed |
| Windows temporary files | `SAFE` | No | **Yes** | Yes, new ones are created as needed |

*Your temporary files* is the folder your apps write scratch data into. Removing
it while an app is running could lose unsaved work that exists only in a temp
file, so close what you are working on first.

*Windows temporary files* holds leftovers from Windows setup and installers. A
program that is installing right now may need to be run again.

### Caches

| Item | Risk | Pre-ticked | Admin | Comes back |
|---|---|---|---|---|
| Chrome cache | `SAFE` | Yes | No | Yes, rebuilt automatically |
| Edge cache | `SAFE` | Yes | No | Yes, rebuilt automatically |
| Firefox cache | `SAFE` | Yes | No | Yes, rebuilt automatically |
| Thumbnail and icon cache | `SAFE` | Yes | No | Yes, rebuilt automatically |

Browser caches hold copies of web pages and images so sites load faster. Removing
one means sites are slower the first time you visit them again. Your passwords,
bookmarks, history and saved logins are **not** affected — those live elsewhere.

**Close the browser first.** If it is still running, Windows may let only part of
the cache be removed.

The thumbnail cache holds the small previews Explorer shows for folders and
images. Removing it makes those previews take longer to appear the first time.

### Logs and crash dumps

| Item | Risk | Pre-ticked | Admin | Comes back |
|---|---|---|---|---|
| Your crash dumps and error reports | `LOW` | No | No | Yes, new ones are created as needed |
| System error reports | `LOW` | No | **Yes** | Yes, new ones are created as needed |
| Windows log files | `LOW` | No | **Yes** | Yes, new ones are created as needed |
| Memory dump and minidumps | `LOW` | No | **Yes** | Yes, new ones are created as needed |

These are records of past crashes and Windows events. They are only useful if you
are troubleshooting a problem — if you are, keep them. If you are not, they are
dead weight.

A *memory dump* is what a blue screen writes. It can be as large as your RAM.

### Old Windows files

| Item | Risk | Pre-ticked | Admin | Comes back |
|---|---|---|---|---|
| Windows Update download cache | `SAFE` | No | **Yes** | Yes, Windows Update downloads them again |
| Previous Windows installation | `ADVANCED` | No | **Yes** | **No** |

*Windows Update download cache* holds update packages Windows has already
installed. Removing them means a future update re-downloads data, using more
internet. This item goes to the Recycle Bin, so **the space is not freed until you
empty the bin**. Windows Update is paused for the few seconds the move takes.

*Previous Windows installation* (`Windows.old`) is the old copy of Windows kept so
you can roll back after an upgrade. **Removing it means you can no longer go back.**
Windows deletes it permanently with its own tool — it does not go to the Recycle
Bin. Windows normally removes it by itself about ten days after an upgrade.

### Recycle Bin

| Item | Risk | Pre-ticked | Admin | Comes back |
|---|---|---|---|---|
| Recycle Bin | `LOW` | No | No | **No** |

Empties the bin. **Everything in it is gone for good**, including files you put
there yourself outside this app. This is the only way to actually turn the space
the other items freed into usable free space.

### Hibernation and restore points

| Item | Risk | Pre-ticked | Admin | Comes back |
|---|---|---|---|---|
| Hibernation file (`hiberfil.sys`) | `ADVANCED` | No | **Yes** | Yes, when hibernation is turned back on |
| System Restore points | `ADVANCED` | No | **Yes** | **No** |

*Hibernation file* is a copy of your RAM that Windows writes when it hibernates,
so it is roughly the size of your memory. Removing it turns hibernation **and Fast
Startup** off. Normal sleep still works. Windows deletes the file itself, so it
does not go to the Recycle Bin. You can turn hibernation back on later with
`powercfg /hibernate on`.

*System Restore points* let you roll Windows back to an earlier state. This action
removes the older ones and **keeps the newest**, so you retain one recovery point.
They are removed permanently. Shadow copies made by backup software on the same
drive may also be removed.

### System files

| Item | Risk | Pre-ticked | Admin | Comes back |
|---|---|---|---|---|
| Page file (`pagefile.sys`) | `INFO` | — | No | Recreated automatically |

Shown for awareness only. Windows uses the page file as extra memory, and it is
managed by Windows. **There is no action offered and nothing to tick.** It is
listed so you can see what is using the space.

## Recovering something you removed

If you used a normal cleanup, the files are in the Recycle Bin. Open it from your
desktop and restore them.

If you emptied the bin, or used one of the permanent actions (hibernation file,
restore points, `Windows.old`, or emptying the bin itself), the change cannot be
undone by this app. That is why each of those is confirmed with a warning first.

## Frequently asked questions

**Why did my free space not increase?**
Because the files went to the Recycle Bin. Empty it — the Suggestions page offers
to do this once a cleanup finishes.

**Is it safe to remove everything marked SAFE?**
Those items are regenerated automatically. The one to be careful with is *Your
temporary files*: close your apps first, because a running program may keep
unsaved work in a temp file.

**Why can I not tick some items?**
They need administrator rights. Use **Restart as administrator**.

**Why is "Not read" so large?**
Windows protects system folders from every program. The scan reports what it
could not read rather than pretending the drive is smaller. Running as
administrator usually reduces this figure.

**Does this work on Windows 7 or 8?**
No. Windows 10 and 11 are supported. The app relies on commands and APIs that are
not all present on older versions.

**Can I use it on a network drive or USB stick?**
Only fixed drives are scanned. Removable and network drives are excluded on
purpose, because cleanup rules assume Windows-managed locations.

**Where does it store my data?**
The app stores scan history and watched folders locally in
`%LOCALAPPDATA%\WindowsSpaceAnalyzer` (`scan-history.json` and `watches.json`).
History contains aggregate scan figures and the largest folders, not the full
file listing; watched folders store the paths and optional budgets you chose.
Startup entries you disable remain in the app-managed registry location or
disabled Startup subfolder until restored. There is no telemetry, network access,
or account.

**Can I get the numbers as a file?**
Yes. Use **Export list** or **Export** on the relevant page to save CSV or JSON
where you choose.
The export contains the rows shown or the selected report data, and the format
follows the extension you choose in the save dialog.

### A file could not be moved to the Recycle Bin

For Windows sharing or lock errors, the report may list applications that
Restart Manager reports as possible users of the file. This is a best-effort clue,
not proof that a listed app caused the failure. Close the relevant app yourself
and retry; the analyzer never closes processes for you.

## Keyboard and mouse

| Action | How |
|---|---|
| Switch page | Click the left rail, or focus it and use the arrow keys |
| Sort a table | Click a column heading |
| Open a file's folder | Double-click the row, or use **Open location** |
| Expand a folder | Click the arrow, or double-click the row |
| Close a dialog | `Esc` cancels |

## If something goes wrong

### The window shows an "unexpected error" dialog

Something failed inside the app. **No files are changed by the step that failed** —
the dialog appears instead of the app continuing in a bad state.

Click *Show Details* and the traceback is there. A full report is written to:

```
%LOCALAPPDATA%\WindowsSpaceAnalyzer\space-analyzer.log
```

Paste that file into a [bug report](https://github.com/akshaytp1571/windows-space-analyzer/issues).
It records the version, whether the app was elevated, and what it was doing.

### The app closes immediately and nothing appears

Check the log file above. If it does not exist, the failure happened before the app
could start — usually a missing or broken install. Re-download the executable, or
run from source to see the error on a console:

```bat
.venv\Scripts\python.exe main.py
```

### Windows says "Windows protected your PC"

The executable is unsigned. Click *More info* → *Run anyway*. If you would rather
not trust a downloaded binary, build it yourself with `build_exe.bat` and compare
the SHA-256 against the one published in the [README](../README.md).

### An item is greyed out and cannot be ticked

It needs administrator rights. Use **Restart as administrator** in the bottom-right
corner. Items that need elevation are never pre-ticked and are refused without it.

### A file could not be moved to the Recycle Bin

The report includes the Windows error. For sharing or lock errors, the app also
asks Windows Restart Manager which applications may be using the file. This is a
best-effort clue, not proof that the listed app caused the failure. Close the
relevant app yourself, then retry; the analyzer never closes processes for you.

### A cleanup freed less space than it said it would

The files went to the Recycle Bin. Empty it — the Suggestions page offers to do
this when a cleanup finishes. *Windows Update download cache* is in the same
position: the space is only freed after the bin is emptied.

### "Some files remain because Windows still has them open"

This can happen with *Previous Windows installation*. Windows keeps handles on part
of `Windows.old` until the next boot, so restart the PC and run the action again to
remove the rest. The report dialog tells you when a restart is required.

### A scan reports a large "Not read" figure

Windows protects system folders from every program. The app reports what it could
not read rather than pretending the drive is smaller. Running as administrator
usually reduces the figure.

### How do I know which version I am running?

The window title shows the version, for example `Windows Space Analyzer 1.2.2`
for this source release. The log file records it too.
