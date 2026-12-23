---
title: Assignments
order: 81
---

# Assignments

Assignments show who does what in a team, and by when. They are part of the
optional team server and live in the web console: **Assignments**, or
**Tasks → Team center** in the desktop app. Local work does not need them.

## Give work to a person

A manager presses **New assignment** and fills in what to do. Everything else is
optional: details, a person, a due date, a priority, and a linked scenario or
cloud task. Viewers cannot be given work.

A link matters. With a linked scenario or cloud task, the assignment can go to
review only after a successful run. Without one, people decide when it is done.
The link cannot be changed once there are runs.

## Do the work

An assignment moves **To do → In progress → To review → Done**. The person who
has it, or a manager, starts it and sends it to review. Only a manager accepts,
cancels or reopens it.

- **Linked cloud task:** press **Run on the server**, or link a run that has
  already finished, for example a scheduled one.
- **Linked scenario:** run it in the desktop app, then link the finished run.

A successful run means that the steps worked, not that the data is right. Look at
the result before accepting. Comments are visible to the whole team, so never put
passwords, cookies or tokens there.

If two people change an assignment at once, the second one is asked to look again.

## Help a page that waits for a person

A cloud task may stop at a page that needs a person. The console then shows who can
help and until when. **Help** opens that page, and it belongs to one person at a
time: nobody else can see or control it while it is open. Closing it frees the page.
A manager can release it for someone who has left.

Helping does not extend the deadline of the page.

## Roles

| Role | What it allows |
| --- | --- |
| Viewer | See assignments, comments and results |
| Operator | Do their own assignments, link runs, comment, help with their own runs |
| Manager | Create, edit, accept, cancel and reopen assignments; help with any run |
| Admin | Also invite people and manage those below their role |
| Owner | Also rename, transfer and delete the team |

Roles apply to the whole team. An assignment does not open or close access to a
particular profile.

Limits: 500 assignments per team; 100 runs and 200 comments per assignment;
2,000 characters per comment.

## Кратко по-русски

**Задания** показывают, кто что делает и к какому сроку. Менеджер создаёт задание,
исполнитель берёт его в работу и отдаёт на проверку, менеджер принимает. Если
задание связано со сценарием или облачной задачей, сначала нужен успешный запуск.
Когда странице на сервере нужен человек, помогает кто-то один: остальные в это
время её не видят.
