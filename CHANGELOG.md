# Changelog

All notable changes to CamouFlow are documented here. The version number lives
in `app/version.py`; releases are tagged on GitHub with a ready-to-run Windows
build attached.

## Unreleased

## 0.10.49 - 2027-01-03

A scenario from somebody else asks before it takes your cookies, your address stays yours behind a VPN, downloads are not lost, and a failure no longer closes the program.

- An archive of a profile or a team profile made by somebody else can no longer start a program on your computer. Until now its settings could name any program instead of the browser, so do not restore archives of strangers in earlier versions.
- A scenario from the store, an archive or a colleague asks before it takes cookies, passwords or files of your computer, and shows what it takes.
- A profile without a proxy no longer tells sites your real address through WebRTC when a VPN program has written its proxy into Windows before the profile was opened. Calls in such a profile may work worse.
- A task waits for the files it downloads and keeps them with its results. Before, closing the browser at the end broke a download off, and the task still said Ready.
- An unexpected error no longer closes the program together with the open profiles: it goes on, tells you and writes the error down. When the disk is full, it says so, and you can free some space and press again.
- Files damaged by a power cut no longer keep the program from starting or hide your profiles: it puts them aside, takes the copy made at the last start or exit and tells you. A damaged list of profiles is put together again from what can be read, the copy and the folders of profiles.
- When the program cannot start at all, it says why in plain words: no space on the disk, the antivirus does not let it write, or a damaged installation.
- A second copy of profiles into the same folder no longer spoils the first: extensions of the other profiles stay, and a full USB stick leaves the earlier scenarios and proxies whole.
- A sign-in reaches the team, and stays in the profile, also when the window is closed by its cross right after it. Before, up to 15 seconds could be lost.
- Updates, Glint, Telegram and AI work also when a VPN program writes a SOCKS proxy into Windows. AI on this computer and a modem in the local network are asked directly, and a VPN switched off while CamouFlow is open no longer cuts off the team server.
- Shared lists and variables for all profiles from the settings work in scenarios. Before, a scenario did not see them.
- Camoufox takes the time zone of the profile or of its proxy at every opening, obeys the cores and the user agent from the settings and lets blocking of images and WebRTC be turned off again.
- Scenarios choose from a list with the mouse and the keys, and type dates, numbers and texts of editors key by key. Before, a site could see that a script had done it.
- The check of a team profile no longer stores the address and the place of a person on the server, and the error of a run no longer shows the team a folder with the name of the Windows user.
- Before a scenario is published in the store, CamouFlow shows what of yours everybody would read in it, and does not let passwords, keys and card numbers through.
- The check of a profile opens a window: which address and country sites see, the time zone, the language and what to correct. It no longer scolds Russian proxies east of Moscow and networks where Cloudflare is closed.
- A table starts with one button, as other tasks do, and the list of runs shows which row is which. The history keeps only the number of a row, not what was typed.
- All deleted profiles can be restored with one button.
- Reset defaults on the page Browsers resets everything, and controls that did nothing are gone from it.
- On a small screen the buttons Open in the list of profiles and Check in the list of proxies are no longer pressed flat, and Save and Run in the scenario editor and the buttons of two dialogs are not hidden.

## 0.10.48 - 2027-01-02

Recording and scenarios leave no names on pages, AI is easier to begin with, variables need no code, and a list of accounts or an Excel table goes in as it is. With Glint 1.5.

- **Glint 1.5: test pages no longer see the connected program.** rebrowser finds none of its 24 signs, and deviceandbrowserinfo.com answers as for ordinary Chrome. Hidden tabs in profiles that you open yourself say that they are hidden. Nobody can promise that a site never notices anything.
- **Recording and scenarios leave no names on pages.** Before, a page could read the name of CamouFlow after a recording and the names of the automation driver during a scenario.
- **Windows side by side, and a different text in every window.** One button places the windows of the selected profiles. While windows repeat after you, press Different texts and paste a line for every profile: names, reviews, descriptions.
- **AI is easier to begin with.** Examples put a ready task into the field, and you add the address. It asks for permission in plain words, such as: Type “Ivan” into the field “Name”. The log is readable, and a table is saved for Excel.
- **AI connects to models that refused before**, such as the reasoning models of OpenAI and services with the Responses API. The address may be pasted whole.
- **Settings answer.** Saving start pages, bookmarks and the test of AI said nothing before, even when something was wrong. AI is connected there in one window, and the technical fields are folded. For news in Telegram the program opens your bot itself and waits until you press Start.
- **A list of accounts is imported as you received it.** CamouFlow recognizes the e-mail, the password, the 2FA key, a proxy at the end of the line and cookies by itself: with cookies that still work the profile is signed in at its first opening. Create several profiles needs no name any more.
- **Variables need no memory and no code.** They are a table of names and values, and the editor offers the names in a step. A misspelt or missing one stops the task and is named; an empty text used to be typed instead.
- **Proxies are understood in more forms**, such as login:password:host:port, and lines that were not read are shown with the reason: a key of a VPN, a proxy of Telegram, a missing port. A proxy corrected on the Proxies page is corrected in its profile, too. CamouFlow asks before it takes proxies away.
- **Saved passwords and settings survive a power cut.** A copy of a profile can be saved over an earlier one, and a wrong or broken archive is named in plain words. Of several archives of one profile the newest is restored under its name. CamouFlow keeps a good copy of the settings of the browser and of the key of the passwords, also when a cleaning program deletes them. Such a profile opens at once instead of after half a minute.
- **Sites keep all their data in profiles of a team and in those with long names.** Their folders were too deep for Windows, and some sites hung while loading. The folders move to short ones at the first start, with the sign-ins.
- The demo gives a table that opens in Excel instead of a JSON file, and a deleted demo no longer comes back.
- Errors are told in plain words with advice: there is no table on the page, the price is gone, this is not an address. When a browser closes right at its start, the likely cause and the profile are named. Errors of extensions, of recent runs and of the API port are translated. How long a run took is told in minutes and hours. The log names the profile of a failed task and no longer says that a scenario was not found when only a table was missing.
- New Glint profiles no longer leave failed sign-ins in Windows. Ten in a row could lock the account for ten minutes.
- The window of a Glint profile opens where you left it and as large. Shared bookmarks are there from the first opening.
- The mouse, the keyboard and the wheel of a scenario behave more like a hand.
- One failed connection no longer cuts off all profiles with an encrypted (https) proxy. A proxy that a closed VPN program has left in Windows no longer stops updates.
- In the settings of a profile a city is enough for the time zone, and a word for the language. UTC+3 was accepted there before, and the profile did not open.
- A price that a shop repeats in its header, as DNS does, no longer stops the task. A task takes an Excel file as it is, without saving it as CSV; extra columns do not matter. A deleted variable no longer comes back.
- Countries of proxies are shown and found in Russian, too. A profile from the trash takes its proxy back.
- CamouFlow asks before it opens several profiles without a proxy at once: sites would see one address for all of them. It warns when less than 1 GB is left on the disk, and asks before it deletes a scenario. The window Bulk edit is removed: Tag and Proxy above the list do it properly.

## 0.10.47 - 2027-01-01

Glint 1.4 works with heavy pages almost twice as fast, prices of large shops are read as numbers, an extension cannot take a profile off its proxy, and CamouFlow and Glint install from a file where GitHub does not open.

- **Glint 1.4 works with heavy pages almost twice as fast** and starts sooner. It downloads by itself; existing profiles stay the same computers for sites. New profiles no longer show fonts that you have installed yourself.
- **Extensions greet once.** Glint and CloakBrowser took every extension for a newly installed one at each start of a profile, and MetaMask or an ad blocker opened its welcome page again. Now it opens at the first start only.
- **Glint can be installed from a file.** When GitHub cannot be reached, the program offers, also on the page of profiles, to download the browser elsewhere and choose the file; it is checked as before.
- **One proxy no longer goes to two profiles.** A list with the same proxy written in two ways, or one that a profile already has, gave it out twice, and sites could connect the accounts.
- **CamouFlow itself can be updated from a file, too.** Where GitHub does not open, the program learns about a new version from our site, and you can download the file another way. Only the published file is accepted.
- **Prices of Ozon and Yandex Market are read as numbers.** They part thousands with special narrow spaces, and Watch a price finished without saving anything.
- **A task says when it could not read the number**, for example "Sold out" in place of a price. Before, it said Ready and saved nothing. Scenarios of your own that go on to the next item work as they did.
- **An extension cannot take a profile off its proxy.** A free VPN and the like changed the proxy silently, and sites saw another address. Such extensions no longer load in profiles with a proxy, and the page of extensions says so.
- The page of browsers no longer meets a newcomer with expert fields: they are behind Fine settings, and open at once if you have changed any. The empty page of proxies explains what a proxy is for.
- 39 more messages are translated into Russian: about updates, downloads of browsers and folders of profiles.
- A result opened in Excel or copied has the same words as in the program, in your language: Price and Signed in instead of codes.
- Prices are numbers in Excel, with their currency, so a column can be added up and sorted.
- Messages of the program appear at the top and no longer cover Install and other buttons.
- The empty page of extensions opens the Chrome store, and a profile tells which extension it does not load because of its proxy.
- A walk over sites no longer stays "running" for ever after some of them, such as mail.ru, and the next profiles get their turn.
- Steps after Run scenario are carried out: the end of the called scenario used to close the browser.
- New in the library of scenarios really opens an empty one. The steps of the scenario that was open used to get into it.
- A site that did not open no longer spoils the next ones: a walk over sites goes on with them.
- A scenario no longer leaves the name of the automation driver on the pages it opens. The record of a run keeps pictures, steps and the network, without copies of the pages.

## 0.10.46 - 2026-12-30

One task goes through a whole list of pages, and what the AI has done is saved as an ordinary task.

- **One task for many pages**: press Several addresses and paste them, one in a line. The answers come as one table that tells the page of each. The list can repeat on a schedule, and you are told which page has changed. The whole list goes through one browser window, with a short pause between pages. It works with your recordings and with ready scenarios of the market, on one profile or on several at once.
- **Assignments are given in the program.** An owner, admin or manager presses New assignment, sees the work of the whole team and can cancel it. Before, they were created on the site only.
- **What the AI has done is saved as an ordinary task**: with the page address in a field and the answers in a table. It repeats the steps without AI, on other pages and on many profiles. Before, it opened the scenario editor and asked for variables.
- **Moving from Dolphin**: a table filled in by their template is read with names, proxies and cookies. Cookies that live until the browser is closed are no longer dropped as expired, so more sign-ins survive the move. Files with local storage are named as such.
- The button that runs a task stays in sight on small screens, and an empty field is brought into view and waits for typing.
- The columns of a recorded task have names: a price is recognised, and you can call every column as you like.
- After a recording the page shows only what is needed to save the task.
- The answer of the AI is shown in words first, with everything it found below it.
- After saving a recording its own task is shown. Before, the task chosen earlier stayed open, and Run started that one.
- Every run of a list tells its page, and **Repeat what failed** runs only the pages that did not work; their answers join the same table.
- The common table of a run lists the profiles by name, so Shop 2 goes before Shop 10.
- Cancel works while the page for choosing an element is still loading; before, the browser stayed open.
- Hosted tasks and Team center are gone from the Tasks page together with their pages on the site: nobody used them.

## 0.10.45 - 2026-12-29

Prices and tables are saved from pages with the right mouse button, and AI is connected in one window.

- **A recording takes data from pages.** Press the right mouse button on a price, a text or a table while you record: Save this text, Save the whole table, Wait until this appears.
  The answers of all profiles come as one table. Shift and the right button open the usual menu.
- **The overview shows how to automate your own site without code**: take a ready scenario, show the task with the mouse or describe it in words. It is there until you have a scenario of your own.
- **A profile is created right where you need it**: a task, a recording and a run no longer send you to another page for it.
- "Several profiles" of a task ticks them all when there are up to five. A profile without a proxy says in the list that sites see your own address.
- **Moving from Dolphin, AdsPower or another browser is in the first window** and on the empty page of profiles. Folders and files can be dragged into the window of moving.
- **AI is connected in one window**: choose a provider, press Get a key, choose a model from its list. The program asks a test question before it saves anything, and says in plain words what is wrong.
- [Open checks](checks/README.md): anybody can run them and see whether Glint sends anything past its proxy and whether profiles differ.
- The market of scenarios begins with the most useful ones: saving a table, watching a price, checking sign-ins.
- **An update is found behind a shared VPN, too.** GitHub answers sixty questions an hour from one address, and when others had asked them, the program did not learn of a new version.
  Now it asks the ordinary pages of the release as well; the package is checked by the same checksum.

## 0.10.44 - 2026-12-29

Two profiles cannot be linked by an extension from a file, and new Glint profiles differ more.

- **New Glint profiles differ more**: with a card of the Radeon RX 6000 series there are 12 cards to choose from instead of 7, and there are more pairs of processor and memory.
  Profiles you have keep their computer. In a team everybody needs this version: an earlier one does not know the new pairs and shows sites another computer.
- **Two profiles cannot be linked by an extension from a .zip or a folder.** An extension that puts its files into pages showed them its id, which was the same in all profiles of
  a computer. Now the address of such files is another one in every profile and at every start. For extensions added before, it works after their next update.
- The settings of a Glint profile say that on a modest computer two profiles can show the same processor and memory.

## 0.10.43 - 2026-12-28

Extensions go along to another computer, and what was moved to Glint survives a sudden switch-off.

- Data of sites that was moved to Glint is kept until the browser has written it: a computer switched off within seconds of the first opening could lose it.
- On a computer without a video card the settings of a Glint profile say so, and Choose another computer tells when only the drawing of text could change.
- The first opening after a move to Glint is faster when there are many sites, and the program says that it can take up to half a minute.
- **The local API gets a port of its own on every computer** when it is switched on for the first time. A site can notice an open port, and one port for everybody would name the program.
  Ports in use stay; the port can be changed in Settings.
- **Extensions go along to another computer** with the profiles that use them, and find their data there. They come switched off: look at them and switch them on.
- **An extension from a .zip or a folder keeps its data after an update in CloakBrowser, too.** It was so in Glint only.

## 0.10.42 - 2026-12-27

The check of a proxy tells a data center from a home address.

- A line above the list tells once that profiles of the previous browsers can go to Glint.
- **The check of a proxy tells whose address it is**: a data center, or a home or mobile one. Sites see it, too, and often trust data centers less. No extra request is sent
  through the proxy. AI agents and scripts get it from check_proxy, too.
- **Data of extensions goes along from CloakBrowser to Glint**, for example of a crypto wallet. From Camoufox it cannot, and the program says so before the move. The own choice of
  extensions of a profile is kept where they fit.
- **The window of an update tells what every skipped version brought**, not only the last one, and in Russian, too.
- **An extension added from a .zip or a folder keeps its data after an update.** It got another id with every version, and a crypto wallet, for example, was empty after the update.
  For an extension added earlier the data follows at its next update, in Glint. Extensions from the stores and from .crx files were not affected.

## 0.10.41 - 2026-12-27

Profiles made in Camoufox or CloakBrowser go to Glint with their sign-ins and tabs, and can go back.

- **Move to Glint** for profiles made in Camoufox or CloakBrowser, one or many at once: cookies, what sites keep in localStorage, open tabs, proxy and tasks go along.
  The data of the previous browser is kept, and a profile can go back. Saved passwords and history do not move.
- **Sign-ins are not lost when the first start of Glint is cut off.** If the computer was switched off or too slow at that moment, a profile that had been moved to Glint, or a
  team profile with shared sign-ins, opened empty next time.

## 0.10.40 - 2026-12-27

A Glint profile is the same computer for everybody in a team, and its settings show which one.

- **You can see which computer sites see in a Glint profile**: graphics card, processor, memory and screen, in the profile settings, Fingerprint.
  Choose another computer gives the profile a new one, after a warning about sign-ins.
- **In a team a Glint profile is the same computer for everyone.** Shared sign-ins came to a colleague without the device of the profile, so a site saw the same account
  from another computer. Now the device travels with them, sealed with the team key as well. Everybody in the team needs this version.

## 0.10.39 - 2026-12-27

A hidden Glint looks the same as a visible one, Glint updates itself, and no setting stops profiles from opening.

- **Glint 1.3: a hidden browser cannot be told from a visible one.** The page of a hidden profile was narrower than in its window, and in profiles with their own display
  scale the page was a little narrower than its window, which does not happen in Chrome.
- **Glint updates itself** in the background. Open profiles are not touched: they get the new build at their next opening. It used to need a button on another page.
- **No switch of the Glint settings can stop profiles from opening.** The page Glint privacy worked only with a build from a folder, and with the ordinary Glint any of
  its switches, also Privacy preset, made every new profile refuse to open. The page is shown only with such a build now, and profiles with saved values open again.
- **The Glint settings say what is automatic.** They showed a page of 1366x768, en-US and UTC, although Glint uses the real window and the language and time zone of
  the address. Now such fields are empty with the word Automatic, and an emptied field is automatic again.
- **A page size or the mobile mode of Glint no longer leaves a trace.** In a third of such profiles sites read a pixel ratio of 3.0000001 instead of 3, which no real
  device has.
- **Refusals of the Glint settings are told in plain words**, also in Russian, with an example of the right value. A scale may be written with a comma, a language with a line below.

## 0.10.38 - 2026-12-27

Glint downloads itself in the background when the program opens, and goes on after a break.

- **Glint downloads itself in advance.** The program fetches it in the background right after it opens, so the first profile does not wait for 200 MB. A profile
  opened meanwhile shares the same download. It does not start on a connection paid by the megabyte, and Cancel on the Browser engines page stops it for good.
- A download of Glint goes on where it stopped after the program was closed. Before, it began again and left its part on the disk.

## 0.10.37 - 2026-12-27

New profiles open in Glint, our own browser. The profiles you have stay as they are.

- **New profiles open in Glint.** It is our own browser with the current Chromium inside, and it stands first in every list. Profiles you already have keep their
  browser and fingerprint. A browser you have chosen on the Browser engines page stays chosen, and on a server without a video card new profiles still use Camoufox.
- The local API and agents also create profiles in Glint when no browser is named.
- Glint learns the scale of the screen from the screen itself: after a change of the scale Windows tells programs the old one until the next sign-in.

## 0.10.36 - 2026-12-27

Moving from AdsPower also takes the Excel export, groups and remarks.

- **The Excel export of AdsPower is read as well.** Long cookies do not fit into a cell of Excel: such a profile is named, and the text file helps.
- Groups of AdsPower become tags, and remarks become notes of profiles.

## 0.10.35 - 2026-12-27

Names, sign-ins and proxies of all AdsPower profiles come from one exported file.

- **Move from AdsPower with one file.** Select the profiles there, press Export, choose Text file, and open it in More ways to add, Move from another browser:
  names, cookies and proxies come together. A profile whose proxy cannot be moved is not created without it.
- Moving two thousand profiles does not hold the window any more; it did for up to half a minute.

## 0.10.34 - 2026-12-27

Repeating tasks wait for your internet instead of raising an alarm, and can keep the computer awake.

- **Cookies from AdsPower keep their lifetime.** AdsPower marks every cookie as one for a single session although it has a date, and such sign-ins could end
  when the browser was closed.
- **No false alarms when your own internet is gone.** A repeating task waits for the connection and runs as soon as it is back. Before, a watched site was
  reported as broken.
- **Tasks can keep the computer awake.** Windows usually falls asleep after half an hour, and nothing was checked until the morning. A switch on the Runs page and
  in Settings, off at first.

## 0.10.33 - 2026-12-27

Repeating tasks can run for weeks: profiles stop growing, and a page that hangs does not stop them.

- **Profiles of Glint and CloakBrowser stop growing.** Every start left a statistics file of 4 MB, and a task that repeats every 15 minutes made a profile
  larger by 380 MB a day. Old files are removed when the profile is opened.
- **A page that hangs does not stop a task for ever.** Such a page held the browser, Cancel did not help, and a repeating task never ran again. Now the run ends
  with “The page has stopped responding” and the next one starts in time. A site
  that does not answer at all is given up after two and a half minutes instead of seven.

## 0.10.32 - 2026-12-27

A repeating task shows when it was last checked and what it found, in plain words.

- **A repeating task shows when it was last checked and what it found.** While a price stayed above the limit nothing was shown, and it was not clear whether
  the task works.
- Answers of the ready scenarios are shown in words, such as “Sign in again” instead of OUT, in the program, in notifications and in Telegram. Files keep
  the short ones.

## 0.10.31 - 2026-12-27

A repeating task can be changed without starting it anew.

- **A repeating task can be changed.** A shop has a new page and the price is not found any more: press Change, show the price again and save. The other
  fields are filled already, and the table goes on.
- Descriptions in the scenario market say what you get and which button to press. They named a button that is not there any more.
- The name of a category in the market fits into its button.

## 0.10.30 - 2026-12-27

A changed price or a lost sign-in comes to your phone, and results open in Excel as a real workbook.

- **News in Telegram.** Connect your own bot in Settings, and a changed price, a lost sign-in or a task that stopped working comes to your phone. Messages go
  from your computer to Telegram, not through us. A task that goes on failing is told once.
- **Open in Excel gives a real workbook:** wide columns, a heading that stays in place, time and numbers that can be sorted and summed. The file in the
  outputs folder stays as it was.

## 0.10.29 - 2026-12-27

The first tab says which profile this is and what sites will see. This release also brings everything prepared since 0.10.25.

- **Tables of scenarios have names of columns.** The step Write to file can name them, and the scenarios of the market do. A repeating task that saves a table
  no longer adds its heading again and again.
- **The first tab says which profile this is,** whether a proxy is connected and which address sites will see. It was an empty white page. The page is written
  into the empty tab: there is no request and no entry in the history.

## 0.10.28 - 2026-12-27

Results open as a table in CamouFlow itself.

- **Results open as a table in CamouFlow itself.** Excel is not needed: without it Windows asked what to open the file with, and the demo showed code in
  Notepad. The table is copied to Excel or Google Sheets with one button.

## 0.10.27 - 2026-12-27

The window fits on the screens of ordinary notebooks.

- **The window fits on notebook screens.** On 1366x768, and on Full HD at 125 or 150 percent, its lower part was behind the taskbar. There it opens
  maximized now.
- Buttons of a task do not go beyond the edge of a narrow window.

## 0.10.26 - 2026-12-27

A changed answer of a repeating task stays in the program until you see it.

- **A changed answer of a repeating task is not lost.** When Windows is set not to disturb, it drops the notification without a trace. Now the news stays
  on the page of runs until you open the table, and the button in the taskbar blinks.
- A repeating task says when its last run did not work, and why.

## 0.10.25 - 2026-12-27

Repeating tasks go on after a restart of the computer.

- **CamouFlow can open together with Windows,** minimized, so that repeating tasks go on after a restart. It is off until you turn it on in Settings or
  beside a repeating task.
- Closing the window while tasks repeat offers to minimize it instead.
- Starting CamouFlow when it is already open shows its window. It was an error about the CLI.

## 0.10.24 - 2026-12-27

Tasks repeat by themselves and tell when the answer has changed.

- **Tasks repeat by themselves,** from every 15 minutes to every day, without an account. Choose how often next to Run now. The answers are added
  to one table, which opens from the page of runs. A profile that you have open is left alone. The program has to be open.
- **CamouFlow tells when the answer has changed:** a price went below your limit, a site stopped working, a profile was signed out. Windows shows it
  even when the program is behind other windows.

## 0.10.23 - 2026-12-27

One task on all your profiles, and one table with their answers.

- **A task with fields runs on many profiles at once.** Press Several profiles in Tasks, fill the fields once and run. Before, such a task took one
  profile. Run now starts it at once: it used to wait in a paused queue.
- **One result for all profiles.** After a start on several profiles the page of runs shows how many are ready and opens one table with the answers
  of all of them.
- A new scenario in the market tells which profiles are still signed in.

## 0.10.22 - 2026-12-27

The installer finds profiles that are already there, and honest advice for rented servers.

- **On a computer without a video card, such as a rented server, the program does not advise Glint.** Sites see there that nothing but a program
  draws the page, the same in every profile. CloakBrowser and Camoufox show a usual card.
- The list of profiles says how much memory an open Glint uses in plain words. It was Tree 512 MiB.
- When files of the program are missing, it says to install it again and that profiles stay, not to run a command of Python. The category of a
  published scenario is chosen from a list.
- **The installer finds the profiles you already have.** It offers the folder of the copy that you used from an archive, instead of putting an empty
  program somewhere else.

## 0.10.21 - 2026-12-27

An installer.

- **An installer for Windows.** Started from inside the archive, the program only showed an error about python312.dll. The installer needs no administrator,
  is smaller than the archive and puts a shortcut in the Start menu. Over an older copy, and when the program is removed, profiles stay.
- Scenarios of the market ask for a price or an element on the page, not for a CSS selector.

## 0.10.20 - 2026-12-27

A clearer market and scenario editor, and many profiles with proxies of a group.

- **A scenario from the market opens at once.** After Install the button says Open the task and leads to its fields. Empty categories are not shown.
- **The scenario editor shows all groups of actions.** The last one, with conditions, notes to the log and other scenarios, was cut off. Every
  action says what it does instead of the name of a function.
- **Create several profiles: the group of proxies can be chosen.** Its list was squeezed and stuck out of the window.
- Names of actions, search hints and the number of browsers at once are not cut off, also in a small window.
- Hosted tasks and Team center are shown on the Tasks page only to people with an account.

## 0.10.19 - 2026-12-27

Point at an element instead of writing a selector.

- **Show on the page.** When a task asks for an element, such as a price to watch, press the button and click the element in the browser. The program
  finds out how to find it again. It had to be written as a CSS selector. The click does not reach the site. The same
  button is in the scenario editor, next to the element of a step.
- **The download of Glint goes on after a lost connection.** It began 200 MB again and gave up after three breaks, so on a weak line it
  never ended. It waits up to a minute for the connection and says Reconnecting.
- Installing a scenario from the marketplace, signing out and changing one proxy, group or scenario of a team do not stop the window.
- **A table from a page written into a .csv file is a table,** with columns, and Excel shows it. It was one line of JSON. Results opened from the
  list of runs keep Cyrillic letters in Excel, and text of a site is never run there as a formula.

## 0.10.18 - 2026-12-26

An easier first profile.

- **Glint downloads itself at the first start of a profile,** as the other browsers do. It had to be found and installed on another page.
- The choice of a browser for a new profile says what each one is, and the button on the empty page creates the chosen one. It always made
  a Camoufox profile.
- **A new profile opens its settings at once,** with the name ready to be typed over and the proxy below. It used to appear as profile3 in the
  list, and the settings had to be found.
- Where a task, a recording or the AI assistant needs a profile and there is none, the program says so and offers to create one. There was an
  empty list and a grey button.
- **A run that has made a file has the button Open result.** The file was behind Details and Files, next to a trace and logs.
- The activity log speaks the language of the program. The log files stay in English. The last messages without a Russian text,
  such as the one after an import of profiles, have it now.
- **A recorded task is described in the words of the page:** "Click: Find", "Fill field: Search: lamp". A button was shown as button[id="go"],
  and the name of a list had all its choices in it.
- **Join my team leads into the team.** The window to sign in opens at once, Enter works in it, and after it the profiles of the team are
  shown. The message names the team instead of a code. A wrong password is told in plain words next to
  the button; it was "Login failed: 401: Invalid credentials" in grey at the bottom.
- A busy profile of a team shows the name of the person who has it, without a time that meant nothing. An operator does not see the buttons
  for creating profiles, which never worked for them.
- Notepad with a result does not hold the folder of the program.

## 0.10.17 - 2026-12-26

Help when a proxy does not work.

- **When a proxy does not work, the program helps.** Instead of a message that disappears a window tells the reason and offers a free proxy
  from the same group, another try or the settings of the profile.
- **AI agents can check and replace proxies.** An agent finds out whether the proxy of a profile works and why not, and gives it another one
  or a free one from a group. It cannot leave a profile without a proxy.
- Giving a profile another proxy from a group could give back the same one, even when it did not work. Working ones come first now.

## 0.10.16 - 2026-12-26

Teams: nothing is lost and nothing waits.

- **Proxies of a team are checked from your computer, with the login.** The server only knocked at the port, and a proxy with a wrong password
  or without payment was marked as working. The whole team sees the result, the country and the reason of a failure.
- Adding many proxies to a team does not stop the window, skips the ones the team already has and checks the new ones.
- Importing profiles into a team and changing many of its proxies at once do not stop the window either.
- **Editing a scenario of a team does not wait for the server.** A run started right after a change uses the changed scenario; it took the one
  from before. Without a connection the change is kept and sent later.
- **Two people can edit one scenario without losing anything.** The last one to save silently replaced the work of the other. Now the second
  version is saved as a copy, and the program says who changed the scenario.

## 0.10.15 - 2026-12-26

Proxies work however their seller writes them.

- **Proxies written as https:// work.** The program refused all of them. An ordinary HTTP proxy that its seller calls HTTPS is recognized, and
  a proxy with an encrypted connection works in all three browsers.
- **The type of a proxy is recognized.** Lists without a type were taken for SOCKS5, and an HTTP proxy looked as if it did not answer.
- The check of a proxy in a profile says why it failed: a wrong password, an unknown address, no payment.
- Scenarios and agents open sites without HTTPS in Glint. Chrome 159 asks a person about them first, and a scenario could not answer.
- A recording on a site without HTTPS waits for your answer to this question. It stopped with an error.

## 0.10.14 - 2026-12-26

Browsers speak the language of their profile.

- **Camoufox speaks the language of its profile.** Behind a German proxy the browser told sites that it is German but answered in English.
  The menus of the browser are in this language, too. The first start of a profile takes a few seconds longer, once.
- A Camoufox that needed a second try to start could be taken for a closed one, and the profile was put away while it was opening.
- New CloakBrowser profiles tell sites their languages exactly as Chrome does. Existing profiles do not change.

## 0.10.13 - 2026-12-26

Camoufox without foreign fonts, and faster with hundreds of profiles.

- **Camoufox no longer shows sites the fonts of macOS and Linux on Windows.** The browser brings them along, and a page found about 260 fonts
  that an ordinary Firefox does not have. Profiles start faster, too. Existing profiles keep their sign-ins; their canvas text changes once.
- **Camoufox shows the real voices of the computer.** Every profile had a list of about fifty invented ones, and none of them could speak.
  A profile in another language, behind a German proxy for example, shows the usual voices of a German Windows and not those of your computer.
- New Glint profiles without a proxy use the language of the computer instead of English. With a proxy the language still follows its
  country, and existing profiles do not change.
- Profiles with numbers are listed as people count: Shop 2 comes before Shop 10.
- Deleting hundreds of profiles no longer stops the window: with 300 of a thousand it stood still for six seconds.
- The list of profiles is refreshed faster when there are many: settings are read from the disk only after they have changed.

## 0.10.12 - 2026-12-26

Fewer ways for sites to link your profiles, errors in plain words, and no freeze with many profiles.

- **Opening a profile no longer freezes the window when there are many.** With a thousand profiles it took six seconds since 0.10.8.
- **The question about a shared IP covers profiles without a proxy.** They all show sites the address of your computer, the most common way
  to get accounts linked. It asks once. This address is compared on your computer only and never sent to the server of a team.
- **New Camoufox profiles draw canvas text differently from the others on the computer** far more often. The browser knows only about
  nineteen drawings of a short text; they were drawn by lot, now a new profile takes one that is far from the rest. Existing profiles
  do not change.
- The question about a profile without a proxy has a button to choose one: the profile is not opened and its settings appear.
- **Errors in words.** Instead of "net::ERR_PROXY_CONNECTION_FAILED" or "Timeout 15000ms exceeded" the program says what happened: the proxy
  does not answer, the element is covered or was not found. The technical text stays in the details of the run.
- "Wait up to" of a step now limits the action, too. A covered button could hold a scenario for a minute.
- **Teams: who did what, in words.** The overview and the team console showed codes such as "hosted.run" and time in UTC. Now they show the
  person, the action, the profile and your own time. Roles have names, too.

## 0.10.10 - 2026-12-26

Clearer scenarios, menus and overview.

- **The scenario editor shows in which order the steps run.** Only special links were drawn, so a simple scenario looked like loose cards.
  The steps stand in rows that fit into the window; scenarios that you have arranged yourself stay as they are.
- **Overview lists profiles that share an IP** under "Needs attention".
- The buttons above selected profiles fit into a narrow window.
- Menus are easier to read: as wide as their longest item, without gaps, with what deletes in red. "Clear" next to "Delete" is now called
  "Clear selection", because this is all it does.
- The page for recording said that other tabs are not recorded. They are; the hint is corrected, and the buttons for saving appear when there
  is something to save.
- The warning on the page Tasks was shown in English.

## 0.10.9 - 2026-12-26

Teams learn about a shared IP on every computer.

- **In a team the question about a shared IP covers all computers.** It names the profile and the colleague who opened it from the same
  address. A profile that you may not see is mentioned without its name.

## 0.10.8 - 2026-12-26

A question about a shared IP, the history of a profile, copies, start pages and bookmarks.

- **A question before a profile opens from an IP that another of your profiles has used.** It comes before any site is opened, names the
  profiles and the time, and can be answered once for the address. Profiles opened together are marked in red without questions.
  With a mobile proxy you can change the IP right there: when the new one is clean, the profile opens by itself.
- **History of a profile.** Its menu shows when it was open and for how long, which addresses sites saw, and changes of proxy, tag, browser,
  note and settings. An address that another of your profiles has used, too, is marked. Passwords are never written.
- **Shared bookmarks.** One list in Settings appears on the bookmarks bar of every profile. A bookmark that you delete in a browser does not
  come back, and your own ones are never touched.
- **Copy a profile.** One or many new profiles with its browser settings, tag, start pages and extensions. Cookies, passwords, 2FA, proxy
  and fingerprint are not copied, because sites would link the accounts by them.
- Creating several profiles at once works in a team, too.
- New Glint profiles choose text settings far from those of the other profiles on the computer, so that their canvas does not coincide
  by chance. Existing profiles do not change.
- **Start pages.** A profile opens the sites you need by itself: a list in its settings, or one for all profiles in Settings. A site that
  comes back with the previous tabs is not opened twice, and scenarios still begin with one clean tab.

## 0.10.5 - 2026-12-26

Passwords typed, not pasted.

- **Ctrl+Shift+B types the copied text key by key.** Sites see whether a password was pasted. In the browser of a profile the shortcut
  presses real keys with the pauses of a person, switches the layout for other alphabets and stops when another window comes to the front.

## 0.10.4 - 2026-12-26

Move all your profiles at once.

- **Move many profiles to another computer at once.** Select them, More, Move to another computer: every profile becomes an archive in the
  folder you choose. There: More ways to add, Restore from a folder. Existing profiles are never replaced; caches stay behind.
- **The move to another computer can take scenarios, the list of proxies, links to change IP and shared variables, too.** It is a choice in
  the window, off by default. What the new computer already has is not replaced.

## 0.10.3 - 2026-12-26

Move a profile to another computer without signing in again.

- **A full profile archive keeps sign-ins and passwords on another computer.** In Glint and CloakBrowser they were lost there: Windows
  protects them for one user. Archives made before this version still open signed in only where they were made; make them again.
- "Clear cache" asks first and tells its price: sites are downloaded again, which matters when a proxy is paid by traffic.
- Long lists of proxies scroll as smoothly as before the button "Change IP".

## 0.10.2 - 2026-12-26

See where sites see you.

- **An open profile shows the address that sites see**, for example `PL · 203.0.113.2`, in place of the address of its proxy. It is
  learned through the proxy at the start and changes when you change the IP.

## 0.10.1 - 2026-12-26

Teams: a proxy is never lost.

- **Security: a team profile no longer opens without its proxy.** A proxy written as `socks5://host:port:user:password` passed the check,
  but the browser opened directly and showed the real address. The server has been fixed for all versions, too. If a proxy cannot be
  understood, the profile now does not connect at all. In a local workspace such a proxy could not be assigned; now it can.
- The item "Change IP" and two-factor codes work in team profiles. Viewers of a team get neither codes nor passwords.
- A scenario waits for the next two-factor code when the current one is about to end.

## 0.10.0 - 2026-12-26

Two-factor codes in the program.

- **Two-factor codes without another site or phone.** Put the secret into the profile settings (tab Variables) or import it with the
  account list; the menu of the profile copies the current code, and a scenario types it with `{{2fa_code}}`. The code is counted on
  this computer.

## 0.9.9 - 2026-12-26

Mobile proxies get a new IP, browsers remember passwords.

- **Change the IP of a mobile proxy from the program.** Add the link of your provider in the proxy settings, and a button appears next
  to the proxy and in the menu of its profiles. The program waits until the address has really changed and shows the new one.
  Lists can carry the link too: `host:port:user:password[https://link]`.
- **Camoufox and CloakBrowser offer to save passwords and fill them in.** Only Glint did. Passwords stay in the profile on this
  computer; the offer can be turned off in the settings of the browser.
- **A scenario can download a file by its address.** The step "Open page" waits for the file and goes on. Before, the file was
  downloaded twice and the scenario stopped with an error.

## 0.9.8 - 2026-12-26

Slow Camoufox profiles get well.

- **Camoufox profiles that froze after opening are repaired by themselves.** The oversized list of uBlock is taken out of the profile
  before the start, which also frees about 70 MB. Settings and own filters of uBlock stay.

## 0.9.7 - 2026-12-26

New Camoufox profiles do not freeze.

- **New Camoufox profiles no longer freeze after opening, and use less proxy traffic.** uBlock downloaded its lists again at every start.
  Some profiles got a very large one and froze all pages for up to 12 seconds each time. Lists now come with Camoufox and are not
  updated by themselves. Profiles that are already slow stay slow until the ad blocker is turned off for them.

## 0.9.6 - 2026-12-26

Recording follows you from tab to tab.

- **Recording works in several tabs.** Actions in a tab or window opened by a site, a sign-in window for example, are recorded, and so
  are tabs that you open and close yourself. Before, only a warning said that they were missing.
- The steps "Switch tab" and "Close tab" wait for a tab that a site opens or closes in its own time.

## 0.9.5 - 2026-12-26

Recording listens to your answers.

- **Recording: questions of a site wait for you, and your answer is recorded.** While recording in Camoufox and Glint, "Delete this?"
  was cancelled at once. Now you answer it, and the scenario repeats the same answer.

## 0.9.4 - 2026-12-26

You decide about ads in Camoufox.

- **A switch for the ad blocker of Camoufox** (Browsers page). Camoufox always came with uBlock Origin. Without it a YouTube video
  opens faster, and sites cannot tell that you block ads. It stays on until you turn it off.

## 0.9.3 - 2026-12-26

Type words, get answers.

- **You can search from the address bar in Camoufox and CloakBrowser.** Neither had a search engine: words typed there led nowhere.
- Camoufox no longer shows a red dot that follows the mouse.

## 0.9.2 - 2026-12-26

The same Camoufox profile in every mode.

- **Camoufox has the same screen with a window and without one.** A site could see one monitor when you opened a profile and
  another when a scenario worked in it without a window.
- Profiles of Camoufox with a SOCKS proxy open 3 seconds faster: the program waited for no reason.

## 0.9.1 - 2026-12-26

Scenarios move like people, and frames are safe.

- **Scenarios use the mouse and keyboard as a person does, in all three browsers.** In Glint the mouse jumped to a button and pressed
  it for 0 ms; keys were held for 1-3 ms everywhere. Now the mouse travels, and buttons and keys are held down.
- **Clicks inside frames go to the right place in CloakBrowser.** A click meant for a button in a frame could press another button
  on the main page, and the step was reported as successful. The same was true for fields, lists and checkboxes.
- Synchronizing windows with Camoufox in the lead: an address typed right after Enter opens in the other windows, too.

## 0.9.0 - 2026-12-26

Closer to ordinary browsers, and scenarios can answer questions of sites.

- **Camoufox no longer gives itself away.** It left 15 functions of its own on every page, such as setNavigatorUserAgent; ordinary
  Firefox has none, and a site needed one line to recognize the browser. Pages that ask for protected video no longer wait forever.
- **No more warning bar in Glint and CloakBrowser.** "You are using an unsupported command-line flag" stood above every page. A page
  could also measure that it was lower than in Chrome.
- **CloakBrowser runs with its sandbox,** which protects the computer from malicious pages. It used to be turned off.
- **CloakBrowser no longer looks like a private window** (BrowserScan took 10% off for it).
- **Camoufox opens even while you type.** If Shift was down at the moment of the start, it asked about Troubleshoot Mode and did not
  open: a capital letter was enough to stop every profile that was being opened. If it hangs for another reason, the program tries
  again sooner.
- A Glint that works without a window has scroll bars, as Chrome does.
- **Closer to ordinary browsers.** Pages could open windows without a click, and embedded sites shared their storage with the site
  itself. Ordinary Chrome and Firefox do neither, and a site could test it. Now all three browsers behave the same way.
- **New step: Answer the site's question.** Scenarios can press OK in "Delete?" windows, type a text there and save the question.
  The step answers only the next question unless you choose otherwise.

## 0.8.7 - 2026-12-26

Questions of sites wait for you.

- **You can answer the questions of sites again.** When a site asked "Delete?" or "Are you sure?", the window was cancelled before
  you could see it. Now it waits for you in profiles that you open. Scenarios and AI agents still cancel such questions.

## 0.8.6 - 2026-12-26

Downloaded files stay, and the cache can go.

- **Downloaded files are no longer lost.** Files from open profiles disappeared when the browser was closed. Now they are kept in
  Downloads, CamouFlow, in a folder of the profile; the menu of a profile opens it.
- **Clear cache.** Select profiles, press More, Clear cache: the program says how much disk space is free again. Sign-ins,
  tabs, history and data of sites stay.

## 0.8.5 - 2026-12-25

Working proxies stay working.

- **A working proxy is no longer called broken.** Its country was learned from one site; when that site had reached its free
  limit, the profile did not open and the proxy was marked as failed. Now three independent sites are asked.

## 0.8.4 - 2026-12-25

Clearer and quicker with proxies.

- **You are told why a proxy does not work:** wrong password, no answer, wrong address. Before, the program sent you to a log
  file. The profile still never opens without its proxy.
- **Profiles with a proxy open faster.** The country of the proxy was asked three times in a row; now once.

## 0.8.3 - 2026-12-25

Teams move in together.

- **Team profiles open in Glint on every computer.** With shared sign-ins turned on, a Glint profile opened only for the first
  person; for colleagues it refused to start.
- **Move accounts from another browser straight into a team.** The profiles and proxies appear in the team, and colleagues
  get the sign-ins through shared sign-ins. If the connection breaks, move the same files again: nothing is doubled.
- **Many team profiles at once.** Tag, proxies and deletion work for selected team profiles, as they did for your own. Free proxies
  of the team go to profiles that have none; open profiles are protected.
- Messages about shared sign-ins, bulk changes and AI steps are in Russian, too.

## 0.8.2 - 2026-12-25

Glint fits the place where you are.

- **Glint without a proxy tells the right time.** It always reported the time zone of London, which did not fit the address of
  the person. Now the zone is learned from the address, as in the other browsers.
- **Glint profiles differ more on computers with Intel graphics.** All of them used to report the same card.
- **Visiting sites saves traffic.** Pictures and videos are not loaded unless you want them, and the browsers can work
  without windows.

## 0.8.1 - 2026-12-25

New profiles get a history of their own.

- **Visit sites.** Select profiles, press More, Visit sites and paste a list: every profile opens the sites in its own order,
  scrolls and reads for a while, so that it has cookies and history of its own. Sites that did not open are listed.

## 0.8.0 - 2026-12-25

Move all your accounts from another browser at once.

- **Move from another browser.** Choose a folder with cookie files, one for every account: each file becomes a profile with
  its name. Paste proxies in the same order or as name;proxy. Up to 500 accounts are moved at once, and their
  sign-ins are there at the first opening. Files that cannot be read are listed with the reason.

## 0.7.5 - 2026-12-25

Many browsers at once.

- **Lists keep their place.** While a browser was open, the list of profiles jumped back to the top every few seconds, and
  a long one could not be scrolled. The same is fixed for proxies, runs and tasks.
- **Opening many profiles does not stop the computer.** Three browsers start at a time and the others wait their turn. When
  little memory is left, opening stops and the program says how many are open. A waiting profile can be taken out.
- **Camoufox profiles open reliably together.** The part of Firefox that draws pages sometimes fails when several browsers
  start at once, and the window never appeared. The second attempt now does without it and starts sooner.

## 0.7.4 - 2026-12-25

Quick with hundreds of runs.

- **A long queue of runs no longer slows the window down.** With 500 runs waiting, the program froze for up to two seconds
  every time one of them ended, and for five when all were canceled.
- The page of runs is completely in Russian: states, details and errors.

## 0.7.3 - 2026-12-25

Quick with hundreds of profiles.

- **Changes to many profiles no longer freeze the window.** With 500 profiles, giving a tag to a hundred of them stopped the
  program for half a minute. Now it takes a moment, and the changes are saved together, completely or not at all.
- **Many profiles are created at once much faster.**
- **The list does not stay empty when a tag disappears.** Before, it said that you have no profiles yet.
- **Search ready scenarios in Russian.** Before, only English words found anything.
- **Select all proxies.** Filter the failed ones, tick the box in the header and delete them together.
- **Selecting hundreds of profiles or proxies is instant.** It took seconds before.
- **About ninety messages that were still in English are translated into Russian.**

## 0.7.2 - 2026-12-25

The AI assistant works with more providers.

- **AI types with keys, too.** The AI assistant and connected agents inserted text at once; now they press the keys.
- **The AI assistant works with providers that lose its instructions.** Some services drop them for some models, and every
  task ended with an error. The rules are now sent again in another way, including those that protect you from texts on pages.

## 0.7.1 - 2026-12-25

Typing that looks like typing.

- **Synchronized windows keep up with typing.** Text reached the other windows ten seconds later; now they type along,
  letter by letter, only what was added.
- **Russian text is typed with keys.** In CloakBrowser and Glint every Russian letter is a press of its key, as on a real
  keyboard. Before, letters appeared without any key, and a site could notice it. Scenarios use this too. In Camoufox
  Russian letters still appear without a key press.
- **Typing in CloakBrowser takes the same pauses as in the other browsers.** Its own were longer.
- **Glint types in scenarios instead of inserting text at once.** Texts over 400 characters are still inserted whole.
- **A key goes to the right field.** In CloakBrowser Enter was sometimes pressed next to the field, and the form was not sent.
- **Ready scenarios in Russian**, with their descriptions and fields.

## 0.7.0 - 2026-12-25

Work in one window, and the others repeat it.

- **Synchronize windows.** Select open profiles, press Synchronize and work in one of them: the others open the same
  pages, click, type and choose. They look for the same button, not the same place, so windows, scales and browsers may
  differ. Passwords, codes and files are not copied, and profiles that could not repeat an action are listed.
- **Changing proxies of many profiles never starts with an answer.** When the window was opened a second time, Remove proxy
  was already chosen.
- **A click that missed is made again.** The humanized mouse of CloakBrowser remembers where a button was. When the page
  moved meanwhile, the click went past it and the step still counted as done. A click that did arrive is never repeated.
  Text that went nowhere after such a miss is typed again, too.
- **A Camoufox that starts without a window is started again after a minute.** Before, the profile failed after three.

## 0.6.2 - 2026-12-24

Several visible profiles work reliably at the same time.

- **Scenarios no longer freeze under other windows.** With two visible Camoufox profiles, one exactly over the other,
  the first click in the lower one never ended. Hidden profiles were not affected.
- **A Glint profile no longer stays broken after a slow first start.** If the very first start took too long, for
  example on a busy hard disk, the profile refused to open ever again. Such profiles open now.
- **A checkbox step makes sure the checkbox is set.** In CloakBrowser the humanized mouse sometimes missed it, and the
  step still counted as done. Now it tries again and reports an error if nothing helps.

## 0.6.1 - 2026-12-24

You decide what a connected AI agent may do.

- **You decide what AI agents may do.** Settings, AI agents: only read, work on pages, or also manage profiles. An
  agent has its own key that opens nothing else. If you connected one earlier, press Connect an AI agent again.
- **The AI assistant gives up in time.** When a page does not have the answer, it stops after a few pages and says
  where it looked, instead of using up all its steps.
- Clearer words for how an AI task ended and for the conditions of a scenario in Russian.

## 0.6.0 - 2026-12-24

The program in Russian and a clearer first start.

- **The program speaks Russian.** It follows the language of Windows; change it at any time in Settings or in the
  first window. Your names, notes, scenarios and logs are never translated.
- **A clearer start.** The first window asks what you want to do: keep accounts apart, automate a task or join a
  team. Overview shows the first steps and marks the ones you have done.

## 0.5.5 - 2026-12-24

Glint behaves like ordinary Chrome: it asks for permissions and uses the same name.

- **Glint asks for permissions like any browser.** It refused the camera, microphone, location, notifications and
  clipboard to every site before asking. You could not allow them, and sites could notice it.
- **Glint 1.2 introduces itself as ordinary Chrome.** New profiles send the same browser names as Google Chrome and
  list the same voices. Profiles you already have keep their name.

## 0.5.4 - 2026-12-24

Glint profiles on one computer no longer share a graphics card and screen.

- **Glint 1.1: profiles differ in graphics card and screen.** A new Glint profile reports another card of the same
  generation as yours, for example RX 6600 XT instead of RX 6700 XT, and may use a display scale of 125% or 150%.
  Both are chosen once. Profiles you already have do not change. Cards that CamouFlow does not know, such as
  built-in and laptop ones, are reported as they are. Sound stays the same as in ordinary Chrome.
  Press Update in Browser engines to get the new Glint.
- **A hidden Glint reports the right screen on computers with display scaling.** At 125% it was too small.

## 0.5.3 - 2026-12-24

Results of remote runs can be downloaded in the console.

- **Download results in the console.** Turn on Send result files to the console in Settings, Remote runs. What
  a run started from the console writes with "Write file" steps can then be downloaded there, one file at a time
  or as one table of all profiles. Off until you allow it; files are kept for 30 days and only you see them.

## 0.5.2 - 2026-12-24

AI agents such as Claude Code and Cursor can work in your profiles.

- **AI agents work in your profiles.** Turn on the local API in Settings, press Connect an AI agent and paste the
  settings into Claude Code, Cursor or another agent with MCP support. It can open a profile, read pages,
  click, type, take screenshots and run your scenarios, with the cookies and proxy of that profile, in
  every browser including Camoufox. It cannot open files of your computer.
- **Notes and states for team profiles.** Mark a profile as warming up, ready, blocked or needing a check and
  leave a note: colleagues see both in the list, in the app and in the console.

## 0.5.1 - 2026-12-24

Work from your team arrives in the app and starts with one button.

- **Assignments in the app.** Work your team gave you has its own page with a number in the menu. Choose
  profiles and press Start: the scenario runs on this computer, results are linked by themselves, and after
  success the assignment goes to review. Managers accept or send work back in the same place.
- **You are told when something happens**: a new assignment, an answer, a review or a new person in the team.
  The taskbar button blinks when the window is in the background.
- **Glint tries once more when its first start is slow.** On a busy hard disk it could fail with a timeout.

## 0.5.0 - 2026-12-24

Glint, our own Chromium browser, installs with one button.

- **Glint, our own browser, can be installed.** Open Browser engines, choose Glint and press Install (200 MB).
  It is Chromium 159 with a small set of open patches: profiles differ in processor, memory and text
  rendering and stay the same after a restart. Video and sound work as in Chrome, extensions of the
  current format (Manifest V3) too. It is a preview: the graphics card, sound and screen are those of
  your computer, and no browser is guaranteed to pass every check.
- **Installing Glint waits for the antivirus.** Windows refused to move the unpacked browser while it was
  being scanned, and the installation failed.

## 0.4.21 - 2026-12-24

Start scenarios on your computer from anywhere, and open team profiles already signed in.

- **Start scenarios on your computer from anywhere.** Turn on Remote runs in Settings, then start a scenario
  from the team console on a phone, on a schedule, or from your own script with an API key. The result comes
  back to the console. The computer asks for work itself, so nothing has to be opened in the firewall. Only
  your own runs arrive, never those of your teammates.
- **A teammate opens a profile already signed in.** Turn on Shared sign-ins on the Account page and send
  the team key to your teammates. When a profile closes, its cookies are encrypted on your computer and
  saved for the team; the next person gets them when they open it. The server never has the key and cannot
  read them. Works in Camoufox and CloakBrowser. Make a new key when someone leaves the team.
- **"Sync + cookies" is gone.** It sent the cookies of your profiles to the team server, where nothing
  used them and every member could read them. The server no longer accepts them from older versions
  either. Ordinary sync never included cookies.

## 0.4.20 - 2026-12-24

Teams work in the app for every role, and many profiles can be changed at once.

- **Team profiles open for everyone who may open them.** For viewers, operators and managers the
  app asked for the team history, was refused, and took that for a broken server: every
  button in the team was disabled.
- **The team list shows real roles.** Everyone looked like a viewer, and pressing Save next to a
  person silently made them one. Save now appears only after a change.
- **Closing the app frees its team profiles at once.** Colleagues had to wait a few minutes.
- **An open team profile stays taken after switching to another team.** Its lock was renewed in
  the wrong team and expired, so a second person could open the same profile.
- **Invitations are shown and can be accepted in the app.** The list of pending invitations
  never appeared. An accepted team now opens at once.
- **After signing in, the app opens the team where the work is.** An invited person used to
  land in their own empty team and see no profiles. The team chosen last is remembered.
- **Change many profiles at once**: select them and set a tag, give each its own free proxy
  from a group, remove proxies, or move them to Deleted profiles.
- **Profiles with names of the same length in Russian, Chinese and other alphabets can exist
  together.** The second one used to be refused with an unclear message. Existing profiles
  keep their cookies: their folders are moved once at the first start.

## 0.4.19 - 2026-12-24

New profiles never inherit a deleted one, and deleted profiles can be restored.

- **A new profile never continues a deleted one.** Deleting removed a profile from the list but
  left its browser files, and the next profile with the same name got its cookies and
  logins. The New Profile button could repeat such a name by itself. Files now leave
  together with the profile, and any left by earlier versions are set aside.
- **Deleted profiles can be restored for 30 days** with cookies, tabs and settings: Profiles,
  More ways to add, Deleted profiles.

## 0.4.18 - 2026-12-23

Recording in CloakBrowser, and saved AI tasks that survive new content on a page.

- **Saved AI tasks keep working when the page has new content.** A link such as "45 comments"
  or a headline is remembered by its place, not by the text that will be different tomorrow.
- **Recording works in CloakBrowser profiles**, including clicks that immediately open
  another page, frames and password fields.

## 0.4.17 - 2026-12-23

AI tasks that return their answers again on every profile, without the model.

- **Recording is easier to start**: the website address can be typed without https://, and
  the page says which profiles can record. A recorded task runs in CloakBrowser too.
- **AI tasks save the answer, not only the way to it.** A price, a status or a name can be
  extracted from any element, so a saved task returns it again on other profiles without
  the model. Before, only headings, paragraphs and tables could be saved.
- **The AI agent acts on live pages.** An action was silently dropped when anything on the
  page changed in the meantime, such as a banner. Now only the chosen element matters.

## 0.4.16 - 2026-12-23

A first launch that shows its progress and survives a lost connection.

- **The first launch shows what it is doing.** The browser download has a percentage in the
  profile list and at the top of the window. It continues after a lost connection instead
  of hanging or starting over, two profiles opened together share it, and the profile can
  be stopped at once. Camoufox is now compared with its published checksum before use.

## 0.4.15 - 2026-12-23

Updates in one click that keep your profiles, and extensions chosen for each profile.

- **Updates in one click.** CamouFlow tells you about a new version and installs it in place:
  profiles, cookies, settings and scenarios are not touched. The download is compared with
  the published checksum and started once before anything is replaced, and the previous
  version comes back if something goes wrong. Checking can be switched off in Settings.
- **Extensions can be chosen for each profile.** Profile settings have an Extensions tab: a
  profile follows the common list or has its own, including extensions that are off for
  everyone else.

## 0.4.14 - 2026-12-23

Conditions that understand prices, and useful scenarios in the market.

- **The scenario market has six ready scenarios**: save a table, save the text of a page,
  watch a price, check that a site works, find a phrase, and check the address of every
  profile. Install one, open Tasks and fill in the fields.
- **Extract text no longer includes program code and styles** of the page, and can keep line
  breaks: choose Visible text with line breaks.
- **Conditions understand prices as pages show them**: "€1,299.00", "1 299,50 zł", "-15%".
  Before, "is less than" stopped the scenario at anything but a bare number. Text with
  several numbers is explained instead of guessed.

## 0.4.13 - 2026-12-23

A local API for your own scripts, and an activity log that keeps what happened.

- **The activity log keeps what happened.** Application events used to disappear when the page
  was refreshed, showed text instead of the time, and failures were not marked as errors.
  They are now saved to logs/app.log without passwords and keys, and survive a restart.
- **The scenario market explains a scenario in words** and warns when it runs Python code,
  sends requests or writes files.
- **A rare Camoufox profile no longer changes its window position at every launch.** It
  happened when the position chosen for the profile was exactly the top edge. Such profiles
  are repaired at the next launch.
- **Local API for your own scripts**, off by default. Open a CloakBrowser or Glint profile and
  connect Playwright or Puppeteer to it, create profiles, and run scenarios on any profile.
  It listens only on this computer, needs a key and refuses web pages. See docs/LOCAL_API.md.

## 0.4.12 - 2026-12-23

Extensions from the stores by link, many profiles at once, notes, and cookies from other tools.

- **Extensions page.** Paste a link from the Chrome Web Store or Firefox Add-ons, or choose a
  file, and every profile of a suitable browser loads the extension at its next launch.
  Glint runs extensions for the first time. Extensions can be switched off, updated or
  removed in one place; paths entered earlier in engine settings keep working.
- **Notes on profiles.** A note is shown in the list and found by search. It stays on this
  computer, is not passed to scenarios, and goes into a profile archive only together with
  secrets.
- **Create many profiles at once** with numbered names, a tag, and one proxy per profile from
  a pasted list or a proxy group. Either all of them are created or none.
- **Cookies from other tools are accepted**: exports of EditThisCookie, Cookie-Editor and
  browsers that use their format, storage-state files and Netscape cookies.txt.

## 0.4.11 - 2026-12-23

Camoufox profiles on Windows are no longer reported as masked by Pixelscan in our tests.

- **Windows profiles on Camoufox use the computer's own fonts.** The replaced font list broke
  some light families, and checkers reported masking. Letter spacing still differs between
  profiles. An existing Windows profile switches at its next launch.
- **New Camoufox profiles imitate this computer's system** instead of a random one, unless a
  system is chosen. Existing profiles keep theirs. Mac and Linux identities on Windows still
  need a replaced font list, so checkers can notice them.

## 0.4.10 - 2026-12-23

A scenario editor that asks only for what a step needs, and Glint profiles that differ from each other.

- **The scenario editor asks only for what a step needs.** Conditions, file names and tab
  numbers are ordinary fields instead of JSON, actions and next steps are chosen from lists
  and mistakes are explained before saving. Renaming a step keeps the arrows that point to
  it. Settings the form does not show stay untouched.
- **Glint profiles differ from each other.** Each profile keeps its own Windows text
  rendering, processor threads and memory, the same on every launch. Its canvas
  fingerprint is therefore its own, without altering pixels after drawing, which sites can
  detect. An existing Glint profile gets its device at the next launch. The graphics card,
  sound and screen are still those of this computer.
- **Glint installs with one button** in Browser engines, once a package is published for
  this version. The download is checked against a checksum built into the app, started
  once before use, and the previous version is kept.
- **Hidden Glint no longer calls itself HeadlessChrome** and reports this computer's screen
  instead of 800x600.

## 0.4.9 - 2026-12-23

Overview and Proxies are rebuilt to show what is wrong and why.

- **Proxies are a table with reasons.** A failed proxy says why: wrong login, no answer,
  refused connection. Eight proxies are checked at once instead of one, and newly added
  ones are checked automatically.
- **Overview shows what matters:** failed runs and proxies that need attention, recent
  runs, and counters that open their page. A new workspace offers the demo first.

## 0.4.8 - 2026-12-23

An important fix for Camoufox profiles: their fingerprint is now the same on every launch.

- **Camoufox profiles no longer change between launches.** The list of fonts, the canvas
  seed and sometimes the window position were drawn again every time a profile was
  opened, so a site could see the same account on what looked like another computer. Mac
  profiles could also change their voices and graphics card. All of them are now chosen
  once and kept.
- An existing profile settles on one set at its next launch; everything it already kept
  stays the same.
- Mac profiles can use Apple graphics: Firefox reports "Intel Mac OS X" on Apple silicon
  too, and the app wrongly treated the combination as impossible.
- Updated PyQt6 to 6.12, PyInstaller to 6.22 and httpx to 0.29.
## 0.4.7 - 2026-12-23

A new interface for the daily work, profiles, runs and profile settings, and a fix for an address leak in Glint.

- **Profiles are a compact table.** Almost twice as many fit on a screen, Open is
  the most visible action, and a selection bar opens, stops, runs or archives
  several profiles at once. Checkboxes and lists now match the rest of the app.
- **Start a scenario with one click.** The Runs page has a single New run form and Run
  now starts it immediately; adding to a paused queue and resuming it are no longer
  separate required steps. The number of parallel browsers applies at once, a paused
  queue says so, and run details are readable instead of raw JSON.
- **Profile settings are organised into sections** with a Check proxy button that shows
  the country, timezone and address sites will see. Mistyped proxies, languages and
  timezones are explained before saving. Glint profiles no longer offer or keep values
  Glint cannot use, which stopped such profiles from starting.
- **Glint behind a proxy no longer reveals the real address through WebRTC.** It
  takes language and timezone from the proxy's country, uses the real window size
  and does not announce automation.
- Memory of a Camoufox profile now includes its child processes; it was reported
  at less than half of the real value.

## 0.4.6 - 2026-12-23

Profiles keep their tabs and logins between launches, on every engine.

- **Tabs come back.** A profile reopens the tabs it had when it was closed by the
  app, by its window's close button, or after a crash. Turn it off in
  **Settings -> Browser sessions**. Scenario and AI runs still start with one
  clean tab.
- **Logins stay.** Browsers delete session cookies when they exit, which signed
  profiles out of many sites. CamouFlow now keeps all cookies and returns only
  the ones the browser no longer has, so newer values are never overwritten. The
  snapshot is encrypted for the current Windows user.
- Closing the first tab no longer closes the whole browser.
- A profile above 1536 MB is no longer killed; the log shows a warning. A limit
  set explicitly with `CAMOUFLOW_PROFILE_MEMORY_LIMIT_MB` closes the profile
  properly first.
- Quitting the app closes open profiles and saves their sessions.
- A storage-state file is imported once per profile, not on every launch, so it
  no longer replaces newer cookies with old ones.

After a crash, changes from the last few seconds can be missing. Unsaved form text
and `sessionStorage` are not restored.

## 0.4.5 - 2026-12-13

First-run and support release for the desktop app.

- **Start with a demo.** The welcome dialog and the overview offer a ready demo
  scenario: it opens a built-in sample page without network access, extracts its
  table and saves JSON. A profile is created if none exists and the run panel
  opens ready to queue; press **Add to queue**, then **Resume queue**.
- **Bundled scenarios replaced.** New workspaces are seeded with that single
  self-contained demo. The previous bundle (a demo opening an external site and
  four Google sign-in and payment-card scenarios) is no longer shipped. Existing
  workspaces keep the files they already have.
- **Save diagnostics.** Logs -> Save diagnostics writes a zip with application
  and package versions, workspace counts, installed browser builds and recent
  log lines. Credentials in URLs and proxy lines, e-mail and IP addresses,
  tokens, API keys and the user folder name are redacted; profiles, cookies,
  scenario steps, variables and settings files are never included. Automatic
  redaction can miss unusual formats, so read the logs before sharing.
- **Optional proxy partner links.** The Proxies page can show up to four partner
  links with a visible "may earn a commission" disclosure. The bundled list is
  empty, so nothing is shown unless a build fills `app/services/partners.py`.
- README leads with the describe -> review -> replay workflow and an honest
  comparison with typical profile managers; engine and Glint status moved to
  `docs/ENGINES.md`.
- Tests: frozen Glint evidence checks reconstruct measured app sources from one
  record regenerated by `python tests/host_source_baseline.py`.

## 0.4.4 - 2026-12-13

Maintenance release for the desktop app. Glint remains a development preview.

- Fixed Camoufox not starting on new installations. The app now installs the
  tested browser build (152.0.4-beta.30) instead of the newest upstream release;
  upstream v159.0-beta.46 renamed the executable, which the bundled wrapper
  cannot start. A working installed build is kept; an unstartable one is
  replaced by the tested build on the next Camoufox launch.
- Fixed the scenario recorder losing its binding after a page calls
  `document.open`; pending recorded actions are flushed instead of dropped.
- Profile storage reads are now serialized with the atomic writes on Windows,
  removing a window where a reader could observe a half-replaced file.
- Fixed Glint profile-lock cleanup when Playwright driver startup fails or the
  startup task is cancelled. Terminal failed starts now allow a clean retry;
  pending startup and shutdown operations continue to retain profile ownership.
- Extended Glint cleanup to handle a driver that fails while cancelled startup
  teardown is waiting for it, preserving the original cancellation and releasing
  ownership only after the driver task reaches a terminal failed state.
- Exporting a Glint profile with sessions is refused while its browser is open.
- Glint preview settings: persisted media preferences, per-profile pinned
  environment settings, reviewed Windows text-rendering presets and resource
  usage of the owned process tree in the profile list. These are experimental
  and do not change the unfinished Canvas/GPU/audio status.
- Keyboard navigation fixes in the browser settings forms.
- Build: `build.bat` honours `CAMOUFLOW_BUILD_ROOT` for build output and
  temporary files; the package pins the tested Python and JS driver together.

## 0.4.3 - 2026-10-12

- Added the experimental **Glint** engine integration: independent persistent
  Chromium runtime, owned profiles, lifecycle checks, observed diagnostics and
  local checksum-verified release management. Camoufox/CloakBrowser remain available.
- Glint is a development preview, not a bundled production anti-detect engine.
  Own-fork branding/readiness drafts and Canvas/GPU/audio protection are unfinished;
  privacy requests require verified runtime capability admission.
- Added a focused Windows Glint build guide, architecture and capability-status
  table. Consolidated historical verification notes into actionable requirements.
- Removed the autonomous development diary from public tracking while preserving
  it locally. Build outputs, machine-specific reports and private server code stay
  outside public source.
- Added contribution guidelines, Contributor Covenant, security policy, private
  vulnerability reporting and structured bug/feature/engine/PR templates.

## 0.4.2 - 2026-10-11

- Added **Tasks → Team center** and the team-center guide. Desktop credentials
  are never transferred in the console URL; local execution remains unchanged.
- Private team assignments: assignees, deadlines, priorities, discussion,
  matching hosted/local runs and manager review. Runs and assignments remain
  separate; failed runs do not complete assignments.
- Shared manual-intervention queue with exclusive bounded browser claims and
  immediate invalidation when assignment/access permissions are revoked.
- Atomic ownership transfer and stricter invitation/member role ceilings.
- Team-center backend stays private. Requires server revision `0012_team_center`;
  existing team-wide resource permissions and one hosted browser slot remain.

## 0.4.1 - 2026-10-10

- Added **Tasks → Hosted tasks**, opening the configured server's console without
  transferring desktop credentials in a URL. Local workflows remain unchanged.
- Private hosted service: UTF-8 CSV datasets, per-row results/change tracking,
  interval/daily schedules, approval, selected-row retries and signed completion
  webhooks. Runs continue while the desktop is closed.
- Ephemeral hosted JavaScript browser with manual login/CAPTCHA/review checkpoints,
  authenticated screenshots, bounded input controls and cancellation cleanup.
  No saved login state, arbitrary uploaded scripts or CAPTCHA bypass.
- Added hosted-task user documentation. Backend/worker sources remain private;
  administrator-approved domains and one bounded hosted browser slot apply.

## 0.4.0 - 2026-10-02

- AI tasks: starting URL/host policy, action confirmations, operator questions,
  pause/resume and partial action retention on stop; fixed silent click fallback
  and stale provider/profile readiness.
- Bounded table/text extraction, source URLs, preview and JSON/CSV export;
  editable contents excluded from snapshots, typed-password redaction hardened.
- Parameterized drafts, read-only replay/schema checks, workspace-scoped local
  history/restore and reviewed local starters with an isolated catalog demo.
- Local read-only JSON CLI using the existing run queue, shared desktop/CLI
  workspace lock, optional restricted MCP adapter and inactive n8n example.
- Added workflow walkthroughs and real-browser/UI verification scripts; fixed
  write_file traversal outside the outputs directory.

- Removed ~8,700 lines of dead legacy Qt-Widgets UI (`app/ui/main_window`,
  `app/ui/tabs`, `app/ui/scenario_editor.py`, `app/ui/style.py`,
  `app/ui/icons.py`, unused `run`/`cookies` bridges, `app/stages/stage_ads.py`).
  The QML app is the only interface; nothing user-facing changes.
- Added `app/version.py` as the single source of the version: shown in the
  window title and embedded into the Windows version resource of the EXE
  (`version_info.txt`, wired through `camouflow.spec`).
- Added this changelog.

## 0.3.1 — 2026-09-28

- Improved scenario automation release flow (run queue polish).
- Improved desktop workspace, scenario recording and profile lifecycle.
- Modern flat proxies list; fixed row stretching and the stat strip layout.
- Global toast notifications for app events.
- Account page: compact team console, sidebar account pod, non-blocking cloud
  calls with an async-fail fix.

## 0.3.0 — 2026-09-20

- Built-in AI browser agent (any OpenAI-compatible provider, including local
  Ollama) working on both engines; actions can be saved as a replayable
  scenario.
- Python scripting step for scenarios, executed in a supervised process with
  per-workspace approval.
- Run queue: persistent jobs, parallelism 1–8, one job per profile, interrupt
  handling after restart; results with screenshots and Playwright traces.

## 0.2.0 — 2026-09-19

- Teams v2 on the desktop: conflict center, pool sharing, invites UX.
- Google sign-in in the desktop app; cloud connection to camouflow.site by default.
- First public Windows build linked from the READMEs.

## Earlier

- Initial public repository and documentation (bilingual EN/RU README,
  camouflow.site docs).
