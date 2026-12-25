# answer_dialog

Answers the browser questions of a site: "OK / Cancel" windows and windows that ask for a text.
Without this step a scenario cancels them.

Put it **before** the step that causes the question, for example before `click`.

## Parameters

- `answer` *(string, optional)* - `accept` (OK) or `dismiss` (Cancel); default `accept`.
- `scope` *(string, optional)* - `next` for one question (default) or `all` for every question until the end of the run.
- `reply` *(string, optional)* - text for a window that asks for it; supports `{{variables}}`.
- `to_var` *(string, optional)* - variable that receives the text of the question.

Plain messages with only an OK button are closed and do not use up the answer.

## Example

```json
{ "action": "answer_dialog", "tag": "Confirm", "answer": "accept", "to_var": "question" }
```
