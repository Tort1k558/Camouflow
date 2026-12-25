from typing import Any, Dict, Optional

from .base import StepResult


class DialogSteps:
    """Questions of a site: confirm() and prompt(). Unless a step has said otherwise, they are cancelled."""

    _dialog_answer: Optional[Dict[str, Any]] = None
    _dialog_context: Any = None

    async def _action_answer_dialog(self, step: Dict) -> StepResult:
        """Comes before the step that causes the question: a click does not end while the question is open."""
        answer = str(step.get("answer") or "accept")
        if answer not in ("accept", "dismiss"):
            return StepResult.stop("Choose how to answer: OK or Cancel")
        self._dialog_answer = {"accept": answer == "accept", "text": self._apply_template(step.get("reply") or ""),
                               "always": step.get("scope") == "all", "to_var": str(step.get("to_var") or "").strip()}
        if self._dialog_context is not self.context:
            self._dialog_context = self.context
            self.context.on("dialog", self._answer_site)
        return StepResult.next()

    async def _answer_site(self, dialog: Any) -> None:
        try:
            if dialog.type == "beforeunload":  # leaving a page, as without this step
                await dialog.accept()
                return
            if dialog.type == "alert":  # a message has nothing to choose, so the answer waits for a question
                await dialog.dismiss()
                return
            answer = self._dialog_answer
            if answer is None:
                await dialog.dismiss()
                return
            if not answer["always"]:
                self._dialog_answer = None
            if answer["to_var"]:
                self.variables[answer["to_var"]] = str(dialog.message or "")
            self.logger.info("The site asked: %s. Answer: %s", str(dialog.message or "")[:200], "OK" if answer["accept"] else "Cancel")
            if not answer["accept"]:
                await dialog.dismiss()
            elif dialog.type == "prompt":
                await dialog.accept(answer["text"] or dialog.default_value)
            else:
                await dialog.accept()
        except Exception as error:
            self.logger.warning("The question of the site was not answered: %s", type(error).__name__)
