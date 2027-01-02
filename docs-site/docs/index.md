---
order: 100
---
# CamouFlow reference

These pages are for those who write scenarios by hand or connect CamouFlow to other programs: the steps, the format of files, variables and Python.

**Looking for how to use the program?** That is on the site, in English and Russian:

- [Lessons](https://camouflow.site/guides/all), step by step and without code
- [Documentation](https://camouflow.site/docs) of every page of the program
- [What to do when something does not work](https://camouflow.site/guides/not-working)

[Download for Windows](https://github.com/Tort1k558/Camouflow/releases/latest). Profiles open in Glint, our own build of Chromium; Camoufox and CloakBrowser stay available.

## What is here

- [Steps](steps/index.md): every step with its parameters and examples
- [Format of a scenario](scenarios/format.md), [transitions](scenarios/flow.md) and [variables](scenarios/variables.md)
- [Python in scenarios](python-scripting.md)
- [AI, CLI and MCP](ai-agent.md)
- [Running from the source](installation.md)

## Where the files lie

In the folder of data, shown in the settings of the program:

- `settings/accounts.json`: the list of profiles, `settings/settings.json`: settings and proxies
- `profiles/`: folders of the browsers
- `scenaries/*.json`: scenarios
- `outputs/`: results of runs, `logs/`: logs
